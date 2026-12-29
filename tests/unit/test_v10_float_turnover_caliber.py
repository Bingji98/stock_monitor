"""TDD contract tests for v12: Total Float Turnover naming & LTSZ-calibrated thresholds (1.0 / 2.8)."""

from __future__ import annotations

import re
from pathlib import Path

from stock_monitor.catalog import INDICATORS_BY_ID, build_template_params
from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.chart_spec import get_indicator_axis_spec
from stock_monitor.modules.broad_market import evaluate_broad_market_module

REPO_ROOT = Path(__file__).resolve().parents[2]


def _get_item(lang: str, indicator_id: str) -> dict:
    cfg = load_app_config(REPO_ROOT / "config")
    spec = INDICATORS_BY_ID[indicator_id]
    return spec.render(lang=lang, params=build_template_params(cfg))


def test_v12_thresholds_calibrated_to_ltsz_and_api_field_preserved() -> None:
    """v12 calibrates turnover_ice=1.0 / turnover_overheat=2.8 to LTSZ 3Y/5Y distribution while preserving free_float_turnover_pct."""
    cfg = load_app_config(REPO_ROOT / "config")
    assert float(cfg.thresholds["broad"]["turnover_ice"]) == 1.0
    assert float(cfg.thresholds["broad"]["turnover_overheat"]) == 2.8

    # Dynamic chart_spec reference lines MUST follow config/indicators.yaml single source of truth
    ax_default = get_indicator_axis_spec("M1.06", cfg)
    assert [(r.value, r.label_zh, r.label_en) for r in ax_default.ref_lines] == [
        (1.0, "1%地量", "1% Dry"),
        (2.8, "2.8%高换手", "2.8% Hot"),
    ]

    class _CustomCfg:
        thresholds = {"broad": {"turnover_ice": 1.15, "turnover_overheat": 2.65}}

    ax_custom = get_indicator_axis_spec("M1.06", _CustomCfg())
    assert [(r.value, r.label_zh, r.label_en) for r in ax_custom.ref_lines] == [
        (1.15, "1.15%地量", "1.15% Dry"),
        (2.65, "2.65%高换手", "2.65% Hot"),
    ]

    class _BadBroadCfg:
        thresholds = {"broad": None}

    assert [r.value for r in get_indicator_axis_spec("M1.06", _BadBroadCfg()).ref_lines] == [1.0, 2.8]
    assert [r.value for r in get_indicator_axis_spec("M1.06").ref_lines] == [1.0, 2.8]

    schema_src = (REPO_ROOT / "src/stock_monitor/data/sqlite_store.py").read_text(encoding="utf-8")
    assert "free_float_turnover_pct" in schema_src


def test_v12_catalog_m106_m109_m112_use_total_float_turnover_without_overlap() -> None:
    """M1.06, M1.09, and M1.12 copy uses 总流通市值换手率 / Total Float Turnover with disjoint 1.0% / 1.4%-2.3% / 2.8% bands."""
    m06_zh = _get_item("zh", "M1.06")
    m06_en = _get_item("en", "M1.06")
    assert m06_zh["name"] == "全A总流通市值换手率 & Amihud非流动性冲击"
    assert m06_en["name"] == "All-A Total Float Turnover Rate & Amihud Illiquidity"
    assert "LTSZ" in m06_zh["data_source"] and "p[44]" in m06_zh["data_source"]
    assert "LTSZ" in m06_en["data_source"] and "p[44]" in m06_en["data_source"]
    assert "券商狭义自由流通换手率" in m06_zh["meaning"] and "大股东长期锁仓" in m06_zh["meaning"] and "0.5" in m06_zh["meaning"]
    assert "broker narrow free-float turnover" in m06_en["meaning"].lower() and ">5%" in m06_en["meaning"] and "0.5" in m06_en["meaning"]
    assert "≤ 1.0%" in m06_zh["signals"]["bullish"] and "1.4%~2.3%" in m06_zh["signals"]["bullish"]
    assert "≥ 2.8%" in m06_zh["signals"]["bearish"]
    assert "≤ 1.0%" in m06_en["signals"]["bullish"] and "1.4%–2.3%" in m06_en["signals"]["bullish"]
    assert "≥ 2.8%" in m06_en["signals"]["bearish"]

    for iid in ("M1.06", "M1.09", "M1.12"):
        zh_item = _get_item("zh", iid)
        en_item = _get_item("en", iid)
        zh_blob = str(zh_item).replace("券商狭义自由流通换手率", "")
        en_blob = str(en_item).lower().replace("broker narrow free-float turnover", "")
        assert "自由流通换手" not in zh_blob, f"{iid} ZH still contains 自由流通换手"
        assert "自由流通市值换手" not in zh_blob, f"{iid} ZH still contains 自由流通市值换手"
        assert "free-float turnover" not in en_blob, f"{iid} EN still contains free-float turnover"
        assert "FreeFloat_Turnover" not in str(en_item)
        assert re.search(r"(?<!总)流通市值换手", zh_blob) is None, f"{iid} ZH has unprefixed 流通市值换手"
        assert re.search(r"(?<!total )float turnover", en_blob) is None, f"{iid} EN has unprefixed float turnover"
        assert "总流通市值换手率" in zh_blob
        assert "total float turnover" in en_blob


def test_v12_broad_market_m106_name_and_interpretations_use_total_float_turnover(tmp_path: Path) -> None:
    """evaluate_broad_market_module labels M1.06 as Total Float Turnover and classifies 0.95/1.36/2.85 correctly."""
    cfg = load_app_config(REPO_ROOT / "config")
    store = SQLiteStore(tmp_path / "m106_v12.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    from stock_monitor.data.sources.demo_source import DemoScenarioSource
    from stock_monitor.domain.enums import SignalState

    DemoScenarioSource(scenario="balanced", lookback_days=260).ingest_all(store, uni.list_assets())

    def _eval_at_turnover(val: float):
        mb = store.read_market_breadth()
        last_dt = mb.index[-1].strftime("%Y-%m-%d")
        med_illiq = float(mb["amihud_illiq"].dropna().median())
        with store._connect() as conn:
            conn.execute(
                "UPDATE market_breadth_daily SET free_float_turnover_pct = ?, amihud_illiq = ? WHERE trade_date = ?",
                (val, med_illiq, last_dt),
            )
        card = evaluate_broad_market_module(MarketDataProvider(store=store, universe=uni), cfg)
        return next(r for r in card.readings if r.indicator_id == "M1.06")

    r_ice = _eval_at_turnover(1.0)
    assert r_ice.signal == SignalState.BULLISH_ENTRY
    assert "total float turnover" in r_ice.interpretation.lower()

    r_mid = _eval_at_turnover(1.36)
    assert r_mid.name == "All-A Total Float Turnover & Amihud Illiquidity"
    assert r_mid.signal == SignalState.NEUTRAL_HOLD
    assert "total float turnover" in r_mid.interpretation.lower()

    r_hot = _eval_at_turnover(2.8)
    assert r_hot.signal == SignalState.WARNING
    assert "total float turnover" in r_hot.interpretation.lower()

    bm_src = (REPO_ROOT / "src/stock_monitor/modules/broad_market.py").read_text(encoding="utf-8")
    assert "Free-float turnover" not in bm_src
    assert "Free-Float Turnover" not in bm_src


def test_v12_docs_aligned_to_total_float_turnover() -> None:
    """README.md, README.en.md, and docs/architecture.md reflect 总流通市值换手 / total float turnover."""
    zh_readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    en_readme = (REPO_ROOT / "README.en.md").read_text(encoding="utf-8")
    arch_doc = (REPO_ROOT / "docs/architecture.md").read_text(encoding="utf-8")
    assert "自由流通换手" not in zh_readme and "总流通市值换手" in zh_readme
    assert "free-float turnover" not in en_readme.lower() and "total float turnover" in en_readme.lower()
    assert "free-float turnover" not in arch_doc.lower() and "total float turnover" in arch_doc.lower()
