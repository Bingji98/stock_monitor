"""Click CLI for A-Share Quantitative Regime & Barbell Rotation Dashboard."""

from __future__ import annotations

from pathlib import Path

import click
import uvicorn

from stock_monitor.catalog import INDICATORS_CATALOG
from stock_monitor.config import load_app_config
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import AssetClass, BarbellRole, ExchangeCalendar
from stock_monitor.domain.market_data import infer_board_type
from stock_monitor.domain.signals import validate_snapshot_contract
from stock_monitor.domain.universe import AssetSpec
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.web.app import create_app


def _bootstrap(config_dir: str | None, db_path: str | None) -> tuple[SQLiteStore, UniverseStore, DashboardEngine]:
    cfg = load_app_config(config_dir)
    resolved_db = Path(db_path) if db_path else (cfg.config_dir.parent / str(cfg.storage.get("sqlite_path", "data/stock_monitor.db")))
    store = SQLiteStore(resolved_db)
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    return store, uni, engine


@click.group()
@click.option("--config-dir", default=None, help="Path to YAML configuration directory.")
@click.option("--db-path", default=None, help="Override SQLite database path.")
@click.pass_context
def cli(ctx: click.Context, config_dir: str | None, db_path: str | None) -> None:
    """China A-Share Quantitative Regime, Tech Offense, Dividend Defense & Barbell Cockpit."""
    ctx.ensure_object(dict)
    ctx.obj["config_dir"] = config_dir
    ctx.obj["db_path"] = db_path


@cli.command("demo-init")
@click.option("--scenario", type=click.Choice(list(DashboardEngine.available_scenarios().keys())), default="balanced")
@click.option("--days", type=int, default=320, help="Historical trading days to generate.")
@click.pass_context
def demo_init_cmd(ctx: click.Context, scenario: str, days: int) -> None:
    """Seed realistic multi-asset demo market history and compute cockpit snapshot."""
    _store, _uni, engine = _bootstrap(ctx.obj["config_dir"], ctx.obj["db_path"])
    snap = engine.seed_demo_and_compute(scenario=scenario, lookback_days=days)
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
    store, _uni, engine = _bootstrap(ctx.obj["config_dir"], ctx.obj["db_path"])
    core_ids = {s.indicator_id for s in INDICATORS_CATALOG if s.category == "core_indicator"}
    snap_dict = store.load_latest_cockpit_snapshot(scenario=scenario)
    if not validate_snapshot_contract(snap_dict, required_indicator_ids=core_ids):
        row_cnt, _max_dt = store.get_breadth_stats()
        if scenario == "live":
            if row_cnt == 0:
                raise click.ClickException("No live market bars in SQLite. Run `stock-monitor sync` first.")
            snap_dict = engine.compute_snapshot(scenario="live").to_dict()
        elif scenario is None and row_cnt > 0:
            eff_scen = "live" if store.load_latest_cockpit_snapshot(scenario="live") is not None else "balanced"
            snap_dict = engine.compute_snapshot(scenario=eff_scen).to_dict()
        else:
            demo_scen = scenario or "balanced"
            if demo_scen not in DashboardEngine.available_scenarios():
                raise click.ClickException(f"Unknown scenario '{demo_scen}'.")
            snap_dict = engine.seed_demo_and_compute(scenario=demo_scen).to_dict()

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
    _store, _uni, engine = _bootstrap(ctx.obj["config_dir"], ctx.obj["db_path"])
    snap, _telemetry = engine.sync_realtime_and_compute(fast_incremental=False)
    click.echo(f"Live sync complete ({snap.as_of_date}): {snap.headline}")


@cli.command("backfill-breadth")
@click.option("--workers", type=click.IntRange(1, 64), default=24, help="Concurrent HTTP workers (1..64) for full-market K-line scan.")
@click.pass_context
def backfill_breadth_cmd(ctx: click.Context, workers: int) -> None:
    """One-time ~75s full-market ~5,200-stock historical backfill for exact Top-5% concentration & breadth."""
    _store, _uni, engine = _bootstrap(ctx.obj["config_dir"], ctx.obj["db_path"])
    snap, info = engine.backfill_full_breadth_and_compute(max_workers=workers)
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
    _store, uni, _engine = _bootstrap(ctx.obj["config_dir"], ctx.obj["db_path"])
    for a in uni.list_assets():
        click.echo(f"{a.symbol:<22} | {a.asset_class.value:<14} | {a.barbell_role.value:<10} | {a.name}")


@universe_group.command("add-sector")
@click.option("--symbol", required=True, help="Sector identifier, e.g. SECTOR:ROBOTICS")
@click.option("--name", required=True, help="English display name")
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
    store, uni, engine = _bootstrap(ctx.obj["config_dir"], ctx.obj["db_path"])
    sym = symbol.strip().upper()
    if not sym.startswith("SECTOR:"):
        sym = f"SECTOR:{sym}"
    mem_tuple = tuple(m.strip().upper() for m in members.split(",") if m.strip())
    spec = AssetSpec(
        symbol=sym,
        name=name.strip(),
        asset_class=AssetClass.SECTOR_BASKET,
        calendar=ExchangeCalendar.SSE,
        barbell_role=BarbellRole.OFFENSE if include_in_barbell else BarbellRole.WATCHLIST,
        include_in_barbell=include_in_barbell,
        members=mem_tuple,
    )
    uni.upsert_asset(spec)
    if store.load_latest_cockpit_snapshot(scenario="live") is not None:
        engine.sync_realtime_and_compute(fast_incremental=False)
    else:
        engine.seed_demo_and_compute(scenario="balanced", lookback_days=240)
    click.echo(f"Added custom sector {sym} ({len(mem_tuple)} members).")


@universe_group.command("add-stock")
@click.option("--symbol", required=True, help="Stock ticker, e.g. 603019.SH")
@click.option("--name", required=True, help="English company name")
@click.option("--parent-sector", default=None, help="Optional parent sector symbol")
@click.pass_context
def universe_add_stock_cmd(
    ctx: click.Context,
    symbol: str,
    name: str,
    parent_sector: str | None,
) -> None:
    """Add an individual watchlist stock for 3-level resonance & 2xATR risk tracking."""
    store, uni, engine = _bootstrap(ctx.obj["config_dir"], ctx.obj["db_path"])
    sym = symbol.strip().upper()
    spec = AssetSpec(
        symbol=sym,
        name=name.strip(),
        asset_class=AssetClass.EQUITY,
        board=infer_board_type(sym),
        calendar=ExchangeCalendar.SSE,
        barbell_role=BarbellRole.WATCHLIST,
        include_in_barbell=False,
        parent_sector=parent_sector.strip().upper() if parent_sector else None,
    )
    uni.upsert_asset(spec)
    if store.load_latest_cockpit_snapshot(scenario="live") is not None:
        engine.sync_realtime_and_compute(fast_incremental=False)
    else:
        engine.seed_demo_and_compute(scenario="balanced", lookback_days=240)
    click.echo(f"Added watchlist stock {sym} ({name}).")


@universe_group.command("remove")
@click.argument("symbol")
@click.pass_context
def universe_remove_cmd(ctx: click.Context, symbol: str) -> None:
    """Remove a custom sector or stock from the universe."""
    store, uni, engine = _bootstrap(ctx.obj["config_dir"], ctx.obj["db_path"])
    uni.remove_asset(symbol.strip().upper())
    scen = "live" if store.load_latest_cockpit_snapshot(scenario="live") is not None else "balanced"
    engine.compute_snapshot(scenario=scen)
    click.echo(f"Removed {symbol.strip().upper()}.")


@cli.command("serve")
@click.option("--host", default="127.0.0.1", help="Bind host.")
@click.option("--port", type=int, default=8050, help="Bind port.")
@click.option("--reload/--no-reload", default=True, help="Auto-reload server when Python source files change.")
@click.pass_context
def serve_cmd(ctx: click.Context, host: str, port: int, reload: bool) -> None:
    """Launch the interactive Quant Cockpit Web Server."""
    click.echo(f"Starting A-Share Quant Cockpit at http://{host}:{port}")
    if reload and ctx.obj["config_dir"] is None and ctx.obj["db_path"] is None:
        pkg_dir = Path(__file__).resolve().parent
        cfg_dir = pkg_dir.parents[1] / "config"
        watch_dirs = [str(pkg_dir)] + ([str(cfg_dir)] if cfg_dir.is_dir() else [])
        uvicorn.run(
            "stock_monitor.web.app:create_default_app",
            factory=True,
            host=host,
            port=port,
            reload=True,
            reload_dirs=watch_dirs,
        )
    else:
        app = create_app(config_dir=ctx.obj["config_dir"], db_path=ctx.obj["db_path"])
        uvicorn.run(app, host=host, port=port)
