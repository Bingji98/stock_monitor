"""TDD contract suite for V3 Full-Project Architecture, Data-Source & 51-Indicator Audit (`Schema v15`)."""

from __future__ import annotations

import ast
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from starlette.testclient import TestClient

from stock_monitor.catalog import render_catalog
from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.chart_spec import get_indicator_axis_spec
from stock_monitor.domain.enums import SignalState
from stock_monitor.domain.signals import SNAPSHOT_SCHEMA_VERSION, IndicatorReading, ScoreCard
from stock_monitor.factors.scoring import reconstruct_module_score_series
from stock_monitor.i18n import OI_RESONANCE_ZH
from stock_monitor.modules.barbell import evaluate_barbell_module
from stock_monitor.modules.dividend_defense import evaluate_dividend_defense_module
from stock_monitor.web.app import create_app

REPO_ROOT = Path(__file__).resolve().parents[2]


def _imported_modules(py_path: Path) -> set[str]:
    tree = ast.parse(py_path.read_text(encoding="utf-8"))
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mods.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module)
    return mods


def test_track_a_inward_dependency_and_cockpit_service_boundaries(tmp_path: Path) -> None:
    """Track A: Strict inward dependencies, CockpitService, IndicatorMeta, dynamic ChartSpec & ui_meta."""
    assert SNAPSHOT_SCHEMA_VERSION >= 15

    # 1. web/app.py and cli.py must NEVER import data/* or engine/runner; factors/scoring.py must NEVER import catalog/*
    web_imports = _imported_modules(REPO_ROOT / "src/stock_monitor/web/app.py")
    assert not any(m.startswith("stock_monitor.data") for m in web_imports), web_imports
    assert "stock_monitor.engine.runner" not in web_imports

    cli_imports = _imported_modules(REPO_ROOT / "src/stock_monitor/cli.py")
    assert not any(m.startswith("stock_monitor.data") for m in cli_imports), cli_imports
    assert "stock_monitor.engine.runner" not in cli_imports

    scoring_imports = _imported_modules(REPO_ROOT / "src/stock_monitor/factors/scoring.py")
    assert not any(m.startswith("stock_monitor.catalog") for m in scoring_imports), scoring_imports

    uni_imports = _imported_modules(REPO_ROOT / "src/stock_monitor/data/universe_store.py")
    assert "stock_monitor.config" not in uni_imports

    # 2. Canonical domain/indicator_meta.py & engine/service.py exist and cover all 44 core indicators
    from stock_monitor.domain.indicator_meta import INDICATOR_META_BY_ID
    from stock_monitor.engine.service import CockpitService

    core_meta = {k: v for k, v in INDICATOR_META_BY_ID.items() if v.category == "core_indicator"}
    assert len(core_meta) == 46
    assert hasattr(CockpitService, "get_cockpit_payload")
    assert hasattr(CockpitService, "add_sector")
    assert hasattr(CockpitService, "add_stock")
    assert hasattr(CockpitService, "remove_asset")

    # 3. Chart reference lines dynamically reflect config/indicators.yaml (zero drifted constants!)
    cfg = load_app_config(REPO_ROOT / "config")
    ax_108 = get_indicator_axis_spec("M1.08", cfg)
    assert any(abs(rl.value - 10.8) < 1e-6 for rl in ax_108.ref_lines)
    ax_103 = get_indicator_axis_spec("M1.03", cfg)
    assert any(abs(rl.value - 82.0) < 1e-6 for rl in ax_103.ref_lines)
    ax_317 = get_indicator_axis_spec("M3.17", cfg)
    assert any(abs(rl.value - 17.5) < 1e-6 for rl in ax_317.ref_lines)

    # 4. /api/v1/cockpit exposes payload-driven ui_meta (expected_schema_version & non_tick_units)
    app = create_app(config_dir=REPO_ROOT / "config", db_path=tmp_path / "svc.db", default_mode="demo")
    with TestClient(app) as client:
        res = client.get("/api/v1/cockpit?scenario=balanced&lang=zh")
        assert res.status_code == 200
        payload = res.json()
        assert "ui_meta" in payload
        assert payload["ui_meta"]["expected_schema_version"] == SNAPSHOT_SCHEMA_VERSION
        assert "non_tick_units" in payload["ui_meta"]


def test_track_b_corporate_actions_hsahp_margin_and_live_bs_options(tmp_path: Path) -> None:
    """Track B: Exact corporate-action adj_factor, raw HK kline, RPTA_RZRQ_LSHJ T+1 margin & dividend-aware BS IV."""
    from stock_monitor.data.sources.live_breadth_backfill import _parse_qq_kline_payload
    from stock_monitor.data.sources.live_options_backfill import _bs_iv

    # 1. BYD 2025-07-29 10派39.74元送8股转12股 (3x split + 3.974 cash div):
    #    - Zero artificial drop across ex-date
    #    - Post-ex-date daily return on adj_close matches raw_close return 1:1 (zero additive attenuation!)
    #    - Pre-split historical float_mv adjusted by split_factor stays ~300B instead of 900B!
    sample_payload = {
        "data": {
            "sz002594": {
                "day": [
                    ["2025-07-25", "340.0", "337.93", "342.0", "336.0", "100000", {}, "0", "337930.0"],
                    ["2025-07-28", "338.0", "337.00", "339.0", "335.0", "100000", {}, "0", "337000.0"],
                    [
                        "2025-07-29",
                        "111.0",
                        "111.42",
                        "113.0",
                        "110.0",
                        "300000",
                        {"fh_sh": "39.74", "FHcontent": "10派39.74元送8股转12股"},
                        "0",
                        "334260.0",
                    ],
                    ["2025-07-30", "111.0", "108.70", "111.5", "108.0", "280000", {}, "0", "304360.0"],
                ]
            }
        }
    }
    parsed = _parse_qq_kline_payload(sample_payload, "sz002594")
    assert "adj_factor" in parsed.columns and "split_factor" in parsed.columns
    adj_c = parsed["close"] * parsed["adj_factor"]
    # Ex-date ref price = (337.00 - 3.974) / 3.0 = 111.00867 -> ex-day true return = 111.42 / 111.00867 - 1 = +0.3705%
    assert (adj_c.iloc[2] / adj_c.iloc[1] - 1.0) == pytest.approx(111.42 / ((337.00 - 3.974) / 3.0) - 1.0, rel=1e-4)
    # Ordinary day (07-29 -> 07-30): multiplicative adj return MUST equal raw return 108.70/111.42 - 1 EXACTLY!
    assert (adj_c.iloc[3] / adj_c.iloc[2] - 1.0) == pytest.approx(108.70 / 111.42 - 1.0, rel=1e-6)
    # Split factor jumps 3.0x on 2025-07-29 so share-count-consistent MV has zero 3x pre-split inflation
    assert (parsed["split_factor"].iloc[2] / parsed["split_factor"].iloc[1]) == pytest.approx(3.0, rel=1e-6)

    # 2. live_margin_sync.py must query live RPTA_RZRQ_LSHJ (never broken RPT_RZRQ_LSHJ)
    mrg_src = (REPO_ROOT / "src/stock_monitor/data/sources/live_margin_sync.py").read_text(encoding="utf-8")
    assert "RPTA_RZRQ_LSHJ" in mrg_src
    assert '"RPT_RZRQ_LSHJ"' not in mrg_src

    # 3. Black-Scholes IV solver supports continuous dividend yield `q` (Call IV increases when q > 0)
    iv_no_div = _bs_iv(price=85.0, spot=4000.0, strike=4000.0, t_years=0.25, r=0.018, is_call=True, q=0.0)
    iv_with_div = _bs_iv(price=85.0, spot=4000.0, strike=4000.0, t_years=0.25, r=0.018, is_call=True, q=0.026)
    assert iv_no_div is not None and iv_with_div is not None
    assert iv_with_div > iv_no_div + 0.01

    # 4. Live intraday CFFEX MO (`P_OP_mo`) option chain computes real BS IV, PCR & 25D Skew
    from datetime import date
    from stock_monitor.data.sources.live_options_backfill import bs_option_price
    from stock_monitor.data.sources.live_source import LiveMarketSource

    src = LiveMarketSource(lookback_bars=120)

    class _FakeMoResp:
        status_code = 200

        def __init__(self, text: str) -> None:
            self.text = text

    def _fake_mo_get(_cl: object, url: str, retries: int = 2) -> _FakeMoResp:
        assert "P_OP_mo" in url
        spot = 6000.0
        t_yr = 25.0 / 365.0
        lines: list[str] = []
        for k in (5800, 5900, 6000, 6100, 6200):
            for cp, is_c, sig in (("C", True, 0.24), ("P", False, 0.27)):
                px = bs_option_price(spot, float(k), t_yr, 0.018, sig, is_c, q=0.011)
                fields = ["0"] * 50
                fields[1] = f"{px * 0.99:.2f}"
                fields[2] = f"{px:.2f}"
                fields[3] = f"{px * 1.01:.2f}"
                fields[5] = "4200" if not is_c else "3500"
                fields[7] = str(k)
                fields[41] = "1800" if not is_c else "1500"
                fields[45] = cp
                fields[47] = "25"
                lines.append(f'var hq_str_P_OP_mo2612{cp}{k}="{",".join(fields)}";')
        return _FakeMoResp("\n".join(lines))

    src._get_with_retry = _fake_mo_get  # type: ignore[method-assign]
    mo_live = src._fetch_cffex_mo_live(None, 6000.0, date(2026, 12, 1))  # type: ignore[arg-type]
    assert 22.0 <= mo_live["ivix"] <= 28.0
    assert mo_live["oi_pcr"] == pytest.approx(4200.0 / 3500.0, rel=1e-2)
    assert mo_live["skew_25d"] == pytest.approx(-3.0, abs=0.8)


def test_track_c_causality_roll_safe_futures_euler_m535_and_score_series(tmp_path: Path) -> None:
    """Track C: Zero .bfill() in data/, roll-safe futures returns, contrarian M4.31 score, Euler M5.35 & M4.30 math."""
    # 1. Zero lookahead .bfill() anywhere in src/stock_monitor/data/
    for p in sorted((REPO_ROOT / "src/stock_monitor/data").rglob("*.py")):
        txt = p.read_text(encoding="utf-8")
        assert ".bfill(" not in txt, f"Lookahead .bfill() still present in {p.relative_to(REPO_ROOT)}"

    # 2. Roll-safe futures return operator neutralizes contract-roll basis jumps (front_dte jumping upward)
    from stock_monitor.operators.derivatives import compute_roll_safe_futures_returns

    fut_df = pd.DataFrame(
        {
            "front_price": [1500.0, 1515.0, 1410.0, 1424.1],  # -6.93% backwardation gap on index 2 when rolling!
            "front_dte": [6, 5, 95, 94],
        },
        index=pd.to_datetime(["2026-08-26", "2026-08-27", "2026-08-28", "2026-08-31"]),
    )
    safe_ret = compute_roll_safe_futures_returns(fut_df)
    assert safe_ret.iloc[1] == pytest.approx(0.01, rel=1e-4)
    assert abs(float(safe_ret.iloc[2])) < 1e-9  # Roll-switch jump neutralized instead of -6.93% crash!
    assert safe_ret.iloc[3] == pytest.approx(0.01, rel=1e-4)

    # 3. reconstruct_module_score_series scores M4.31 Golden Pit (-11% drawdown) HIGHER than 0% peak!
    dts = pd.bdate_range("2025-01-02", periods=120).strftime("%Y-%m-%d").tolist()
    # First 100 bars near -1% peak, last 20 bars dip into -10% Golden Pit -> lowest percentile_3y at end!
    dd_vals = [-1.0 - 0.02 * (i % 5) for i in range(100)] + [-10.5 for _ in range(20)]
    r_431 = IndicatorReading(
        indicator_id="M4.31",
        name="Golden Pit",
        module="dividend_defense",
        raw_value=-10.5,
        unit="%",
        percentile_3y=5.0,
        zscore_3y=-1.8,
        delta_5d=-2.0,
        delta_20d=-9.5,
        signal=SignalState.BULLISH_ENTRY,
        interpretation="Golden pit",
        extra={"history_dates": dts, "history_values": dd_vals},
    )
    div_card = ScoreCard("dividend_defense", "Div", 82.0, SignalState.BULLISH_ENTRY, "ok", (r_431,))
    hist_sc = reconstruct_module_score_series(div_card, pct_window=100, min_periods=30)
    # At dts[75] (75 % 5 == 0, dd = -1.00 near 0% peak), percentile is ~90% -> contrarian score ~10,
    # whereas at Golden Pit (-10.5% at end), percentile is ~9% -> contrarian score ~91!
    assert float(hist_sc.iloc[-2]) > float(hist_sc.loc[pd.Timestamp(dts[75])]) + 50.0

    # 4. M5.35 primary reading & curve track 1:1 Euler Tech Variance Share (~90%), NOT inverse-vol (~25%)!
    cfg = load_app_config(REPO_ROOT / "config")
    store = SQLiteStore(tmp_path / "c.db")
    store.init_schema()
    uni = UniverseStore(cfg.assets, store)
    provider = MarketDataProvider(store, uni)

    b_dts = pd.bdate_range("2026-06-01", periods=80)
    a_pat = np.tile([1.0, -1.0, 1.0, -1.0], 20)
    b_pat = np.tile([1.0, 1.0, -1.0, -1.0], 20)
    tech_c = pd.Series(1000.0 * np.cumprod(1.0 + a_pat * (0.30 / np.sqrt(252.0))), index=b_dts)
    div_c = pd.Series(1000.0 * np.cumprod(1.0 + b_pat * (0.10 / np.sqrt(252.0))), index=b_dts)
    dummy = ScoreCard("x", "x", 55.0, SignalState.NEUTRAL_HOLD, "x", ())
    bb_card, _ = evaluate_barbell_module(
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
    r_35 = next(r for r in bb_card.readings if r.indicator_id == "M5.35")
    assert r_35.raw_value == pytest.approx(90.0, abs=0.6)
    assert r_35.extra["history_values"][-1] == pytest.approx(90.0, abs=0.6)

    # 5. M4.30 60D realized dividend yield is 0.0% when TR/P == 1.0 across a +30% pure price rally!
    s_dts = [d.strftime("%Y-%m-%d") for d in b_dts]
    px_rally = np.linspace(4000.0, 5200.0, len(s_dts))
    store.upsert_index_bars(
        pd.DataFrame(
            [
                {"symbol": sym, "trade_date": dt, "open": p, "high": p, "low": p, "close": p * (1.25 if sym == "H00922.CSI" else 1.0), "amount": 5e10, "div_yield_ttm": 4.5}
                for sym in ("000922.CSI", "H00922.CSI", "000985.CSI")
                for dt, p in zip(s_dts, px_rally)
            ]
        )
    )
    div_res, _ = evaluate_dividend_defense_module(provider, cfg)
    r_30 = next(r for r in div_res.readings if r.indicator_id == "M4.30")
    cs_div60 = next(c for c in r_30.extra["curve_summaries"] if c["key"] == "realized_div_60d")
    assert cs_div60["raw_value"] == pytest.approx(0.0, abs=1e-4)

    # 6. Translation & catalog template hygiene
    assert "rally_long_profit_taking" in OI_RESONANCE_ZH
    cat_zh = render_catalog(cfg, lang="zh")
    cat_en = render_catalog(cfg, lang="en")
    assert "{t_causal}" not in str(cat_zh) and "{t_causal}" not in str(cat_en)


def test_code_review_v3_iteration1_regressions(tmp_path: Path) -> None:
    """Regression suite locking all 8 findings from ECC Code Review Iteration 1."""
    from stock_monitor.catalog import INDICATORS_CATALOG
    from stock_monitor.data.sources.live_breadth_backfill import _parse_qq_kline_payload
    from stock_monitor.data.sources.live_source import LiveMarketSource
    from stock_monitor.domain.indicator_meta import INDICATOR_META_BY_ID
    from stock_monitor.domain.unit_registry import UNIT_REGISTRY
    from stock_monitor.factors.scoring import _vectorized_crowding_score
    from stock_monitor.operators.derivatives import (
        compute_roll_adjusted_futures_close,
        compute_roll_safe_futures_returns,
    )
    from stock_monitor.operators.normalization import score_crowding_regime_0_100

    # 1. [MEDIUM 2] 1:1 parity between INDICATOR_META_BY_ID, INDICATORS_CATALOG, and UNIT_REGISTRY
    assert len(INDICATORS_CATALOG) == 53
    assert set(INDICATOR_META_BY_ID.keys()) == {doc.indicator_id for doc in INDICATORS_CATALOG}
    for doc in INDICATORS_CATALOG:
        meta = INDICATOR_META_BY_ID[doc.indicator_id]
        assert meta.module_id == doc.module_id, doc.indicator_id
        assert meta.category == doc.category, doc.indicator_id
        assert meta.polarity == doc.polarity, doc.indicator_id
        assert meta.unit == doc.unit, doc.indicator_id
        assert doc.unit in UNIT_REGISTRY, f"{doc.indicator_id} unit {doc.unit!r} missing in UNIT_REGISTRY"

    # 2. [MEDIUM 3] Every build_indicator_reading / _make_master_reading call in modules/ passes cfg=
    for p in sorted((REPO_ROOT / "src/stock_monitor/modules").glob("*.py")):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                fn = (
                    node.func.id
                    if isinstance(node.func, ast.Name)
                    else (node.func.attr if isinstance(node.func, ast.Attribute) else "")
                )
                if fn in {"build_indicator_reading", "_make_master_reading"}:
                    kws = {k.arg for k in node.keywords}
                    assert "cfg" in kws, f"{p.name}:{node.lineno} {fn}() missing cfg=cfg"

    # 3. [CRITICAL] get_latest_equity_adj_map returns (trade_date_str, adj_factor) & incremental sync preserves adj_factor!
    store = SQLiteStore(tmp_path / "inc_adj.db")
    store.init_schema()
    store.upsert_market_breadth(
        pd.DataFrame(
            [
                {
                    "trade_date": "2026-12-04",
                    "adv_count": 2600,
                    "dec_count": 2300,
                    "total_count": 5100,
                    "ma20_pct": 52.0,
                    "ma60_pct": 49.0,
                    "ma200_pct": 54.0,
                    "nh60_nl60_pct": 2.1,
                    "nh250_nl250_pct": 1.4,
                    "free_float_turnover_pct": 2.35,
                }
            ]
        )
    )
    store.upsert_equity_bars(
        pd.DataFrame(
            [
                {
                    "symbol": "300308.SZ",
                    "trade_date": "2026-12-03",
                    "open": 480.0,
                    "high": 490.0,
                    "low": 475.0,
                    "close": 488.0,
                    "prev_close": 478.0,
                    "volume": 200000.0,
                    "amount": 9.7e9,
                    "adj_factor": 6.36444,
                    "free_float_mv": 5.4e11,
                    "is_st": 0,
                    "listed_days": 999,
                },
                {
                    "symbol": "300308.SZ",
                    "trade_date": "2026-12-04",
                    "open": 489.0,
                    "high": 498.0,
                    "low": 486.0,
                    "close": 494.81,
                    "prev_close": 488.0,
                    "volume": 210000.0,
                    "amount": 1.02e10,
                    "adj_factor": 6.36444,
                    "free_float_mv": 5.5e11,
                    "is_st": 0,
                    "listed_days": 999,
                },
            ]
        )
    )
    adj_map = store.get_latest_equity_adj_map("2026-12-04")
    assert adj_map["300308.SZ"][0] == "2026-12-04"
    assert adj_map["300308.SZ"][1] == pytest.approx(6.36444, rel=1e-6)

    # Simulate incremental k-line payload from _parse_qq_kline_payload (starts at adj_factor=1.0 on window start)
    inc_kline = _parse_qq_kline_payload(
        {
            "data": {
                "sz300308": {
                    "day": [
                        ["2026-12-04", "489.0", "494.81", "498.0", "486.0", "210000", {}, "0", "1020000.0"],
                        ["2026-12-07", "495.0", "505.00", "508.0", "493.0", "230000", {}, "0", "1150000.0"],
                    ]
                }
            }
        },
        "sz300308",
    )
    src = LiveMarketSource(lookback_bars=60)
    src._fetch_all_a_realtime_snapshot = lambda _cl: pd.DataFrame()  # type: ignore[method-assign]
    src._fetch_qq_kline = lambda _cl, code, fqt="", lmt=10, **_kw: (  # type: ignore[method-assign]
        inc_kline.copy()
        if code == "sz300308"
        else pd.DataFrame(
            {
                "trade_date": ["2026-12-04", "2026-12-07"],
                "open": [4000.0, 4020.0],
                "high": [4030.0, 4050.0],
                "low": [3990.0, 4010.0],
                "close": [4010.0, 4040.0],
                "volume": [1e8, 1.1e8],
                "amount": [1.65e12, 1.72e12],
                "adj_factor": [1.0, 1.0],
                "split_factor": [1.0, 1.0],
            }
        )
    )
    src._fetch_official_valuations = lambda _cl, _dt, lmt=10: {}  # type: ignore[method-assign]
    src._ingest_macro_series = lambda _cl, _st, _dts, lmt=10: None  # type: ignore[method-assign]
    src._ingest_sw_sectors = lambda _cl, _st, _tot, _lm, lmt=10: None  # type: ignore[method-assign]
    src._ingest_all_futures = lambda _cl, _st, lmt=10: None  # type: ignore[method-assign]
    src._ingest_options = lambda _cl, _st, lmt=10: None  # type: ignore[method-assign]
    src._ingest_live_etf_shares = lambda _cl, _st, _dt: None  # type: ignore[method-assign]
    src._ingest_margin_market = lambda _cl, _st, _tot, lmt=10: None  # type: ignore[method-assign]
    src._ingest_equity_margin = lambda _cl, _st, _eqs, lmt=10: None  # type: ignore[method-assign]

    cfg = load_app_config(REPO_ROOT / "config")
    uni = UniverseStore(cfg.assets, store)
    src.sync_all(store, uni.list_assets(), fast_incremental=True)
    eq_after = store.read_equity_bars(["300308.SZ"]).sort_values("trade_date")
    assert float(eq_after.iloc[-1]["adj_factor"]) == pytest.approx(6.36444, rel=1e-5)

    # 4. [HIGH 1] _vectorized_crowding_score matches scalar score_crowding_regime_0_100 1:1
    test_pcts = [5.0, 15.0, 45.0, 78.0, 82.0, 88.0, 95.0]
    for rising in (True, False):
        idx_25 = pd.bdate_range("2026-01-01", periods=25)
        raw_trend = pd.Series(np.linspace(20.0, 30.0 if rising else 15.0, 25), index=idx_25)
        for p_val in test_pcts:
            pct_s = pd.Series([p_val] * 25, index=idx_25)
            vec_val = float(_vectorized_crowding_score(pct_s, raw_trend).iloc[-1])
            sca_val = float(score_crowding_regime_0_100(p_val, trend_up=rising))
            assert vec_val == pytest.approx(sca_val, abs=1e-6), (p_val, rising, vec_val, sca_val)

    # 5. [HIGH 2] Roll-adjusted futures close handles trailing 0.0 & None->str contract transition
    idx_f = pd.to_datetime(["2026-10-01", "2026-10-02", "2026-10-05"])
    fut_edge = pd.DataFrame(
        {
            "front_price": [100.0, 102.0, 0.0],
            "front_dte": [20, 19, 18],
            "front_contract": [None, "IF2610", "IF2610"],
        },
        index=idx_f,
    )
    ret_edge = compute_roll_safe_futures_returns(fut_edge)
    assert ret_edge.iloc[1] == pytest.approx(0.02, rel=1e-6)  # Not zeroed by None -> "IF2610"!
    adj_edge = compute_roll_adjusted_futures_close(fut_edge)
    assert float(adj_edge.iloc[0]) == pytest.approx(100.0, rel=1e-6)
    assert float(adj_edge.iloc[1]) == pytest.approx(102.0, rel=1e-6)
    assert pd.isna(adj_edge.iloc[2]) and float(adj_edge.dropna().iloc[-1]) == pytest.approx(102.0, rel=1e-6)


def test_csi_dividend_yield_no_360_cliff_on_csindex_lag_or_timeout(tmp_path: Path) -> None:
    """Ensure CSI Dividend yield never drops from ~4.26% to 3.60% when H00922 lags T by 1 day or CSIndex times out."""
    from stock_monitor.data.sources.live_source import LiveMarketSource

    cfg = load_app_config(REPO_ROOT / "config")
    store = SQLiteStore(tmp_path / "div_cliff.db")
    store.init_schema()
    uni = UniverseStore(cfg.assets, store)

    # Seed 130 bars of official H00922.CSI & 000922.CSI through 2026-12-07 (div_yield_ttm = 4.2585%, pe_ttm = 9.20)
    dts = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2026-06-08", periods=130)]
    dts[-1] = "2026-12-07"
    store.upsert_market_breadth(
        pd.DataFrame(
            [
                {
                    "trade_date": "2026-12-07",
                    "adv_count": 2600,
                    "dec_count": 2300,
                    "total_count": 5100,
                    "ma20_pct": 52.0,
                    "ma60_pct": 49.0,
                    "ma200_pct": 54.0,
                    "nh60_nl60_pct": 2.1,
                    "nh250_nl250_pct": 1.4,
                    "free_float_turnover_pct": 2.35,
                }
            ]
        )
    )
    store.upsert_index_bars(
        pd.DataFrame(
            [
                {
                    "symbol": sym,
                    "trade_date": dt,
                    "open": 12001.73 if sym == "H00922.CSI" else 5499.92,
                    "high": 12001.73 if sym == "H00922.CSI" else 5499.92,
                    "low": 12001.73 if sym == "H00922.CSI" else 5499.92,
                    "close": 12001.73 if sym == "H00922.CSI" else 5499.92,
                    "amount": 5.58e10,
                    "pe_ttm": 9.20,
                    "div_yield_ttm": 4.258546,
                    "free_float_mv": 5.5e13,
                }
                for sym in ("H00922.CSI", "000922.CSI", "000985.CSI")
                for dt in dts
            ]
        )
    )

    # Simulate incremental sync on 2026-12-08 where CSIndex times out (_fetch_official_valuations -> {})
    # and Tencent sh000922 rose +0.57% from 5499.92 to 5531.30
    src = LiveMarketSource(lookback_bars=130)
    src._fetch_all_a_realtime_snapshot = lambda _cl: pd.DataFrame()  # type: ignore[method-assign]
    src._fetch_qq_kline = lambda _cl, code, fqt="", lmt=10, **_kw: pd.DataFrame(  # type: ignore[method-assign]
        {
            "trade_date": ["2026-12-07", "2026-12-08"],
            "open": [5499.92, 5504.59],
            "high": [5502.89, 5549.85],
            "low": [5416.26, 5502.79],
            "close": [5499.92, 5531.30],
            "volume": [1e8, 1.05e8],
            "amount": [5.58e10, 5.81e10],
            "adj_factor": [1.0, 1.0],
            "split_factor": [1.0, 1.0],
        }
    )
    src._fetch_official_valuations = lambda _cl, _dt, lmt=10: {}  # type: ignore[method-assign]
    src._ingest_macro_series = lambda _cl, _st, _dts, lmt=10: None  # type: ignore[method-assign]
    src._ingest_sw_sectors = lambda _cl, _st, _tot, _lm, lmt=10: None  # type: ignore[method-assign]
    src._ingest_all_futures = lambda _cl, _st, lmt=10: None  # type: ignore[method-assign]
    src._ingest_options = lambda _cl, _st, lmt=10: None  # type: ignore[method-assign]
    src._ingest_live_etf_shares = lambda _cl, _st, _dt: None  # type: ignore[method-assign]
    src._ingest_margin_market = lambda _cl, _st, _tot, lmt=10: None  # type: ignore[method-assign]
    src._ingest_equity_margin = lambda _cl, _st, _eqs, lmt=10: None  # type: ignore[method-assign]

    src.sync_all(store, uni.list_assets(), fast_incremental=True)

    provider = MarketDataProvider(store, uni)
    div_bars = provider.get_asset_bars("000922.CSI", price_mode="adj_bwd")
    expected_2026_12_08_dy = 4.258546 * (5499.92 / 5531.30)  # ~4.23439%
    assert float(div_bars.loc[pd.Timestamp("2026-12-07"), "div_yield_ttm"]) == pytest.approx(4.258546, rel=1e-5)
    assert float(div_bars.loc[pd.Timestamp("2026-12-08"), "div_yield_ttm"]) == pytest.approx(expected_2026_12_08_dy, rel=1e-5)
    assert float(div_bars.loc[pd.Timestamp("2026-12-08"), "pe_ttm"]) == pytest.approx(9.20 * (5531.30 / 5499.92), rel=1e-5)
