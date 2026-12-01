"""Click CLI for A-Share Quantitative Regime & Barbell Rotation Dashboard."""

from __future__ import annotations

from pathlib import Path

import click
import uvicorn

from stocks_index.config import load_app_config
from stocks_index.data.sources.akshare_source import AKShareSource
from stocks_index.data.sources.demo_source import DEMO_SCENARIOS, DemoScenarioSource
from stocks_index.data.sqlite_store import SQLiteStore
from stocks_index.data.universe_store import UniverseStore
from stocks_index.domain.enums import AssetClass, BarbellRole, ExchangeCalendar
from stocks_index.domain.market_data import infer_board_type
from stocks_index.domain.universe import AssetSpec
from stocks_index.engine.runner import DashboardEngine
from stocks_index.web.app import create_app


def _bootstrap(config_dir: str | None, db_path: str | None) -> tuple[SQLiteStore, UniverseStore, DashboardEngine]:
    cfg = load_app_config(config_dir)
    resolved_db = Path(db_path) if db_path else (cfg.config_dir.parent / str(cfg.storage.get("sqlite_path", "data/stocks_index.db")))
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
@click.option("--scenario", type=click.Choice(list(DEMO_SCENARIOS.keys())), default="balanced")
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
    """Display the latest computed 3D Master Cockpit & Barbell allocation status."""
    store, _uni, engine = _bootstrap(ctx.obj["config_dir"], ctx.obj["db_path"])
    snap_dict = store.load_latest_cockpit_snapshot(scenario=scenario)
    if snap_dict is None:
        snap_dict = engine.seed_demo_and_compute(scenario=scenario or "balanced").to_dict()

    click.echo(f"=== A-Share Barbell Cockpit ({snap_dict['as_of_date']}) ===")
    click.echo(f"Recommended Regime : {snap_dict['recommended_regime']}")
    click.echo(
        f"Target Allocation  : Tech {snap_dict['suggested_tech_weight_pct']}% | "
        f"Dividend {snap_dict['suggested_dividend_weight_pct']}% | "
        f"Cash/Bond {snap_dict['suggested_cash_bond_pct']}%"
    )
    click.echo(f"Headline           : {snap_dict['headline']}")
    for note in snap_dict.get("action_notes", []):
        click.echo(f"  * {note}")


@cli.command("sync")
@click.option("--start-date", default="20230101", help="Start date YYYYMMDD for live AKShare sync.")
@click.pass_context
def sync_cmd(ctx: click.Context, start_date: str) -> None:
    """Sync live A-share equities & China bond yields via AKShare (requires akshare installed)."""
    store, uni, engine = _bootstrap(ctx.obj["config_dir"], ctx.obj["db_path"])
    ak_src = AKShareSource()
    ak_src.ingest_china_bond_yields(store, start_date=start_date)
    for spec in uni.list_assets(asset_class=AssetClass.EQUITY):
        ak_src.ingest_single_equity(store, spec.symbol, start_date=start_date)
    snap = engine.compute_snapshot(scenario="live")
    click.echo(f"Live sync complete ({snap.as_of_date}): {snap.headline}")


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
    DemoScenarioSource(scenario="balanced", lookback_days=240).ingest_all(store, uni.list_assets())
    engine.compute_snapshot(scenario="balanced")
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
    DemoScenarioSource(scenario="balanced", lookback_days=240).ingest_all(store, uni.list_assets())
    engine.compute_snapshot(scenario="balanced")
    click.echo(f"Added watchlist stock {sym} ({name}).")


@universe_group.command("remove")
@click.argument("symbol")
@click.pass_context
def universe_remove_cmd(ctx: click.Context, symbol: str) -> None:
    """Remove a custom sector or stock from the universe."""
    _store, uni, engine = _bootstrap(ctx.obj["config_dir"], ctx.obj["db_path"])
    uni.remove_asset(symbol.strip().upper())
    engine.compute_snapshot(scenario="balanced")
    click.echo(f"Removed {symbol.strip().upper()}.")


@cli.command("serve")
@click.option("--host", default="127.0.0.1", help="Bind host.")
@click.option("--port", type=int, default=8050, help="Bind port.")
@click.pass_context
def serve_cmd(ctx: click.Context, host: str, port: int) -> None:
    """Launch the interactive English Quant Cockpit Web Server."""
    app = create_app(config_dir=ctx.obj["config_dir"], db_path=ctx.obj["db_path"])
    click.echo(f"Starting A-Share Quant Cockpit at http://{host}:{port}")
    uvicorn.run(app, host=host, port=port)
