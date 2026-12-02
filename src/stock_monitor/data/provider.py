"""Unified MarketDataProvider with automatic BasketSynthesizer and UTC causal alignment."""

from __future__ import annotations

from typing import Literal

import numpy as np
import pandas as pd

from stock_monitor.data.calendar import align_series_causal
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import AssetClass, ExchangeCalendar
from stock_monitor.domain.universe import AssetSpec
from stock_monitor.operators.breadth import compute_pct_above_ma


_TOTAL_RETURN_INDEX_MAP: dict[str, str] = {
    "000922.CSI": "H00922.CSI",
}


class MarketDataProvider:
    """Provides clean canonical panels to indicator modules without exposing upstream scrapers."""

    def __init__(
        self,
        store: SQLiteStore,
        universe: UniverseStore,
        max_staleness_days: int = 7,
        as_of_date: str | None = None,
    ) -> None:
        self.store = store
        self.universe = universe
        self.max_staleness_days = max_staleness_days
        self.as_of_ts: pd.Timestamp | None = pd.Timestamp(as_of_date) if as_of_date else None

    def _clip_index(self, df: pd.DataFrame) -> pd.DataFrame:
        if self.as_of_ts is None or df.empty:
            return df
        return df.loc[df.index <= self.as_of_ts]

    def _clip_col(self, df: pd.DataFrame) -> pd.DataFrame:
        if self.as_of_ts is None or df.empty:
            return df
        return df.loc[df["trade_date"] <= self.as_of_ts]

    def get_sse_dates(self) -> pd.DatetimeIndex:
        mb = self._clip_index(self.store.read_market_breadth())
        if not mb.empty:
            return pd.DatetimeIndex(mb.index)
        idx_df = self._clip_col(self.store.read_index_bars(["000300.SH"]))
        if not idx_df.empty:
            return pd.DatetimeIndex(idx_df["trade_date"])
        return pd.DatetimeIndex([])

    def get_asset_bars(
        self,
        symbol: str,
        price_mode: Literal["adj_bwd", "raw"] = "adj_bwd",
    ) -> pd.DataFrame:
        """Return daily bar frame indexed by trade_date for any index, ETF, equity, or custom basket."""
        spec = self.universe.get_asset(symbol)

        # 1. Check equity_bars first for individual equities
        if spec is None or spec.asset_class == AssetClass.EQUITY:
            eq = self._clip_col(self.store.read_equity_bars([symbol]))
            if not eq.empty:
                return self._format_equity_df(eq, price_mode=price_mode)

        # 2. Check index_bars (benchmarks, ETFs, or official indices; use Total-Return series in adj_bwd mode when available)
        idx_df = self._clip_col(self.store.read_index_bars([symbol]))
        if price_mode == "adj_bwd" and symbol in _TOTAL_RETURN_INDEX_MAP:
            tr_df = self._clip_col(self.store.read_index_bars([_TOTAL_RETURN_INDEX_MAP[symbol]]))
            if not tr_df.empty:
                tr_indexed = tr_df.set_index("trade_date").sort_index()
                if not idx_df.empty:
                    p_indexed = idx_df.set_index("trade_date").sort_index()
                    tr_last = tr_indexed.index[-1]
                    if p_indexed.index[-1] > tr_last and tr_last in p_indexed.index:
                        base_p = float(p_indexed.loc[tr_last, "close"])
                        base_tr = float(tr_indexed.loc[tr_last, "close"])
                        if base_p > 0 and base_tr > 0:
                            tail_p = p_indexed.loc[p_indexed.index > tr_last].copy()
                            scale = tail_p["close"] / base_p
                            tail_tr = tail_p.copy()
                            tail_tr["symbol"] = _TOTAL_RETURN_INDEX_MAP[symbol]
                            for px_col in ("open", "high", "low", "close"):
                                tail_tr[px_col] = base_tr * (tail_p[px_col] / base_p)
                            tr_indexed = pd.concat([tr_indexed, tail_tr]).sort_index()
                    for col in ("amount", "pe_ttm", "div_yield_ttm", "ma20_breadth_pct", "ma60_breadth_pct"):
                        if col in p_indexed.columns and (col not in tr_indexed.columns or tr_indexed[col].isna().all()):
                            tr_indexed[col] = p_indexed[col].reindex(tr_indexed.index)
                return tr_indexed

        if not idx_df.empty and (spec is None or spec.asset_class != AssetClass.SECTOR_BASKET or not spec.members):
            return idx_df.set_index("trade_date").sort_index()

        # 3. Synthesize sector_basket from constituent members (or merge index valuation fields if present)
        if spec is not None and spec.members:
            synth = self._synthesize_basket(spec, price_mode=price_mode)
            if not idx_df.empty and not synth.empty:
                idx_indexed = idx_df.set_index("trade_date").sort_index()
                for col in ("amount", "pe_ttm", "div_yield_ttm"):
                    if col in idx_indexed.columns and idx_indexed[col].notna().any():
                        synth[col] = idx_indexed[col].reindex(synth.index)
            return synth

        if not idx_df.empty:
            return idx_df.set_index("trade_date").sort_index()
        return pd.DataFrame()

    def _format_equity_df(
        self,
        eq: pd.DataFrame,
        price_mode: Literal["adj_bwd", "raw"],
    ) -> pd.DataFrame:
        df = eq.set_index("trade_date").sort_index().copy()
        if price_mode == "adj_bwd":
            adj = df["adj_factor"].astype(float)
            for col in ("open", "high", "low", "close", "prev_close"):
                df[col] = df[col].astype(float) * adj
        return df

    def _synthesize_basket(
        self,
        spec: AssetSpec,
        price_mode: Literal["adj_bwd", "raw"] = "adj_bwd",
    ) -> pd.DataFrame:
        eq = self._clip_col(self.store.read_equity_bars(spec.members))
        if eq.empty:
            return pd.DataFrame()

        adj_factor = eq["adj_factor"].astype(float) if price_mode == "adj_bwd" else 1.0
        eq = eq.assign(
            adj_open=eq["open"].astype(float) * adj_factor,
            adj_high=eq["high"].astype(float) * adj_factor,
            adj_low=eq["low"].astype(float) * adj_factor,
            adj_close=eq["close"].astype(float) * adj_factor,
        )

        close_piv = eq.pivot(index="trade_date", columns="symbol", values="adj_close").sort_index()
        open_piv = eq.pivot(index="trade_date", columns="symbol", values="adj_open").reindex(close_piv.index)
        high_piv = eq.pivot(index="trade_date", columns="symbol", values="adj_high").reindex(close_piv.index)
        low_piv = eq.pivot(index="trade_date", columns="symbol", values="adj_low").reindex(close_piv.index)
        amt_piv = eq.pivot(index="trade_date", columns="symbol", values="amount").reindex(close_piv.index).fillna(0.0)
        mv_piv = eq.pivot(index="trade_date", columns="symbol", values="free_float_mv").reindex(close_piv.index).fillna(1.0)

        if spec.weighting == "free_float_mv":
            w_raw = mv_piv.shift(1).bfill()
        elif spec.weighting == "turnover":
            w_raw = amt_piv.shift(1).bfill().replace(0.0, 1.0)
        else:
            w_raw = pd.DataFrame(1.0, index=close_piv.index, columns=close_piv.columns)

        # Mask weights strictly by active trading constituents each day so unlisted/halted NaNs never shrink row sum < 1
        active_mask = close_piv.notna()
        w_active = w_raw.where(active_mask, 0.0)
        w_sum = w_active.sum(axis=1).replace(0.0, np.nan)
        active_cnt = active_mask.sum(axis=1).replace(0, 1)
        fallback_eq = active_mask.astype(float).div(active_cnt, axis=0)
        weights = w_active.div(w_sum, axis=0).where(w_sum.notna(), fallback_eq)

        rets = close_piv.pct_change().where(active_mask, 0.0).fillna(0.0)
        port_ret = (rets * weights).sum(axis=1)
        idx_close = 1000.0 * (1.0 + port_ret).cumprod()

        # Approximate intraday envelope proportionally around active constituent weighted ratios
        rel_open = ((open_piv / close_piv.replace(0.0, np.nan)).where(active_mask, 0.0) * weights).sum(axis=1)
        rel_high = ((high_piv / close_piv.replace(0.0, np.nan)).where(active_mask, 0.0) * weights).sum(axis=1)
        rel_low = ((low_piv / close_piv.replace(0.0, np.nan)).where(active_mask, 0.0) * weights).sum(axis=1)
        has_active = active_mask.any(axis=1)
        rel_open = rel_open.where(has_active & (rel_open > 0.0), 1.0)
        rel_high = rel_high.where(has_active & (rel_high > 0.0), 1.0)
        rel_low = rel_low.where(has_active & (rel_low > 0.0), 1.0)

        ma20_b = compute_pct_above_ma(close_piv, window=20)
        ma60_b = compute_pct_above_ma(close_piv, window=60)

        return pd.DataFrame(
            {
                "open": idx_close * rel_open,
                "high": idx_close * np.maximum(rel_high, np.maximum(rel_open, 1.0)),
                "low": idx_close * np.minimum(rel_low, np.minimum(rel_open, 1.0)),
                "close": idx_close,
                "amount": amt_piv.sum(axis=1),
                "free_float_mv": mv_piv.sum(axis=1),
                "ma20_breadth_pct": ma20_b,
                "ma60_breadth_pct": ma60_b,
            },
            index=close_piv.index,
        )

    def get_sub_bucket_closes(self, basket_symbol: str) -> pd.DataFrame:
        """Synthesize equal/MV weighted sub-bucket index series (e.g. stable vs cyclical dividend)."""
        spec = self.universe.get_asset(basket_symbol)
        if spec is None or not spec.sub_bucket_map:
            return pd.DataFrame()
        out: dict[str, pd.Series] = {}
        for bucket_name, members in spec.sub_bucket_map.items():
            sub_spec = AssetSpec(
                symbol=f"{basket_symbol}:{bucket_name}",
                name=bucket_name,
                asset_class=AssetClass.SECTOR_BASKET,
                members=members,
                weighting=spec.weighting,
            )
            bars = self._synthesize_basket(sub_spec, price_mode="adj_bwd")
            if not bars.empty:
                out[bucket_name] = bars["close"]
        return pd.DataFrame(out)

    def get_broad_internals(self) -> pd.DataFrame:
        return self._clip_index(self.store.read_market_breadth())

    def get_sw_sector_table(self) -> pd.DataFrame:
        return self._clip_col(self.store.read_sw_sector_daily())

    def get_futures(self, symbol: str) -> pd.DataFrame:
        df = self._clip_col(self.store.read_futures_daily([symbol]))
        if df.empty:
            return df
        return df.set_index("trade_date").sort_index()

    def get_industrial_backwardation_pct(self) -> pd.Series:
        ind_syms = ["CU", "AL", "RB", "HC", "FG", "SA", "MA", "TA", "JM", "SI"]
        df = self._clip_col(self.store.read_futures_daily(ind_syms))
        if df.empty:
            return pd.Series(dtype=float)
        piv = df.pivot(index="trade_date", columns="symbol", values="near_higher_than_far").sort_index()
        return 100.0 * piv.mean(axis=1)

    def get_options(self, underlying: str) -> pd.DataFrame:
        df = self._clip_col(self.store.read_options_daily([underlying]))
        if df.empty:
            return df
        return df.set_index("trade_date").sort_index()

    def get_macro_aligned(
        self,
        series_id: str,
        target_dates: pd.DatetimeIndex | None = None,
    ) -> pd.DataFrame:
        raw = self._clip_col(self.store.read_macro_series([series_id]))
        tgt = target_dates if target_dates is not None else self.get_sse_dates()
        if raw.empty or len(tgt) == 0:
            return pd.DataFrame({"value": np.nan, "is_stale": True}, index=tgt)
        cal = ExchangeCalendar(str(raw["calendar"].iloc[0]))
        src = raw.set_index("trade_date")["value"].sort_index()
        return align_series_causal(
            source=src,
            source_calendar=cal,
            target_dates=tgt,
            target_calendar=ExchangeCalendar.SSE,
            max_staleness_days=self.max_staleness_days,
        )

    def get_macro_raw(self, series_id: str) -> tuple[pd.Series, ExchangeCalendar]:
        raw = self._clip_col(self.store.read_macro_series([series_id]))
        if raw.empty:
            return pd.Series(dtype=float), ExchangeCalendar.SSE
        cal = ExchangeCalendar(str(raw["calendar"].iloc[0]))
        return raw.set_index("trade_date")["value"].sort_index(), cal
