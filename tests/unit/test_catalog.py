"""Unit tests enforcing single-source-of-truth IndicatorCatalog completeness & config interpolation."""

from __future__ import annotations

import copy
from pathlib import Path
import re

from stock_monitor.catalog import (
    INDICATORS_BY_ID,
    INDICATORS_CATALOG,
    get_indicator_names_zh,
    render_catalog,
)
from stock_monitor.config import load_app_config
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.engine.runner import DashboardEngine


def test_every_engine_indicator_and_checklist_rule_is_documented_in_catalog(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    cfg = load_app_config(root / "config")
    store = SQLiteStore(tmp_path / "cat.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)

    snap = engine.seed_demo_and_compute(scenario="balanced", lookback_days=140).to_dict()

    emitted_indicators: set[str] = set()
    emitted_rules: set[str] = set()
    for mod in snap["modules"].values():
        for r in mod["readings"]:
            emitted_indicators.add(r["indicator_id"])
        for chk in mod["checklist"]:
            emitted_rules.add(chk["rule_id"])

    assert len(emitted_indicators) == 44
    assert len(emitted_rules) == 5
    assert emitted_indicators <= set(INDICATORS_BY_ID.keys())
    assert emitted_rules <= set(INDICATORS_BY_ID.keys())
    assert {"M6.A", "M6.B"} <= set(INDICATORS_BY_ID.keys())
    assert len(INDICATORS_CATALOG) == 51


def test_catalog_bilingual_rendering_interpolates_config_and_attaches_live_readings(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    cfg = load_app_config(root / "config")
    store = SQLiteStore(tmp_path / "cat2.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)
    engine = DashboardEngine(cfg=cfg, store=store, universe=uni)
    snap = engine.seed_demo_and_compute(scenario="tech_boom_crowded", lookback_days=140).to_dict()

    for lang in ("zh", "en"):
        payload = render_catalog(cfg, lang=lang, snapshot_dict=snap)
        assert payload["lang"] == lang
        assert payload["total_items"] == 51
        assert payload["core_indicator_count"] == 44
        assert len(payload["modules"]) == 6
        assert len(payload["methodology"]) == 3
        assert payload["as_of_date"] == snap["as_of_date"]

        for item in payload["indicators"]:
            for field_val in (item["name"], item["tagline"], item["meaning"], item["formula"]):
                leftover = re.findall(r"\{([a-z][a-z0-9_]*)\}", field_val)
                assert [tok for tok in leftover if tok != "t_causal"] == []
            assert item["live"] is not None

    # Verify dynamic YAML threshold interpolation reflects config changes without doc rot
    custom_thresholds = copy.deepcopy(cfg.thresholds)
    custom_thresholds["tech"]["tmt_crowding_red_pct"] = 41.7
    mut_cfg = type(cfg)(
        config_dir=cfg.config_dir,
        storage=cfg.storage,
        ingest=cfg.ingest,
        server=cfg.server,
        benchmarks=cfg.benchmarks,
        assets=cfg.assets,
        windows=cfg.windows,
        thresholds=custom_thresholds,
    )
    zh_mut = render_catalog(mut_cfg, lang="zh")
    m317 = next(x for x in zh_mut["indicators"] if x["indicator_id"] == "M3.17")
    assert "41.7%" in m317["meaning"]

    names_zh = get_indicator_names_zh(cfg)
    assert len(names_zh) == 44
    assert "ERP" in names_zh["M1.01"]
