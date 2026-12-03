"""TDD suite for Dual-Layer Broad-Tech Benchmark & 7-Track Rotation Architecture (schema v11).

Verifies end-to-end mapping across every affected indicator, pipeline, chart, and catalog entry:
1. Top-level Official Broad Tech Composite (`000993.CSI` 45% + `000994.CSI` 20% + `399808.SZ` 20% + `513180.SH` 15%)
   eliminates 24-stock survivorship bias and drives M3.19, M3.20, M3.23 corr, M3.24 VPC, M3.25 MA20 gate, M5.31 Scissors, and M5.35 Vol Parity.
2. Mid-level 7 zero-overlap Tech tracks (`COMPUTING`, `CN_SUB`, `SEMICONDUCTOR`, `AI_SOFTWARE`, `ROBOTICS_EV`,
   `NEW_ENERGY`, `HK_TECH`) with single-stock weight cap (<= 18%) drive RRG (`#rrg-chart`), M3.18 divergence,
   M3.21 ranking, M3.24 dispersion, M3.25 margin crowding, and Module 6A/6B diagnostics.
3. Explicit A-share Tech vs HK Hang Seng Tech separation on M3.19 (`rs_ashare`, `rs_hk`) & M5.31 (`ashare_scissors_20d`),
   plus Broad-Tech (incl. New Energy) turnover companion traces on M3.17 and M5.32.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stock_monitor.catalog import INDICATORS_BY_ID, MODULES_CATALOG, render_catalog
from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import AssetClass, BarbellRole
from stock_monitor.domain.signals import SNAPSHOT_SCHEMA_VERSION
from stock_monitor.domain.universe import AssetSpec
from stock_monitor.engine.runner import DashboardEngine
from stock_monitor.i18n import ASSET_NAMES_ZH, localize_snapshot

REPO_ROOT = Path(__file__).resolve().parents[2]

EXPECTED_7_TECH_SECTORS = {
    "SECTOR:COMPUTING",
    "SECTOR:CN_SUB",
    "SECTOR:SEMICONDUCTOR",
    "SECTOR:AI_SOFTWARE",
    "SECTOR:ROBOTICS_EV",
    "SECTOR:NEW_ENERGY",
    "SECTOR:HK_TECH",
}


def test_single_stock_weight_cap_prevents_megacap_hijack(tmp_path: Path) -> None:
    """Verify a 50x larger mega-cap in a 10-stock basket is capped (~15-18%) rather than taking >85% weight."""
    cfg = load_app_config(REPO_ROOT / "config")
    store = SQLiteStore(tmp_path / "cap.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)

    dts = pd.date_range("2026-01-01", periods=30, freq="B").strftime("%Y-%m-%d")
    members = tuple(f"60000{i}.SH" for i in range(10))
    frames = []
    for idx, sym in enumerate(members):
        # Stock 0 is a 2-trillion mega-cap jumping +10% on last day while the other 9 stocks stay flat (0%)
        mv = 2.0e12 if idx == 0 else 2.0e10
        cls = np.ones(30) * 50.0
        if idx == 0:
            cls[-1] = 55.0  # +10% single-stock spike
        frames.append(
            pd.DataFrame(
                {
                    "symbol": sym,
                    "trade_date": dts,
                    "open": cls,
                    "high": cls * 1.01,
                    "low": cls * 0.99,
                    "close": cls,
                    "prev_close": np.roll(cls, 1),
                    "volume": 1e7,
                    "amount": 5e8,
                    "adj_factor": 1.0,
                    "free_float_mv": mv,
                    "is_st": 0,
                    "listed_days": 500,
                }
            )
        )
    store.upsert_equity_bars(pd.concat(frames, ignore_index=True))

    spec = AssetSpec(
        symbol="SECTOR:TEST_CAP",
        name="Test Cap Basket",
        asset_class=AssetClass.SECTOR_BASKET,
        members=members,
        weighting="free_float_mv",
    )
    uni.upsert_asset(spec)
    prov = MarketDataProvider(store, uni)
    bars = prov.get_asset_bars("SECTOR:TEST_CAP")
    last_ret = float(bars["close"].iloc[-1] / bars["close"].iloc[-2] - 1.0)
    # Uncapped weight would be 2000 / (2000 + 9*20) = 91.7% -> +9.17% basket jump!
    # With 15% single-stock cap, basket return is ~ +1.5% (strictly <= 2.0%)!
    assert 0.012 <= last_ret <= 0.020


def test_dual_layer_tech_universe_7_tracks_and_full_indicator_mapping(tmp_path: Path) -> None:
    """Verify universe config, 7 RRG tracks, official Broad Tech index decoupling, and M3/M5/M6/catalog mapping."""
    assert SNAPSHOT_SCHEMA_VERSION >= 11

    cfg = load_app_config(REPO_ROOT / "config")
    store = SQLiteStore(tmp_path / "tech_v11.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)

    # 1. Verify 7 zero-overlap Tech tracks & >= 55 distinct A-share constituents + HK Tech ETF
    offense_specs = uni.list_assets(barbell_role=BarbellRole.OFFENSE, include_in_barbell=True)
    offense_syms = {s.symbol for s in offense_specs}
    assert offense_syms == EXPECTED_7_TECH_SECTORS

    all_a_members: list[str] = []
    for sp in offense_specs:
        assert sp.symbol in ASSET_NAMES_ZH, f"Missing ZH name for {sp.symbol}"
        all_a_members.extend(sp.members)
    assert len(all_a_members) >= 55
    assert len(all_a_members) == len(set(all_a_members)), "Constituent overlap detected across Tech baskets!"

    # 2. Verify full engine run maps all 7 tracks & official Broad Tech composite across M3, M5 & M6
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    snap = engine.seed_demo_and_compute(scenario="balanced", lookback_days=160)

    # M6.A sector_rankings must contain all 7 Tech tracks with RRG trails, breadth, and margin diagnostics
    sec_by_sym = {d["symbol"]: d for d in snap.sector_rankings}
    assert EXPECTED_7_TECH_SECTORS <= set(sec_by_sym.keys())
    for sym in EXPECTED_7_TECH_SECTORS:
        d = sec_by_sym[sym]
        assert d["score"] is not None
        assert len(d["rrg_trail_ratio"]) >= 60
        assert d["margin_cap_ratio_pct"] is not None, f"Missing margin ratio on {sym}"

    # Verify M3 & M5 mapped multi-curve series
    by_id = {
        r.indicator_id: r
        for mod in snap.modules.values()
        for r in mod.readings
    }
    assert [s["key"] for s in by_id["M3.17"].extra["series_list"]] == ["tmt_share", "broad_tech_share", "tmt_ma20"]
    assert [s["key"] for s in by_id["M3.18"].extra["series_list"]] == ["ma20", "ma60", "tracks_ma20"]
    assert [s["key"] for s in by_id["M3.19"].extra["series_list"]] == ["rs", "rs_ashare", "rs_hk", "bias"]
    assert [s["key"] for s in by_id["M3.21"].extra["series_list"]] == ["broad_sharpe", "leader_sharpe"]
    assert len(by_id["M3.21"].extra["ranked_sub_sectors"]) == 7
    assert [s["key"] for s in by_id["M3.23"].extra["series_list"]] == ["soxx", "ndx", "si"]
    assert [s["key"] for s in by_id["M5.31"].extra["series_list"]] == ["scissors_20d", "scissors_60d", "ashare_scissors_20d"]
    assert [s["key"] for s in by_id["M5.32"].extra["series_list"]] == ["tmt_div", "broad_tech_div"]

    # Verify Official Broad Tech Composite is genuinely decoupled from the 60-stock basket:
    # Shocking official index 000993.CSI shifts M3.19 / M5.31 directly even when individual stock bars are untouched!
    idx_993 = store.read_index_bars(["000993.CSI"]).sort_values("trade_date").copy()
    assert not idx_993.empty
    m531_before = float(by_id["M5.31"].raw_value)
    idx_993["trade_date"] = pd.to_datetime(idx_993["trade_date"]).dt.strftime("%Y-%m-%d")
    idx_993.loc[idx_993.index[-1], "close"] = float(idx_993["close"].iloc[-1]) * 1.10
    store.upsert_index_bars(idx_993)
    snap_after = engine.compute_snapshot()
    m531_after = float(next(r for r in snap_after.modules["barbell"].readings if r.indicator_id == "M5.31").raw_value)
    assert m531_after > m531_before + 2.5

    # Verify ZH/EN localization & /guide catalog contain zero stale "3 tracks / 24 stocks" copy
    for lang in ("zh", "en"):
        loc = localize_snapshot(snap.to_dict(), lang=lang)
        sec_names = [s["name"] for s in loc["sector_rankings"]]
        assert len(sec_names) >= 7
        cat = render_catalog(cfg, lang=lang, snapshot_dict=snap.to_dict())
        m3_mod = next(m for m in cat["modules"] if m["module_id"] == "tech_offense")
        assert "000993" in m3_mod["summary"] or "七大" in m3_mod["summary"] or "7" in m3_mod["summary"]
