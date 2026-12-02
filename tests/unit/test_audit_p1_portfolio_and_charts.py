"""TDD Batch 3 (P1/P2) reproducer suite for Audit Items D2, D4, D5, D6, D7, D8, and Section 3."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stock_monitor.catalog import render_catalog
from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import AssetClass, BarbellRole, ExchangeCalendar, SignalState
from stock_monitor.domain.signals import ScoreCard
from stock_monitor.domain.universe import AssetSpec
from stock_monitor.factors.basket_pipeline import evaluate_sector_basket
from stock_monitor.factors.equity_pipeline import evaluate_stock_diagnostics
from stock_monitor.i18n import ASSET_NAMES_ZH
from stock_monitor.modules.barbell import evaluate_barbell_module
from stock_monitor.modules.dividend_defense import evaluate_dividend_defense_module
from stock_monitor.modules.tech_offense import evaluate_tech_offense_module
from stock_monitor.web.charts import build_barbell_scissors_spec


def _config_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "config"


def test_d4_explicit_zero_scores_and_zero_percentiles_never_coerced_to_50(tmp_path: Path) -> None:
    """Audit D4 (P1): Legitimate 0.0 scores and 0.0th percentiles must never be turned into 50.0 via `or`."""
    cfg = load_app_config(_config_dir())
    store = SQLiteStore(tmp_path / "d4.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)

    dates = pd.bdate_range("2026-06-01", periods=90).strftime("%Y-%m-%d").tolist()

    # 1. Watchlist stock with broad_score == 0.0 MUST trigger BEARISH_EXIT (not bypass >=35 gate as 50.0!)
    store.upsert_equity_bars(
        pd.DataFrame(
            [
                {
                    "symbol": "300308.SZ",
                    "trade_date": dt,
                    "open": 400.0 + i,
                    "high": 405.0 + i,
                    "low": 398.0 + i,
                    "close": 402.0 + i,
                    "prev_close": 401.0 + i,
                    "volume": 2e7,
                    "amount": 5e9,
                    "adj_factor": 1.0,
                    "free_float_mv": 3e11,
                    "is_st": 0,
                    "listed_days": 999,
                }
                for i, dt in enumerate(dates)
            ]
        )
    )
    store.upsert_index_bars(
        pd.DataFrame(
            [
                {
                    "symbol": "000300.SH",
                    "trade_date": dt,
                    "open": 4000.0,
                    "high": 4010.0,
                    "low": 3990.0,
                    "close": 4000.0,
                    "amount": 3e11,
                    "pe_ttm": 13.0,
                    "div_yield_ttm": 2.8,
                    "ma20_breadth_pct": 55.0,
                    "ma60_breadth_pct": 52.0,
                }
                for dt in dates
            ]
        )
    )
    provider = MarketDataProvider(store, uni)
    stk_spec = uni.get_asset("300308.SZ")
    assert stk_spec is not None
    stk_diag = evaluate_stock_diagnostics(
        stk_spec,
        provider,
        cfg,
        broad_score=0.0,
        sector_diagnostics={"SECTOR:COMPUTING": {"crowding_percentile_3y": 40.0}},
    )
    assert stk_diag["signal"] == SignalState.BEARISH_EXIT.value

    # 2. Dividend spread strictly decreasing -> 0.0th percentile + crowded turnover -> MUST trigger C4 exit!
    store.upsert_index_bars(
        pd.DataFrame(
            [
                {
                    "symbol": "000922.CSI",
                    "trade_date": dt,
                    "open": 5500.0,
                    "high": 5520.0,
                    "low": 5480.0,
                    "close": 5500.0 + i * 2.0,
                    "amount": 1.8e11,  # 10% of 1.8T All-A -> crowded!
                    "pe_ttm": 9.0,
                    "div_yield_ttm": 6.0 - i * 0.03,  # Strictly falling -> 0.0th percentile on last bar!
                    "ma20_breadth_pct": 55.0,
                    "ma60_breadth_pct": 55.0,
                }
                for i, dt in enumerate(dates)
            ]
            + [
                {
                    "symbol": "000985.CSI",
                    "trade_date": dt,
                    "open": 5000.0,
                    "high": 5010.0,
                    "low": 4990.0,
                    "close": 5000.0,
                    "amount": 1.8e12,
                    "pe_ttm": 17.0,
                    "div_yield_ttm": 2.0,
                    "ma20_breadth_pct": 55.0,
                    "ma60_breadth_pct": 55.0,
                }
                for dt in dates
            ]
        )
    )
    store.upsert_macro_series(
        pd.DataFrame([{"series_id": "CN10Y", "calendar": "SSE", "trade_date": dt, "value": 1.80} for dt in dates])
    )
    div_card, _ = evaluate_dividend_defense_module(provider, cfg)
    c4_rule = next(c for c in div_card.checklist if c.rule_id == "DIV_EXIT_VALUE_TRAP_OR_REFLATION")
    assert c4_rule.triggered is True

    # 3. Barbell scissors at 0.0th percentile -> MUST trigger BULLISH_ENTRY snap-back (not 50.0 neutral!)
    dt_idx = pd.to_datetime(dates)
    tech_c = pd.Series(1000.0 * np.exp(-np.linspace(0.0, 0.35, len(dates)) ** 2), index=dt_idx)
    div_c = pd.Series(1000.0 * np.exp(np.linspace(0.0, 0.25, len(dates)) ** 2), index=dt_idx)
    dummy = ScoreCard("x", "x", 50.0, SignalState.NEUTRAL_HOLD, "x", ())
    bb_card, _ = evaluate_barbell_module(
        provider,
        cfg,
        broad_card=dummy,
        smart_card=dummy,
        tech_card=dummy,
        div_card=dummy,
        smart_meta={},
        tech_meta={"tech_composite_close": tech_c},
        div_meta={"div_close": div_c},
    )
    r_sc = next(r for r in bb_card.readings if r.indicator_id == "M5.31")
    assert r_sc.percentile_3y == pytest.approx(0.0, abs=1e-6)
    assert r_sc.signal == SignalState.BULLISH_ENTRY


def test_d5_barbell_dual_overheat_defense_basis_vote_and_honest_master_stats(tmp_path: Path) -> None:
    """Audit D5 (P1): Simultaneous Tech-Overheat + Dividend-Exit must de-risk to Cash/Bond, not 55% Dividend."""
    cfg = load_app_config(_config_dir())
    store = SQLiteStore(tmp_path / "d5.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    provider = MarketDataProvider(store, uni)

    dates = pd.bdate_range("2026-06-01", periods=90)
    tech_c = pd.Series(np.linspace(1000.0, 1250.0, 90), index=dates)
    div_c = pd.Series(np.linspace(1000.0, 1120.0, 90), index=dates)

    b_card = ScoreCard("broad_market", "Broad", 58.0, SignalState.NEUTRAL_HOLD, "", ())
    sm_card = ScoreCard("smart_money", "Smart", 56.0, SignalState.NEUTRAL_HOLD, "", ())
    t_card = ScoreCard("tech_offense", "Tech", 45.0, SignalState.BEARISH_EXIT, "", ())
    d_card = ScoreCard("dividend_defense", "Div", 38.0, SignalState.BEARISH_EXIT, "", ())

    bb_card, alloc = evaluate_barbell_module(
        provider,
        cfg,
        broad_card=b_card,
        smart_card=sm_card,
        tech_card=t_card,
        div_card=d_card,
        smart_meta={"is_double_kill": False, "ih_im_basis_spread": 8.5, "tl_10d_up": True},
        tech_meta={"tech_composite_close": tech_c, "tmt_overcrowded": True},
        div_meta={"div_close": div_c, "div_exit_triggered": True},
    )

    # Must classify into DUAL_OVERHEAT_DEFENSE (WARNING) rather than DIVIDEND_DEFENSE when both legs fire alerts!
    assert alloc["recommended_regime"].value == "dual_overheat_defense"
    assert bb_card.state == SignalState.WARNING
    assert alloc["trigger_summary"]["tmt_overcrowded"] is True
    assert alloc["trigger_summary"]["div_exit_triggered"] is True

    # M5.34 must NOT fake percentile_3y = raw_value when no real score series was passed
    r_m = next(r for r in bb_card.readings if r.indicator_id == "M5.34")
    assert r_m.percentile_3y != r_m.raw_value


def test_d6_covariance_aware_marginal_risk_contribution_exact_euler_math(tmp_path: Path) -> None:
    """Audit D6 (P1): Equal weights with 30% vs 10% vol and 0 correlation must yield 90.0% Tech risk share, not 75%."""
    cfg = load_app_config(_config_dir())
    store = SQLiteStore(tmp_path / "d6.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    provider = MarketDataProvider(store, uni)

    dates = pd.bdate_range("2026-08-01", periods=80)
    # Construct exact orthogonal 20-bar return vectors (dot product == 0 -> sample corr == 0.0!)
    # Pattern a: [+1, -1, +1, -1, ...] (mean 0), Pattern b: [+1, +1, -1, -1, ...] (mean 0, sum(a*b) == 0!)
    a_pat = np.tile([1.0, -1.0, 1.0, -1.0], 20)
    b_pat = np.tile([1.0, 1.0, -1.0, -1.0], 20)
    # Scale so 20D annualized vol of Tech is exactly 3x Dividend (e.g. 30% vs 10%)
    t_ret = a_pat * (0.30 / np.sqrt(252.0)) * np.sqrt(19.0 / 20.0)
    d_ret = b_pat * (0.10 / np.sqrt(252.0)) * np.sqrt(19.0 / 20.0)

    tech_c = pd.Series(1000.0 * np.cumprod(1.0 + t_ret), index=dates)
    div_c = pd.Series(1000.0 * np.cumprod(1.0 + d_ret), index=dates)

    dummy = ScoreCard("x", "x", 55.0, SignalState.NEUTRAL_HOLD, "x", ())
    bb_card, alloc = evaluate_barbell_module(
        provider,
        cfg,
        broad_card=dummy,
        smart_card=dummy,
        tech_card=dummy,
        div_card=dummy,
        smart_meta={"is_double_kill": False},
        tech_meta={"tech_composite_close": tech_c, "tmt_overcrowded": False},
        div_meta={"div_close": div_c, "div_exit_triggered": False},
    )
    assert alloc["recommended_regime"].value == "balanced_barbell"

    r_rp = next(r for r in bb_card.readings if r.indicator_id == "M5.35")
    # 1:1 equal-capital Euler variance contribution: 30^2 / (30^2 + 10^2) = 900 / 1000 = 90.0%!
    assert r_rp.extra["active_tech_risk_contrib_pct"] == pytest.approx(90.0, abs=0.5)
    assert r_rp.signal == SignalState.WARNING


def test_d7_paired_history_dates_and_strict_751_bar_gate_for_750d(tmp_path: Path) -> None:
    """Audit D7 (P2): history_dates must match history_values 1:1, and 300 bars must return None for 750D."""
    cfg = load_app_config(_config_dir())
    store = SQLiteStore(tmp_path / "d7.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)

    dates = pd.bdate_range("2025-09-01", periods=300).strftime("%Y-%m-%d").tolist()
    store.upsert_index_bars(
        pd.DataFrame(
            [
                {
                    "symbol": sym,
                    "trade_date": dt,
                    "open": 4000.0 + i,
                    "high": 4020.0 + i,
                    "low": 3990.0 + i,
                    "close": 4010.0 + i,
                    "amount": 1.5e12 if sym == "000985.CSI" else 6e10,
                    "pe_ttm": 13.0,
                    "div_yield_ttm": 4.5,
                    "ma20_breadth_pct": 55.0,
                    "ma60_breadth_pct": 52.0,
                }
                for sym in ("000300.SH", "000985.CSI", "000922.CSI", "H00922.CSI")
                for i, dt in enumerate(dates)
            ]
        )
    )
    provider = MarketDataProvider(store, uni)
    div_spec = uni.get_asset("000922.CSI")
    assert div_spec is not None
    sec_diag = evaluate_sector_basket(div_spec, provider, cfg)
    # 300 bars (< 751) -> ret_750d_pct MUST be None (not 300-bar return disguised as 3Y!)
    assert sec_diag["ret_750d_pct"] is None
    assert sec_diag["ret_250d_pct"] is not None

    dt_idx = pd.to_datetime(dates)
    tech_c = pd.Series(np.linspace(1000.0, 1300.0, 300), index=dt_idx)
    div_c = pd.Series(np.linspace(1000.0, 1100.0, 300), index=dt_idx)
    dummy = ScoreCard("x", "x", 55.0, SignalState.NEUTRAL_HOLD, "x", ())
    bb_card, _ = evaluate_barbell_module(
        provider,
        cfg,
        broad_card=dummy,
        smart_card=dummy,
        tech_card=dummy,
        div_card=dummy,
        smart_meta={},
        tech_meta={"tech_composite_close": tech_c},
        div_meta={"div_close": div_c},
    )
    spec = build_barbell_scissors_spec(bb_card.to_dict())
    trace = spec["data"][0]
    assert len(trace["x"]) == len(trace["y"]) == 280  # 300 - 20 pct_change warmup = 280 paired points!


def test_d8_tech_composite_daily_equal_weight_eliminates_start_date_drift(tmp_path: Path) -> None:
    """Audit D8 (P1): Tech composite index must equal-weight daily basket returns without iloc[0] drift."""
    cfg = load_app_config(_config_dir())
    store = SQLiteStore(tmp_path / "d8.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)

    # Remove default offense baskets and register two clean 1-stock offense baskets A and B
    for sp in list(uni.list_assets(barbell_role=BarbellRole.OFFENSE)):
        uni.remove_asset(sp.symbol)
    uni.upsert_asset(
        AssetSpec(
            symbol="SECTOR:TEST_A",
            name="Test A",
            asset_class=AssetClass.SECTOR_BASKET,
            calendar=ExchangeCalendar.SSE,
            barbell_role=BarbellRole.OFFENSE,
            include_in_barbell=True,
            members=("688001.SH",),
        )
    )
    uni.upsert_asset(
        AssetSpec(
            symbol="SECTOR:TEST_B",
            name="Test B",
            asset_class=AssetClass.SECTOR_BASKET,
            calendar=ExchangeCalendar.SSE,
            barbell_role=BarbellRole.OFFENSE,
            include_in_barbell=True,
            members=("688002.SH",),
        )
    )

    dates = pd.bdate_range("2026-06-01", periods=70).strftime("%Y-%m-%d").tolist()
    # Stock A quadruples over days 0..68 (100 -> 400), then drops -10% on day 69 (400 -> 360)
    a_px = list(np.linspace(100.0, 400.0, 69)) + [360.0]
    # Stock B stays at 100 over days 0..68, then rises +10% on day 69 (100 -> 110)
    b_px = [100.0] * 69 + [110.0]

    eq_rows = []
    for sym, arr in [("688001.SH", a_px), ("688002.SH", b_px)]:
        for i, dt in enumerate(dates):
            px = arr[i]
            eq_rows.append(
                {
                    "symbol": sym,
                    "trade_date": dt,
                    "open": px,
                    "high": px * 1.01,
                    "low": px * 0.99,
                    "close": px,
                    "prev_close": arr[max(0, i - 1)],
                    "volume": 1e7,
                    "amount": 1e9,
                    "adj_factor": 1.0,
                    "free_float_mv": 1e11,
                    "is_st": 0,
                    "listed_days": 999,
                }
            )
    store.upsert_equity_bars(pd.DataFrame(eq_rows))
    store.upsert_index_bars(
        pd.DataFrame(
            [
                {
                    "symbol": sym,
                    "trade_date": dt,
                    "open": 4000.0,
                    "high": 4010.0,
                    "low": 3990.0,
                    "close": 4000.0,
                    "amount": 1.5e12,
                    "pe_ttm": 14.0,
                    "div_yield_ttm": 2.5,
                    "ma20_breadth_pct": 55.0,
                    "ma60_breadth_pct": 52.0,
                }
                for sym in ("000300.SH", "000985.CSI")
                for dt in dates
            ]
        )
    )

    _, tech_meta = evaluate_tech_offense_module(MarketDataProvider(store, uni), cfg)
    tc = tech_meta["tech_composite_close"]
    last_ret = float(tc.iloc[-1] / tc.iloc[-2] - 1.0)
    # Daily equal-weight return of (-10% and +10%) MUST be 0.0%, NOT -6.0% start-date drifted!
    assert last_ret == pytest.approx(0.0, abs=1e-6)


def test_d2_and_section3_catalog_and_i18n_accurate_labels_and_calibrated_tone() -> None:
    """Audit D2 & Section 3: 000922.CSI is CSI Dividend (中证红利), and catalog avoids overconfident claims."""
    assert ASSET_NAMES_ZH["000922.CSI"] == "中证红利"
    cfg = load_app_config(_config_dir())
    cat_zh = render_catalog(cfg, lang="zh")
    full_txt = str(cat_zh)
    assert "实现" in full_txt and "股息率" in full_txt
    assert "必涨" not in full_txt
