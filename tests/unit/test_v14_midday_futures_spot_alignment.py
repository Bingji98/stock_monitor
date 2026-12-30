"""Regression test for midday intraday sync crash: futures_daily.spot_price NOT NULL constraint."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.sources.live_source import LiveMarketSource


def _mk_kline(dates: list[str], base: float) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "trade_date": dates,
            "open": [base] * len(dates),
            "high": [base * 1.01] * len(dates),
            "low": [base * 0.99] * len(dates),
            "close": [base + i for i, _ in enumerate(dates)],
            "volume": [10000.0] * len(dates),
            "oi": [50000.0] * len(dates),
            "amount": [1e9] * len(dates),
        }
    )


def test_v14_midday_futures_sync_handles_intraday_spot_date_shift(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When Tencent spot already includes today's intraday bar while Sina daily futures lags by 1 session,
    incremental sync (`lmt=5`) must fetch a buffered spot window / fallback and NEVER raise NOT NULL IntegrityError.
    """
    store = SQLiteStore(tmp_path / "midday_fut.db")
    store.init_schema()
    src = LiveMarketSource(lookback_bars=60)

    fut_dates = ["2026-12-23", "2026-12-24", "2026-12-25", "2026-12-28", "2026-12-29"]
    spot_dates_full = ["2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25", "2026-12-28", "2026-12-29", "2026-12-30"]
    spot_requested_lmts: list[int] = []

    def _fake_sina(_client, code: str, lmt: int | None = None) -> pd.DataFrame:
        if code in {"IH0", "IF0", "IC0", "IM0"}:
            return _mk_kline(fut_dates, 3900.0)
        return pd.DataFrame()

    def _fake_qq(_client, qq_code: str, lmt: int = 250, **_kwargs) -> pd.DataFrame:
        spot_requested_lmts.append(int(lmt))
        return _mk_kline(spot_dates_full[-int(lmt):], 3905.0)

    monkeypatch.setattr(src, "_fetch_sina_futures", _fake_sina)
    monkeypatch.setattr(src, "_fetch_qq_kline", _fake_qq)
    monkeypatch.setattr(src, "_fetch_cffex_member_net_short", lambda *_a, **_k: None)

    src._ingest_all_futures(None, store, lmt=5)  # type: ignore[arg-type]

    assert all(x >= 10 for x in spot_requested_lmts), f"Expected buffered spot lmt>=10 for lmt=5, got {spot_requested_lmts}"
    out = store.read_futures_daily(["IF"])
    assert len(out) == 5
    assert out["spot_price"].notna().all()


def test_v14_midday_futures_sync_skips_unresolvable_null_spot_without_crashing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Even if upstream spot has no coverage for an early futures date, upsert must drop/warn rather than crash."""
    store = SQLiteStore(tmp_path / "midday_fut_gap.db")
    store.init_schema()
    src = LiveMarketSource(lookback_bars=60)

    fut_dates = ["2026-12-23", "2026-12-24", "2026-12-25", "2026-12-28", "2026-12-29"]
    spot_dates_short = ["2026-12-24", "2026-12-25", "2026-12-28", "2026-12-29", "2026-12-30"]

    monkeypatch.setattr(
        src,
        "_fetch_sina_futures",
        lambda _cl, code, lmt=None: _mk_kline(fut_dates, 3900.0) if code in {"IH0", "IF0", "IC0", "IM0"} else pd.DataFrame(),
    )
    monkeypatch.setattr(src, "_fetch_qq_kline", lambda _cl, _qq, lmt=250, **_k: _mk_kline(spot_dates_short, 3905.0))
    monkeypatch.setattr(src, "_fetch_cffex_member_net_short", lambda *_a, **_k: None)

    src._ingest_all_futures(None, store, lmt=5)  # type: ignore[arg-type]
    out = store.read_futures_daily(["IF"])
    assert len(out) == 4
    assert out["spot_price"].notna().all()
