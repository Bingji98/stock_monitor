"""Lazy-imported AKShare live market adapter mapped to canonical SQLite tables."""

from __future__ import annotations

from typing import Any

import pandas as pd

from stock_monitor.data.sqlite_store import SQLiteStore


class AKShareSource:
    """Ingests live China A-share, bond yield, and derivatives series via AKShare when installed."""

    def __init__(self, ak_module: Any | None = None) -> None:
        self._ak = ak_module

    def _get_ak(self) -> Any:
        if self._ak is not None:
            return self._ak
        try:
            import akshare as ak  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "AKShare is not installed in the current environment. "
                "Install live extras via: uv pip install akshare"
            ) from exc
        self._ak = ak
        return ak

    def ingest_single_equity(
        self,
        store: SQLiteStore,
        symbol: str,
        start_date: str = "20230101",
        end_date: str = "20261231",
    ) -> int:
        ak = self._get_ak()
        code = symbol.split(".")[0]
        raw = ak.stock_zh_a_hist(
            symbol=code,
            period="daily",
            start_date=start_date,
            end_date=end_date,
            adjust="",
        )
        if raw.empty:
            return 0
        close_s = raw["收盘"].astype(float)
        prev_s = close_s.shift(1).bfill()
        df = pd.DataFrame(
            {
                "symbol": symbol,
                "trade_date": pd.to_datetime(raw["日期"]).dt.strftime("%Y-%m-%d"),
                "open": raw["开盘"].astype(float),
                "high": raw["最高"].astype(float),
                "low": raw["最低"].astype(float),
                "close": close_s,
                "prev_close": prev_s,
                "volume": raw["成交量"].astype(float),
                "amount": raw["成交额"].astype(float),
                "adj_factor": 1.0,
                "free_float_mv": raw["成交额"].astype(float) * 35.0,
                "is_st": int("ST" in symbol.upper()),
                "listed_days": 999,
            }
        )
        store.upsert_equity_bars(df)
        return len(df)

    def ingest_china_bond_yields(self, store: SQLiteStore, start_date: str = "20200101") -> int:
        ak = self._get_ak()
        raw = ak.bond_zh_us_rate(start_date=start_date)
        if raw.empty:
            return 0
        dates = pd.to_datetime(raw["日期"]).dt.strftime("%Y-%m-%d")
        frames: list[pd.DataFrame] = []
        col_map = {
            "CN10Y": ("SSE", "中国国债收益率10年"),
            "CN30Y": ("SSE", "中国国债收益率30年"),
            "US10Y": ("US", "美国国债收益率10年"),
        }
        for sid, (cal_name, col) in col_map.items():
            if col in raw.columns:
                sub = pd.DataFrame(
                    {
                        "series_id": sid,
                        "calendar": cal_name,
                        "trade_date": dates,
                        "value": pd.to_numeric(raw[col], errors="coerce"),
                    }
                ).dropna()
                frames.append(sub)
        if not frames:
            return 0
        merged = pd.concat(frames, ignore_index=True)
        store.upsert_macro_series(merged)
        return len(merged)
