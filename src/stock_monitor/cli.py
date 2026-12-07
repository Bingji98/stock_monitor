"""Thin Click CLI delegating application orchestration to `CockpitService`."""

from __future__ import annotations

from pathlib import Path

import click
import uvicorn

from stock_monitor.config import load_app_config
from stock_monitor.domain.enums import BarbellRole
from stock_monitor.engine.service import CockpitService
from stock_monitor.web.app import create_app


@click.group()
@click.option("--config-dir", default=None, help="Path to YAML configuration directory.")
@click.option("--db-path", default=None, help="Override SQLite database path.")
@click.pass_context
def cli(ctx: click.Context, config_dir: str | None, db_path: str | None) -> None:
    """China A-Share Quantitative Regime, Tech Offense, Dividend Defense & Barbell Cockpit."""
    ctx.ensure_object(dict)
    ctx.obj["config_dir"] = config_dir
    ctx.obj["db_path"] = db_path


def _svc(ctx: click.Context) -> CockpitService:
    return CockpitService(config_dir=ctx.obj["config_dir"], db_path=ctx.obj["db_path"])


@cli.command("demo-init")
@click.option("--scenario", type=click.Choice(list(CockpitService.available_scenarios().keys())), default="balanced")
@click.option("--days", type=int, default=320, help="Historical trading days to generate.")
@click.pass_context
def demo_init_cmd(ctx: click.Context, scenario: str, days: int) -> None:
    """Seed realistic multi-asset demo market history and compute cockpit snapshot."""
    svc = _svc(ctx)
    snap = svc.seed_demo(scenario=scenario, lookback_days=days)
    click.echo(f"Snapshot computed for {snap.as_of_date} [scenario={scenario}]")
    click.echo(f"Headline: {snap.headline}")
    click.echo(
        f"Scores -> Broad: {snap.broad_score} | SmartMoney: {snap.smart_money_score} | "
        f"Tech: {snap.tech_offense_score} | Dividend: {snap.dividend_defense_score}"
    )


@cli.command("status")
@click.option("--scenario", default=None, help="Optional scenario snapshot filter.")
@click.pass_context
def status_cmd(ctx: click.Context, scenario: str | None) -> None:
    """Display the latest computed 3D Master Cockpit signal, triggers & liquidity summary."""
    svc = _svc(ctx)
    try:
        snap_dict = svc.get_status_snapshot(scenario=scenario)
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    trig = snap_dict.get("trigger_summary") or {}
    ts = snap_dict.get("turnover_summary") or {}
    tech_ts = ts.get("tech") or {}
    click.echo(f"=== A-Share Quant Cockpit ({snap_dict['as_of_date']}) ===")
    click.echo(f"Master Signal      : {trig.get('master_signal', 'N/A')} (Score: {trig.get('master_score', 'N/A')})")
    click.echo(f"Regime State       : {snap_dict['recommended_regime']}")
    click.echo(
        f"Triggers           : DoubleKill={trig.get('is_double_kill')} | "
        f"TMT_Overcrowded={trig.get('tmt_overcrowded')} | "
        f"DivEntry={trig.get('div_entry_triggered_count')}/{trig.get('div_entry_total_count')} | "
        f"DivExit={trig.get('div_exit_triggered_count')}/{trig.get('div_exit_total_count')}"
    )
    if ts.get("actual_turnover_tn") is not None:
        click.echo(
            f"All-A vs Tech Turn : All-A {ts.get('actual_turnover_tn')}T RMB ({ts.get('delta_prev_yi')}x100M) | "
            f"Tech(TMT) {tech_ts.get('actual_turnover_yi')}x100M ({tech_ts.get('share_of_all_a_pct')}% of All-A)"
        )
    click.echo(f"Diagnostic Summary : {snap_dict['headline']}")


@cli.command("sync")
@click.pass_context
def sync_cmd(ctx: click.Context) -> None:
    """Sync live China A-share, futures, options & macro data into SQLite and compute snapshot."""
    svc = _svc(ctx)
    snap, _telemetry = svc.sync_live(fast_incremental=False)
    click.echo(f"Live sync complete ({snap.as_of_date}): {snap.headline}")


@cli.command("backfill-breadth")
@click.option("--workers", type=click.IntRange(1, 64), default=24, help="Concurrent HTTP workers (1..64) for full-market K-line scan.")
@click.pass_context
def backfill_breadth_cmd(ctx: click.Context, workers: int) -> None:
    """One-time ~75s full-market ~5,200-stock historical backfill for exact Pareto concentration & breadth."""
    svc = _svc(ctx)
    snap, info = svc.backfill_breadth(max_workers=workers)
    click.echo(
        f"Full-market breadth backfill complete ({snap.as_of_date}): "
        f"{info.get('backfilled_days', 0)} sessions across {info.get('active_stocks_scanned', 0)} A-shares."
    )


@cli.group("universe")
def universe_group() -> None:
    """Manage extensible sectors, ETFs, and individual watchlist stocks without code edits."""


@universe_group.command("list")
@click.pass_context
def universe_list_cmd(ctx: click.Context) -> None:
    """List all configured and runtime-added universe assets."""
    svc = _svc(ctx)
    for a in svc.universe.list_assets():
        click.echo(f"{a.symbol:<22} | {a.asset_class.value:<14} | {a.barbell_role.value:<10} | {a.name}")


@universe_group.command("add-sector")
@click.option("--symbol", required=True, help="Sector identifier, e.g. SECTOR:ROBOTICS")
@click.option("--name", required=True, help="Display name")
@click.option("--members", required=True, help="Comma-separated constituent tickers")
@click.option("--include-in-barbell", is_flag=True, default=False)
@click.pass_context
def universe_add_sector_cmd(
    ctx: click.Context,
    symbol: str,
    name: str,
    members: str,
    include_in_barbell: bool,
) -> None:
    """Register a custom thematic sector basket dynamically."""
    svc = _svc(ctx)
    mem_tuple = tuple(m.strip().upper() for m in members.split(",") if m.strip())
    role = BarbellRole.OFFENSE if include_in_barbell else BarbellRole.WATCHLIST
    spec, _ = svc.add_sector(
        symbol=symbol,
        name=name,
        members=mem_tuple,
        include_in_barbell=include_in_barbell,
        barbell_role=role,
        refresh_snapshot=False,
    )
    click.echo(f"Added custom sector {spec.symbol} ({len(spec.members)} members).")


@universe_group.command("add-stock")
@click.option("--symbol", required=True, help="Stock ticker, e.g. 603019.SH")
@click.option("--name", required=True, help="Company name")
@click.option("--parent-sector", default=None, help="Optional parent sector symbol")
@click.pass_context
def universe_add_stock_cmd(
    ctx: click.Context,
    symbol: str,
    name: str,
    parent_sector: str | None,
) -> None:
    """Add an individual watchlist stock for 3-level resonance & 2xATR risk tracking."""
    svc = _svc(ctx)
    spec, _ = svc.add_stock(symbol=symbol, name=name, parent_sector=parent_sector, refresh_snapshot=False)
    click.echo(f"Added watchlist stock {spec.symbol} ({spec.name}).")


@universe_group.command("remove")
@click.argument("symbol")
@click.pass_context
def universe_remove_cmd(ctx: click.Context, symbol: str) -> None:
    """Remove a custom sector or stock from the universe."""
    svc = _svc(ctx)
    svc.remove_asset(symbol, refresh_snapshot=False)
    click.echo(f"Removed {symbol.strip().upper()}.")


@cli.command("serve")
@click.option("--host", default=None, help="Bind host (defaults to settings.yaml server.host).")
@click.option("--port", type=int, default=None, help="Bind port (defaults to settings.yaml server.port).")
@click.option("--reload/--no-reload", default=True, help="Auto-reload server when Python/YAML files change.")
@click.pass_context
def serve_cmd(ctx: click.Context, host: str | None, port: int | None, reload: bool) -> None:
    """Launch the interactive Quant Cockpit Web Server."""
    cfg = load_app_config(ctx.obj["config_dir"])
    eff_host = host or str(cfg.server.get("host", "127.0.0.1"))
    eff_port = port or int(cfg.server.get("port", 8050))
    click.echo(f"Starting A-Share Quant Cockpit at http://{eff_host}:{eff_port}")
    if reload and ctx.obj["config_dir"] is None and ctx.obj["db_path"] is None:
        pkg_dir = Path(__file__).resolve().parent
        cfg_dir = pkg_dir.parents[1] / "config"
        watch_dirs = [str(pkg_dir)] + ([str(cfg_dir)] if cfg_dir.is_dir() else [])
        uvicorn.run(
            "stock_monitor.web.app:create_default_app",
            factory=True,
            host=eff_host,
            port=eff_port,
            reload=True,
            reload_dirs=watch_dirs,
        )
    else:
        app = create_app(config_dir=ctx.obj["config_dir"], db_path=ctx.obj["db_path"])
        uvicorn.run(app, host=eff_host, port=eff_port)
