"""TDD tests for v11: bj920xxx prefix fix & exact historical/live limit-up/broken-limit-rate parity."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stock_monitor.data.sources.live_source import LiveMarketSource
from stock_monitor.data.sqlite_store import SQLiteStore

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_v11_resolve_all_a_qq_prefix_maps_920_to_bj() -> None:
    """920xxx BSE tickers MUST map to 'bj' (never 'sh'), matching market_data.py and live_calendar_policy.py."""
    from stock_monitor.data.continuity import resolve_all_a_qq_prefix

    assert resolve_all_a_qq_prefix("920001") == "bj"
    assert resolve_all_a_qq_prefix("920999") == "bj"
    assert resolve_all_a_qq_prefix("430047") == "bj"
    assert resolve_all_a_qq_prefix("830799") == "bj"
    assert resolve_all_a_qq_prefix("600519") == "sh"
    assert resolve_all_a_qq_prefix("688981") == "sh"
    assert resolve_all_a_qq_prefix("000001") == "sz"
    assert resolve_all_a_qq_prefix("300308") == "sz"


def test_v11_exact_limit_masks_round_half_up_st_row0_and_ipo_5d() -> None:
    """Vectorized limit masks must match real-time ROUND_HALF_UP + eps=0.004, excluding ST, row 0, and IPO first 5 days."""
    from stock_monitor.data.continuity import compute_exact_limit_masks

    # 8 trading days x 5 stocks:
    #   col 0: Main board ¥10.00 -> touches ¥10.97 (+9.7%, NOT limit-up) on day 1; hits ¥11.00 -> closes ¥10.80 (broken!) on day 2
    #   col 1: Main board ¥1.04 -> exact ROUND_HALF_UP limit-up is ¥1.14 (1.04*1.10=1.144 -> 1.14) on day 1; ¥1.05 -> 1.155 -> 1.16 on day 2
    #   col 2: ST stock jumping +5.0% every day (MUST be excluded)
    #   col 3: Main board with +12% intraday jump on row 0 (MUST be excluded — no prior close)
    #   col 4: New IPO starting at row 1 (after all_dates[0]), jumping +50% on days 1..5 (exempt!), normal +10% hit on day 6
    n_t, n_s = 8, 5
    raw_close = np.full((n_t, n_s), 10.0, dtype=np.float64)
    raw_high = np.full((n_t, n_s), 10.0, dtype=np.float64)
    ref_price = np.full((n_t, n_s), np.nan, dtype=np.float64)
    active = np.ones((n_t, n_s), dtype=bool)
    lim_pct = np.array([0.10, 0.10, 0.05, 0.10, 0.10], dtype=np.float64)
    is_st = np.array([False, False, True, False, False], dtype=bool)
    first_valid = np.array([0, 0, 0, 0, 1], dtype=np.int64)

    # Stock 0
    ref_price[1:, 0] = 10.0
    raw_high[1, 0], raw_close[1, 0] = 10.97, 10.97  # +9.7% -> NOT limit-up, NOT touch
    raw_high[2, 0], raw_close[2, 0] = 11.00, 10.80  # exact touch & broken!

    # Stock 1 (ROUND_HALF_UP check)
    raw_close[0, 1] = 1.04
    ref_price[1, 1], raw_high[1, 1], raw_close[1, 1] = 1.04, 1.14, 1.14  # exact zt=1.14 -> ZT!
    ref_price[2, 1], raw_high[2, 1], raw_close[2, 1] = 1.05, 1.15, 1.15  # exact zt=1.16 (1.155 half-up) -> NOT touch!
    ref_price[3, 1], raw_high[3, 1], raw_close[3, 1] = 1.05, 1.16, 1.16  # exact zt=1.16 -> ZT!

    # Stock 2 (ST)
    ref_price[1:, 2] = 10.0
    raw_high[1:, 2], raw_close[1:, 2] = 10.50, 10.50

    # Stock 3 (row 0 huge move, row 1.. flat)
    ref_price[0, 3] = 10.0
    raw_high[0, 3], raw_close[0, 3] = 11.50, 11.50
    ref_price[1:, 3] = 11.50

    # Stock 4 (IPO listing at row 1 -> days 1..5 exempt, day 6 active)
    active[0, 4] = False
    raw_close[0, 4] = np.nan
    raw_high[0, 4] = np.nan
    ref_price[2:, 4] = 10.0
    raw_high[1:6, 4], raw_close[1:6, 4] = 15.0, 12.0  # exempt 5 days (indices 1,2,3,4,5)
    raw_high[6, 4], raw_close[6, 4] = 11.00, 11.00  # index 6 (6th trading day) -> ZT!

    zt, dt, touch = compute_exact_limit_masks(
        raw_close=raw_close,
        raw_high=raw_high,
        ref_price=ref_price,
        active=active,
        limit_pct_vec=lim_pct,
        is_st_vec=is_st,
        first_valid_rows=first_valid,
    )
    # Row 0: nothing counted
    assert not zt[0].any() and not touch[0].any()
    # Day 1: col 0 (+9.7%) NOT touched; col 1 (1.04->1.14) ZT; col 2 ST excluded; col 4 IPO exempt
    assert not touch[1, 0] and not zt[1, 0]
    assert zt[1, 1] and touch[1, 1]
    assert not zt[1, 2] and not touch[1, 2]
    assert not touch[1, 4]
    # Day 2: col 0 exact touch & broken; col 1 (1.05->1.15 vs exact 1.16) NOT touched
    assert touch[2, 0] and not zt[2, 0]
    assert not touch[2, 1]
    # Day 3: col 1 (1.05->1.16) ZT
    assert zt[3, 1]
    # Days 1..5: col 4 IPO exempt; Day 6: col 4 ZT!
    assert not touch[1:6, 4].any()
    assert zt[6, 4] and touch[6, 4]


def test_v11_backfill_routes_920_to_bj_and_uses_ex_div_p_ref_for_limits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """End-to-end backfill test: 920xxx requests use 'bj920xxx', ex-div days compute exact p_ref, and touch==0 -> NaN."""
    store = SQLiteStore(tmp_path / "bf_v11.db")
    store.init_schema()
    dates = pd.bdate_range("2026-09-01", periods=10).strftime("%Y-%m-%d").tolist()
    store.upsert_market_breadth(
        pd.DataFrame(
            [
                {
                    "trade_date": dt,
                    "adv_count": 1,
                    "dec_count": 1,
                    "total_count": 3,
                    "ma20_pct": 50.0,
                    "ma60_pct": 50.0,
                    "ma200_pct": 50.0,
                    "nh60_nl60_pct": 0.0,
                    "nh250_nl250_pct": 0.0,
                    "trin": 1.0,
                    "log_trin": 0.0,
                    "trin_ma10": 1.0,
                    "free_float_turnover_pct": 1.5,
                    "amihud_illiq": 0.04,
                    "breadth_source": "stratified_120",
                }
                for dt in dates
            ]
        )
    )
    snap_df = pd.DataFrame(
        [
            {"code": "920001", "name": "BseDemo", "close": 10.0, "prev_close": 10.0, "high": 10.0, "low": 10.0, "amount": 5e7, "free_float_mv": 1e9},
            {"code": "600001", "name": "MainExDiv", "close": 10.0, "prev_close": 10.0, "high": 10.0, "low": 10.0, "amount": 1e8, "free_float_mv": 5e9},
            {"code": "600002", "name": "*ST Risk", "close": 10.0, "prev_close": 10.0, "high": 10.0, "low": 10.0, "amount": 2e7, "free_float_mv": 1e9},
        ]
    )
    seen_qq: list[str] = []

    def _fake_fetch(qq: str) -> tuple[str, pd.DataFrame]:
        seen_qq.append(qq)
        rows = []
        for i, dt in enumerate(dates):
            if qq == "bj920001":
                px = 10.0
                hi = 10.0
                div_ps = 0.0
                split_step = 1.0
            elif qq == "sh600001":
                # 10-for-10 split on day 5: prev raw=20.0, split=2.0 -> p_ref=10.0!
                # On day 5, stock trades at 10.97 (+9.7% vs p_ref=10.0) -> NOT limit-up, NOT touch!
                if i < 5:
                    px, hi, div_ps, split_step = 20.0, 20.0, 0.0, 1.0
                elif i == 5:
                    px, hi, div_ps, split_step = 10.97, 10.97, 0.0, 2.0
                elif i == 6:
                    # Exact hit 12.07 (10.97*1.10=12.067 -> 12.07), closes 11.80 -> broken limit-up (100% broken rate!)
                    px, hi, div_ps, split_step = 11.80, 12.07, 0.0, 1.0
                else:
                    px, hi, div_ps, split_step = 11.80, 11.80, 0.0, 1.0
            else:
                # ST stock hits +5% on day 4 -> MUST be excluded so day 4 touch_cnt == 0 -> broken_limit_rate_pct is NaN!
                px = 10.0 * (1.05 ** max(0, i - 3))
                hi = px
                div_ps, split_step = 0.0, 1.0
            rows.append(
                {
                    "trade_date": dt,
                    "open": px,
                    "close": px,
                    "high": hi,
                    "low": px * 0.99,
                    "volume": 1e6,
                    "amount": 5e7,
                    "adj_factor": 2.0 if (qq == "sh600001" and i >= 5) else 1.0,
                    "p_ref": (10.0 if (qq == "sh600001" and i == 5) else (rows[-1]["close"] if i > 0 else np.nan)),
                }
            )
        return qq, pd.DataFrame(rows)

    src = LiveMarketSource(lookback_bars=80)
    monkeypatch.setattr(src, "_fetch_all_a_realtime_snapshot", lambda _c: snap_df)
    tel = src.backfill_full_market_breadth(store, max_workers=2, _fetch_fn=_fake_fetch)

    assert "bj920001" in seen_qq and "sh920001" not in seen_qq
    assert tel["active_stocks_scanned"] == 3
    mb = store.read_market_breadth()
    assert (mb["total_count"] == 3).all()
    # Day 4 (only ST jumped +5%): touch_cnt == 0 -> NaN!
    assert pd.isna(mb.loc[dates[4], "broken_limit_rate_pct"])
    assert int(mb.loc[dates[4], "limit_up_count"]) == 0
    # Day 5 (split day +9.7% vs p_ref=10.0): NOT limit-up, NOT broken
    assert int(mb.loc[dates[5], "limit_up_count"]) == 0
    assert pd.isna(mb.loc[dates[5], "broken_limit_rate_pct"])
    # Day 6 (exact +10% touch & broken on MainExDiv): 0 ZT / 1 touch -> 100.0% broken!
    assert int(mb.loc[dates[6], "limit_up_count"]) == 0
    assert float(mb.loc[dates[6], "broken_limit_rate_pct"]) == pytest.approx(100.0)


def test_v11_recompute_corporate_factors_p_ref_and_zero_price_guard() -> None:
    """Direct test for _recompute_corporate_factors p_ref (ex-div/split, anomalous div, empty df) and raw_close>0 guard."""
    from stock_monitor.data.continuity import compute_exact_limit_masks
    from stock_monitor.data.sources.live_breadth_backfill import _recompute_corporate_factors

    empty = _recompute_corporate_factors(pd.DataFrame({"close": [], "_div_ps": [], "_split_step": []}))
    assert "p_ref" in empty.columns and empty.empty

    df = pd.DataFrame(
        {
            "close": [20.0, 10.0, 1.0, 0.8],
            "_div_ps": [0.0, 0.0, 0.0, 1.2],
            "_split_step": [1.0, 2.0, 1.0, 2.0],
        }
    )
    out = _recompute_corporate_factors(df)
    assert pd.isna(out["p_ref"].iloc[0])
    assert float(out["p_ref"].iloc[1]) == pytest.approx(10.0)
    assert float(out["p_ref"].iloc[2]) == pytest.approx(10.0)
    assert pd.isna(out["p_ref"].iloc[3])

    # Defensive public-helper guard: raw_close == 0.0 must never trigger limit-down
    zt, dt, touch = compute_exact_limit_masks(
        raw_close=np.array([[10.0], [0.0]]),
        raw_high=np.array([[10.0], [0.0]]),
        ref_price=np.array([[np.nan], [10.0]]),
        active=np.array([[True], [True]]),
        limit_pct_vec=np.array([0.10]),
        is_st_vec=np.array([False]),
        first_valid_rows=np.array([0]),
    )
    assert not zt.any() and not dt.any() and not touch.any()

