"""TDD tests for Full-Market All-A Historical Breadth & Top-5% Turnover Concentration Backfill."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest
from click.testing import CliRunner

from stock_monitor.cli import cli
from stock_monitor.config import load_app_config
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sources.live_source import LiveMarketSource
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.modules.broad_market import evaluate_broad_market_module


def test_backfill_full_market_breadth_computes_exact_top5_and_preserves_across_syncs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify 20-stock universe -> Top 5% (= top 1 stock) exact turnover share, conservation, and sync preservation."""
    cfg = load_app_config(Path("config"))
    store = SQLiteStore(tmp_path / "bf.db")
    store.init_schema()
    uni = UniverseStore(cfg, store)

    dates = pd.bdate_range("2026-06-01", periods=80).strftime("%Y-%m-%d").tolist()
    # Seed baseline market_breadth_daily with single-point live top5_conc_pct and existing margin/turnover
    store.upsert_market_breadth(
        pd.DataFrame(
            [
                {
                    "trade_date": dt,
                    "adv_count": 10,
                    "dec_count": 10,
                    "total_count": 20,
                    "ma20_pct": 50.0,
                    "ma60_pct": 50.0,
                    "ma200_pct": 50.0,
                    "nh60_nl60_pct": 0.0,
                    "nh250_nl250_pct": 0.0,
                    "trin": 1.0,
                    "log_trin": 0.0,
                    "trin_ma10": 1.0,
                    "free_float_turnover_pct": 2.35,
                    "amihud_illiq": 0.04,
                    "top5_conc_pct": 47.5 if dt == dates[-1] else np.nan,
                    "pairwise_corr": 0.31,
                    "margin_buy_ratio_pct": 9.8,
                    "margin_net_buy_yi": 25.0,
                    "broad_etf_net_flow_yi": 6.5,
                    "breadth_source": "live_all_a" if dt == dates[-1] else "stratified_120",
                }
                for dt in dates
            ]
        )
    )
    store.upsert_index_bars(
        pd.DataFrame(
            [
                {"symbol": "000985.CSI", "trade_date": dt, "open": 5000.0, "high": 5020.0, "low": 4980.0, "close": 5000.0, "amount": 1.0e12, "pe_ttm": 17.5}
                for dt in dates
            ]
        )
    )

    # Create 20 active stocks: stock #0 has amount = 380M, stocks #1..#19 each have amount = 32.631579M (sum of 19 = 620M)
    # Total turnover = 1000M, Top 5% of 20 stocks = ceil(1.0) = 1 stock -> exact top5_conc_pct = 38.0% (+ slight ramp to 44%!)
    codes = [f"{600000 + k:06d}" for k in range(20)]
    snap_df = pd.DataFrame(
        [{"code": c, "name": f"Stk{c}", "close": 20.0, "prev_close": 19.8, "high": 20.2, "low": 19.7, "amount": 5e7, "float_mv": 2e9, "pe": 18.0} for c in codes]
    )

    src = LiveMarketSource(lookback_bars=80)
    monkeypatch.setattr(src, "_fetch_all_a_realtime_snapshot", lambda _c: snap_df)

    def _fake_backfill_fetch(qq: str) -> tuple[str, pd.DataFrame]:
        idx_num = int(qq[-2:])
        rows = []
        for t_i, dt in enumerate(dates):
            px = 20.0 * (1.0 + (0.004 if idx_num < 12 else -0.003) * t_i)
            if idx_num == 0:
                amt = (380.0 + 0.1 * t_i) * 1e6
            else:
                amt = ((620.0 - 0.1 * t_i) / 19.0) * 1e6
            rows.append({"trade_date": dt, "open": px * 0.998, "close": px, "high": px * 1.01, "low": px * 0.99, "volume": amt / px, "amount": amt})
        return qq, pd.DataFrame(rows)

    telemetry = src.backfill_full_market_breadth(store, max_workers=4, _fetch_fn=_fake_backfill_fetch)
    assert telemetry["backfilled_days"] == 80
    assert telemetry["active_stocks_scanned"] == 20

    mb = store.read_market_breadth()
    assert len(mb) == 80
    assert mb["top5_conc_pct"].isna().sum() == 0
    # First day: 380 / 1000 = 38.0%, last day: (380 + 7.9) / 1000 = 38.79%
    assert float(mb["top5_conc_pct"].iloc[0]) == pytest.approx(38.0, abs=0.05)
    assert float(mb["top5_conc_pct"].iloc[-1]) == pytest.approx(38.79, abs=0.05)
    assert (mb["adv_count"] + mb["dec_count"] <= mb["total_count"]).all()
    assert (mb["breadth_source"] == "full_all_a").all()
    # Preserved existing margin & ETF flow columns!
    assert float(mb["margin_buy_ratio_pct"].iloc[10]) == pytest.approx(9.8)
    assert float(mb["broad_etf_net_flow_yi"].iloc[10]) == pytest.approx(6.5)

    # Evaluate M1.07: now has full 80-point curve & non-null 3Y percentile!
    card = evaluate_broad_market_module(MarketDataProvider(store, uni), cfg)
    r_m07 = next(r for r in card.readings if r.indicator_id == "M1.07")
    assert r_m07.percentile_3y is not None and r_m07.percentile_3y > 90.0
    assert len(r_m07.extra["history_values"]) == 80

    # Verify subsequent incremental breadth sync does NOT overwrite full_all_a historical ma20_pct or top5_conc_pct!
    store.upsert_equity_bars(
        pd.DataFrame(
            [
                {
                    "symbol": "600519.SH",
                    "trade_date": dt,
                    "open": 1500.0,
                    "high": 1510.0,
                    "low": 1490.0,
                    "close": 1500.0,
                    "prev_close": 1500.0,
                    "volume": 1e6,
                    "amount": 1.5e9,
                    "adj_factor": 1.0,
                    "free_float_mv": 1.8e12,
                    "is_st": 0,
                    "listed_days": 999,
                }
                for dt in dates
            ]
        )
    )
    saved_ma20_mid = float(mb["ma20_pct"].iloc[40])
    saved_top5_mid = float(mb["top5_conc_pct"].iloc[40])
    fake_resp = MagicMock()
    fake_resp.json.return_value = {"result": {"data": []}}
    src._get_with_retry = MagicMock(return_value=fake_resp)  # type: ignore[method-assign]
    src._ingest_breadth_and_margin(MagicMock(), store, pd.Series([1e12] * 3, index=dates[-3:]), {}, dates[-1], lmt=3)

    mb_after = store.read_market_breadth()
    assert float(mb_after["ma20_pct"].iloc[40]) == pytest.approx(saved_ma20_mid)
    assert float(mb_after["top5_conc_pct"].iloc[40]) == pytest.approx(saved_top5_mid)


def test_cli_backfill_breadth_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify `stock-monitor backfill-breadth` CLI subcommand invokes DashboardEngine cleanly."""
    from stock_monitor.engine.runner import DashboardEngine

    db_file = tmp_path / "cli_bf.db"
    runner = CliRunner()
    runner.invoke(cli, ["--db-path", str(db_file), "demo-init", "--days", "100"])

    called: list[int] = []

    def _fake_bf(self: DashboardEngine, *, max_workers: int = 24):
        called.append(max_workers)
        snap = self.compute_snapshot(scenario="live")
        return snap, {"backfilled_days": 100, "active_stocks_scanned": 5200}

    monkeypatch.setattr(DashboardEngine, "backfill_full_breadth_and_compute", _fake_bf)
    res = runner.invoke(cli, ["--db-path", str(db_file), "backfill-breadth", "--workers", "16"])
    assert res.exit_code == 0, res.output
    assert called == [16]
    assert "5200" in res.output
