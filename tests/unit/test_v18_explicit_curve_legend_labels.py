"""v18 TDD tests: subject-qualified multi-curve legend labels across M3.19 and peer cards."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from stock_monitor.catalog import INDICATORS_BY_ID, build_template_params
from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import SignalState
from stock_monitor.domain.signals import SNAPSHOT_SCHEMA_VERSION, ScoreCard
from stock_monitor.modules.barbell import evaluate_barbell_module
from stock_monitor.modules.broad_market import evaluate_broad_market_module
from stock_monitor.modules.dividend_defense import evaluate_dividend_defense_module
from stock_monitor.modules.tech_offense import evaluate_tech_offense_module

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"


def test_m319_and_peer_curve_legends_explicitly_name_underlying_subject(tmp_path: Path):
    """Every multi-curve legend explicitly names its underlying target (especially M3.19 Broad Tech 20D BIAS)."""
    cfg = load_app_config(CONFIG_DIR)
    store = SQLiteStore(tmp_path / "v18_legends.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)

    dts = pd.bdate_range("2025-01-02", periods=90)
    dt_strs = dts.strftime("%Y-%m-%d")

    # Seed minimal index bars for All-A, CSI300, Dividend, and Tech components
    syms = ("000985.CSI", "000300.SH", "000922.CSI", "000993.CSI", "000994.CSI", "399808.SZ", "513180.SH")
    for idx_i, sym in enumerate(syms):
        t = np.arange(len(dts), dtype=float)
        px = np.linspace(1000.0 + idx_i * 50.0, 1120.0 + idx_i * 50.0, len(dts)) * (1.0 + 0.015 * np.sin(t * 0.4 + idx_i))
        amt = 5e10 * (1.0 + 0.15 * np.cos(t * 0.35 + idx_i))
        df = pd.DataFrame(
            {
                "trade_date": dt_strs,
                "symbol": sym,
                "open": px,
                "high": px * 1.01,
                "low": px * 0.99,
                "close": px,
                "amount": amt,
                "free_float_mv": 1e13,
            }
        )
        store.upsert_index_bars(df)

    mb = pd.DataFrame(
        {
            "trade_date": dt_strs,
            "adv_count": 2500,
            "dec_count": 2400,
            "total_count": 5000,
            "ma20_pct": 50.0,
            "ma60_pct": 50.0,
            "ma200_pct": 50.0,
            "nh60_nl60_pct": 0.0,
            "nh250_nl250_pct": 0.0,
            "trin": 1.0,
            "log_trin": 0.0,
            "trin_ma10": 1.0,
            "free_float_turnover_pct": 1.8,
            "amihud_illiq": 0.10,
            "top5_conc_pct": 32.0,
            "top10_conc_pct": 46.0,
            "mid10_50_conc_pct": 36.0,
            "bottom50_conc_pct": 18.0,
            "pairwise_corr": 0.25,
            "margin_buy_ratio_pct": 8.5,
            "margin_net_buy_yi": 10.0,
            "broad_etf_net_flow_yi": 5.0,
            "broken_limit_rate_pct": 25.0,
            "prev_limit_up_prem_pct": 1.0,
        }
    )
    store.upsert_market_breadth(mb)

    provider = MarketDataProvider(store=store, universe=uni)
    bm_card = evaluate_broad_market_module(provider, cfg)
    tech_card, tech_meta = evaluate_tech_offense_module(provider, cfg)
    div_card, div_meta = evaluate_dividend_defense_module(provider, cfg)
    sc = ScoreCard("x", "X", 50.0, SignalState.NEUTRAL_HOLD, "", ())
    bb_card, _ = evaluate_barbell_module(
        provider,
        cfg,
        broad_card=bm_card,
        smart_card=sc,
        tech_card=tech_card,
        div_card=div_card,
        smart_meta={"is_double_kill": False},
        tech_meta=tech_meta,
        div_meta=div_meta,
    )

    readings = {
        r.indicator_id: r
        for card in (bm_card, tech_card, div_card, bb_card)
        for r in card.readings
    }

    def labels_of(iid: str) -> dict[str, tuple[str, str]]:
        return {c["key"]: (c["label_zh"], c["label_en"]) for c in readings[iid].extra["curve_summaries"]}

    # M3.19: explicitly names Broad Tech on BIAS curve
    m319 = labels_of("M3.19")
    assert m319["bias"] == ("泛科技20日乖离率", "Broad Tech 20D BIAS")

    # M3.20: explicitly names Broad Tech on RSRS and LLT
    m320 = labels_of("M3.20")
    assert m320["rsrs"] == ("泛科技右偏RSRS", "Broad Tech RSRS (z)")
    assert m320["llt_slope"] == ("泛科技LLT 5日斜率", "Broad Tech LLT 5D %")

    # M3.24: explicitly names Broad Tech on VPC
    m324 = labels_of("M3.24")
    assert m324["vpc"] == ("泛科技20日量价相关性", "Broad Tech 20D VPC")

    # M1.06: explicitly names All-A Float Turnover
    m106 = labels_of("M1.06")
    assert m106["turnover"] == ("全A流通换手率", "All-A Float Turnover")

    # M4.26: explicitly names Dividend on 20D Vol & RSI(14)
    m426 = labels_of("M4.26")
    assert m426["rvol"] == ("红利20日波动率", "Div 20D Vol")
    assert m426["rsi"] == ("红利RSI(14)", "Div RSI(14)")

    # M5.35: explicitly names Tech share on Inverse-Vol ratio
    m535 = labels_of("M5.35")
    assert m535["rp_tech"] == ("等波科技占比", "Inv-Vol Tech %")

    # Catalog M3.19 clarifies BIAS is computed on Broad Tech composite index (ZH & EN)
    params = build_template_params(cfg)
    cat_zh = INDICATORS_BY_ID["M3.19"].render(lang="zh", params=params)
    cat_en = INDICATORS_BY_ID["M3.19"].render(lang="en", params=params)
    assert "泛科技20日乖离率" in cat_zh["meaning"]
    assert "Broad Tech 20D BIAS" in cat_en["meaning"]

    # Single-curve warmup fallback & trace labels stay consistent
    from stock_monitor.domain.signal_labels import resolve_signal_label
    from stock_monitor.domain.trace_spec import get_single_curve_labels

    assert get_single_curve_labels("M3.24", "fallback") == ("泛科技20日量价相关性", "Broad Tech 20D VPC")
    assert get_single_curve_labels("M4.31", "fallback") == ("红利250日回撤", "Div 250D Drawdown")
    assert "泛科技20日乖离" in resolve_signal_label("M3.19", "warning", trace_key="bias", lang="zh")[1]
    assert "Broad Tech 20D BIAS" in resolve_signal_label("M3.19", "warning", trace_key="bias", lang="en")[1]
    assert SNAPSHOT_SCHEMA_VERSION >= 22
