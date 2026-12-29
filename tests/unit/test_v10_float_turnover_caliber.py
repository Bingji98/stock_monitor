"""TDD contract tests for v10 Plan A: Float Turnover caliber naming & documentation alignment."""

from __future__ import annotations

from pathlib import Path

from stock_monitor.catalog import INDICATORS_BY_ID, build_template_params
from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.modules.broad_market import evaluate_broad_market_module

REPO_ROOT = Path(__file__).resolve().parents[2]


def _get_item(lang: str, indicator_id: str) -> dict:
    cfg = load_app_config(REPO_ROOT / "config")
    spec = INDICATORS_BY_ID[indicator_id]
    return spec.render(lang=lang, params=build_template_params(cfg))


def test_v10_thresholds_and_api_field_remain_unchanged(tmp_path: Path) -> None:
    """Plan A must NOT alter turnover_ice/turnover_overheat thresholds or the free_float_turnover_pct field name."""
    cfg = load_app_config(REPO_ROOT / "config")
    assert float(cfg.thresholds["broad"]["turnover_ice"]) == 1.6
    assert float(cfg.thresholds["broad"]["turnover_overheat"]) == 4.8

    schema_src = (REPO_ROOT / "src/stock_monitor/data/sqlite_store.py").read_text(encoding="utf-8")
    assert "free_float_turnover_pct" in schema_src


def test_v10_catalog_m106_m109_m112_aligned_to_float_turnover() -> None:
    """M1.06, M1.09, and M1.12 catalog copy (ZH & EN) must accurately describe float turnover (LTSZ / p[44])."""
    m06_zh = _get_item("zh", "M1.06")
    m06_en = _get_item("en", "M1.06")
    assert m06_zh["name"] == "全A流通市值换手率 & Amihud非流动性冲击"
    assert m06_en["name"] == "All-A Float Turnover Rate & Amihud Illiquidity"
    assert "LTSZ" in m06_zh["data_source"] and "p[44]" in m06_zh["data_source"]
    assert "LTSZ" in m06_en["data_source"] and "p[44]" in m06_en["data_source"]
    assert "Float_Turnover_t (%) = 100 × Total_Amount_t / Total_Float_MV_t" in m06_zh["formula"]
    assert "Float_Turnover_t (%) = 100 × Total_Amount_t / Total_Float_MV_t" in m06_en["formula"]
    assert "不受大股东长期沉淀股稀释" not in m06_zh["meaning"]
    assert "大股东长期锁仓" in m06_zh["meaning"] and "0.5" in m06_zh["meaning"]
    assert "0.5" in m06_en["meaning"] and ">5%" in m06_en["meaning"]
    assert "1.4%~2.3%" in m06_zh["signals"]["bullish"] and "2.2%~3.8%" not in m06_zh["signals"]["bullish"]
    assert "1.4%–2.3%" in m06_en["signals"]["bullish"] and "2.2%–3.8%" not in m06_en["signals"]["bullish"]

    for iid in ("M1.06", "M1.09", "M1.12"):
        zh_item = _get_item("zh", iid)
        en_item = _get_item("en", iid)
        zh_blob = str(zh_item).replace("券商狭义自由流通换手率", "")
        en_blob = str(en_item).lower().replace("broker narrow free-float turnover", "")
        assert "自由流通换手" not in zh_blob, f"{iid} ZH still contains 自由流通换手"
        assert "自由流通市值换手" not in zh_blob, f"{iid} ZH still contains 自由流通市值换手"
        assert "free-float turnover" not in en_blob, f"{iid} EN still contains free-float turnover"
        assert "FreeFloat_Turnover" not in str(en_item), f"{iid} EN still contains FreeFloat_Turnover"


def test_v10_broad_market_m106_name_and_interpretations_use_float_turnover(tmp_path: Path) -> None:
    """evaluate_broad_market must label M1.06 and its interpretations as Float turnover."""
    cfg = load_app_config(REPO_ROOT / "config")
    store = SQLiteStore(tmp_path / "m106_caliber.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    from stock_monitor.data.sources.demo_source import DemoScenarioSource

    DemoScenarioSource(scenario="balanced", lookback_days=260).ingest_all(store, uni.list_assets())
    provider = MarketDataProvider(store=store, universe=uni)
    card = evaluate_broad_market_module(provider, cfg)
    r_liq = next(r for r in card.readings if r.indicator_id == "M1.06")
    assert r_liq.name == "All-A Float Turnover & Amihud Illiquidity"
    assert "free-float" not in r_liq.interpretation.lower()

    bm_src = (REPO_ROOT / "src/stock_monitor/modules/broad_market.py").read_text(encoding="utf-8")
    assert "Free-float turnover" not in bm_src
    assert "Free-Float Turnover" not in bm_src


def test_v10_docs_aligned_to_float_turnover() -> None:
    """README.md, README.en.md, and docs/architecture.md must reflect float turnover wording."""
    zh_readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    en_readme = (REPO_ROOT / "README.en.md").read_text(encoding="utf-8")
    arch_doc = (REPO_ROOT / "docs/architecture.md").read_text(encoding="utf-8")
    assert "自由流通换手" not in zh_readme and "流通市值换手" in zh_readme
    assert "free-float turnover" not in en_readme.lower() and "float turnover" in en_readme.lower()
    assert "free-float turnover" not in arch_doc.lower() and "float turnover" in arch_doc.lower()
