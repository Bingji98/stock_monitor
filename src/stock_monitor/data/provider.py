"""Unified MarketDataProvider with automatic BasketSynthesizer and UTC causal alignment."""

from __future__ import annotations

import threading
from typing import Any, Literal, Sequence

import numpy as np
import pandas as pd

from stock_monitor.data.calendar import align_series_causal
from stock_monitor.data.continuity import scale_lagging_valuation_tail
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
        self._lock = threading.RLock()
        self._resolved_sse_ceiling: pd.Timestamp | None = None
        self._cache: dict[tuple[Any, ...], Any] = {}
        self._cached_ver_only: int = -1
        self._cached_state_token: tuple[Any, ...] = ()
        self._sync_version()

    def _current_state_token(self) -> tuple[Any, ...]:
        ver = getattr(self.store, "write_version", 0)
        if ver == self._cached_ver_only and self._cached_state_token:
            return self._cached_state_token
        uni_sig = tuple(
            (a.symbol, a.asset_class, a.members, a.weighting, a.etf_proxy, a.benchmark, a.parent_sector, tuple(sorted(a.sub_bucket_map.items())))
            for a in self.universe.list_assets()
        )
        return (ver, uni_sig)

    def _sync_version(self) -> None:
        with self._lock:
            tok = self._current_state_token()
            if self._cached_state_token != tok:
                self._cache.clear()
                self._resolved_sse_ceiling = None
                self._cached_state_token = tok
                self._cached_ver_only = int(tok[0])

    def clear_cache(self) -> None:
        """Reset request-scoped memoization cache and resolved SSE ceiling."""
        with self._lock:
            self._cache.clear()
            self._resolved_sse_ceiling = None
            self._cached_ver_only = -1
            self._cached_state_token = self._current_state_token()
            self._cached_ver_only = int(self._cached_state_token[0])

    @property
    def effective_as_of_ts(self) -> pd.Timestamp | None:
        """Authoritative SSE session ceiling preventing post-midnight T+1 offshore/FX bars from leaking forward."""
        with self._lock:
            self._sync_version()
            if self.as_of_ts is not None:
                return self.as_of_ts
            if self._resolved_sse_ceiling is None:
                anchor_dt = self.store.get_latest_sse_anchor_date()
                if anchor_dt:
                    self._resolved_sse_ceiling = pd.Timestamp(anchor_dt)
            return self._resolved_sse_ceiling

    def _clip_index(self, df: pd.DataFrame) -> pd.DataFrame:
        ceil_ts = self.effective_as_of_ts
        if ceil_ts is None or df.empty:
            return df
        return df.loc[df.index <= ceil_ts]

    def _clip_col(self, df: pd.DataFrame) -> pd.DataFrame:
        ceil_ts = self.effective_as_of_ts
        if ceil_ts is None or df.empty:
            return df
        return df.loc[df["trade_date"] <= ceil_ts]

    def _get_index_map(self) -> dict[str, pd.DataFrame]:
        self._sync_version()
        key = ("_table_index_bars",)
        if key not in self._cache:
            all_idx = self._clip_col(self.store.read_index_bars())
            self._cache[key] = {} if all_idx.empty else {str(sym): grp.sort_values("trade_date") for sym, grp in all_idx.groupby("symbol", sort=False)}
        return self._cache[key]

    def _collect_universe_equities(self) -> set[str]:
        syms: set[str] = set()
        for sp in self.universe.list_assets():
            if sp.asset_class == AssetClass.EQUITY:
                syms.add(sp.symbol)
            syms.update(sp.members)
            for bm in sp.sub_bucket_map.values():
                syms.update(bm)
        return syms

    @staticmethod
    def _pivot_wide_panel(
        df: pd.DataFrame,
        cols: Sequence[str],
        float_cols: Sequence[str] = (),
    ) -> dict[str, pd.DataFrame]:
        dedup = df.drop_duplicates(subset=["symbol", "trade_date"], keep="last").assign(_p=1.0)
        piv = dedup.pivot(index="trade_date", columns="symbol", values=["_p", *cols]).sort_index()
        fset = set(float_cols)
        out: dict[str, pd.DataFrame] = {"present": piv["_p"].notna()}
        for c in cols:
            out[c] = piv[c].astype(float) if c in fset else piv[c]
        return out

    def _get_equity_panels(self) -> tuple[dict[str, pd.DataFrame], dict[str, pd.DataFrame], set[str]]:
        self._sync_version()
        key = ("_table_equity_panels",)
        if key not in self._cache:
            uni_syms = self._collect_universe_equities()
            eq = self._clip_col(self.store.read_equity_bars(sorted(uni_syms)) if uni_syms else self.store.read_equity_bars())
            if eq.empty:
                self._cache[key] = ({}, {"present": pd.DataFrame()}, uni_syms)
            else:
                by_sym = {str(sym): grp.sort_values("trade_date") for sym, grp in eq.groupby("symbol", sort=False)}
                wide = self._pivot_wide_panel(
                    eq,
                    ("open", "high", "low", "close", "adj_factor", "amount", "free_float_mv"),
                    ("open", "high", "low", "close", "adj_factor"),
                )
                self._cache[key] = (by_sym, wide, uni_syms)
        return self._cache[key]

    def get_sse_dates(self) -> pd.DatetimeIndex:
        with self._lock:
            self._sync_version()
            key = ("sse_dates",)
            if key in self._cache:
                return self._cache[key]
            mb = self.get_broad_internals()
            if not mb.empty:
                res = pd.DatetimeIndex(mb.index)
            else:
                idx_df = self._get_index_map().get("000300.SH", pd.DataFrame())
                res = pd.DatetimeIndex(idx_df["trade_date"]) if not idx_df.empty else pd.DatetimeIndex([])
            self._cache[key] = res
            return res

    def get_asset_bars(self, symbol: str, price_mode: Literal["adj_bwd", "raw"] = "adj_bwd") -> pd.DataFrame:
        """Return daily bar frame indexed by trade_date for any index, ETF, equity, or custom basket."""
        with self._lock:
            self._sync_version()
            cache_key = ("asset_bars", symbol, price_mode)
            if cache_key in self._cache:
                return self._cache[cache_key]
            res = self._compute_asset_bars(symbol, price_mode=price_mode)
            self._cache[cache_key] = res
            return res

    def _compute_asset_bars(self, symbol: str, price_mode: Literal["adj_bwd", "raw"] = "adj_bwd") -> pd.DataFrame:
        spec = self.universe.get_asset(symbol)

        idx_map = self._get_index_map()

        # 1. Check equity_bars first for individual equities (skip ad-hoc SQLite trip if symbol is already a known index/ETF)
        if spec is None or spec.asset_class == AssetClass.EQUITY:
            eq_by_sym, _, uni_syms = self._get_equity_panels()
            if symbol in uni_syms:
                eq = eq_by_sym.get(symbol, pd.DataFrame())
            elif spec is None and symbol in idx_map:
                eq = pd.DataFrame()
            else:
                eq = self._clip_col(self.store.read_equity_bars([symbol]))
            if not eq.empty:
                return self._format_equity_df(eq, price_mode=price_mode)

        # 1b. ETF-backed sector basket without individual equity members (e.g. SECTOR:HK_TECH -> 513180.SH)
        if spec is not None and spec.asset_class == AssetClass.SECTOR_BASKET and not spec.members and spec.etf_proxy:
            etf_df = idx_map.get(spec.etf_proxy, pd.DataFrame())
            if not etf_df.empty:
                return etf_df.set_index("trade_date").sort_index()

        # 2. Check index_bars (benchmarks, ETFs, or official indices; use Total-Return series in adj_bwd mode when available)
        idx_df = idx_map.get(symbol, pd.DataFrame())
        if price_mode == "adj_bwd" and symbol in _TOTAL_RETURN_INDEX_MAP:
            tr_df = idx_map.get(_TOTAL_RETURN_INDEX_MAP[symbol], pd.DataFrame())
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
                            tail_tr = tail_p.copy()
                            tail_tr["symbol"] = _TOTAL_RETURN_INDEX_MAP[symbol]
                            for px_col in ("open", "high", "low", "close"):
                                tail_tr[px_col] = base_tr * (tail_p[px_col] / base_p)
                            if "div_yield_ttm" in tr_indexed.columns and pd.notna(tr_indexed.loc[tr_last, "div_yield_ttm"]):
                                base_dy = float(tr_indexed.loc[tr_last, "div_yield_ttm"])
                                tail_tr["div_yield_ttm"] = base_dy * (base_p / tail_p["close"].replace(0.0, np.nan))
                            if "pe_ttm" in tr_indexed.columns and pd.notna(tr_indexed.loc[tr_last, "pe_ttm"]):
                                base_pe = float(tr_indexed.loc[tr_last, "pe_ttm"])
                                tail_tr["pe_ttm"] = base_pe * (tail_p["close"] / base_p)
                            tr_indexed = pd.concat([tr_indexed, tail_tr]).sort_index()
                    for col in ("amount", "pe_ttm", "div_yield_ttm", "ma20_breadth_pct", "ma60_breadth_pct"):
                        if col in p_indexed.columns and (col not in tr_indexed.columns or tr_indexed[col].isna().all()):
                            tr_indexed[col] = p_indexed[col].reindex(tr_indexed.index)
                    tr_dts = tr_indexed.index.strftime("%Y-%m-%d")
                    for v_col, inv in (("div_yield_ttm", True), ("pe_ttm", False)):
                        if v_col in tr_indexed.columns and tr_indexed[v_col].notna().any() and tr_indexed[v_col].isna().any():
                            p_src = p_indexed[v_col] if (v_col in p_indexed.columns) else None
                            p_src_str = pd.Series(p_src.to_numpy(), index=p_indexed.index.strftime("%Y-%m-%d")) if p_src is not None else None
                            tr_src_str = pd.Series(tr_indexed[v_col].to_numpy(), index=tr_dts)
                            scaled = scale_lagging_valuation_tail(tr_dts, tr_indexed["close"], tr_src_str, p_src_str, inverse_price=inv)
                            if scaled is not None:
                                tr_indexed[v_col] = scaled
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

    def _format_equity_df(self, eq: pd.DataFrame, price_mode: Literal["adj_bwd", "raw"]) -> pd.DataFrame:
        df = eq.set_index("trade_date").sort_index().copy()
        if price_mode == "adj_bwd":
            adj = df["adj_factor"].astype(float)
            for col in ("open", "high", "low", "close", "prev_close"):
                df[col] = df[col].astype(float) * adj
        return df

    def _synthesize_basket(self, spec: AssetSpec, price_mode: Literal["adj_bwd", "raw"] = "adj_bwd") -> pd.DataFrame:
        _, wide, uni_syms = self._get_equity_panels()
        member_set = set(spec.members)
        if not (wide and member_set <= uni_syms):
            eq = self._clip_col(self.store.read_equity_bars(spec.members))
            if eq.empty:
                return pd.DataFrame()
            wide = self._pivot_wide_panel(
                eq,
                ("open", "high", "low", "close", "adj_factor", "amount", "free_float_mv"),
                ("open", "high", "low", "close", "adj_factor"),
            )
        cols = sorted(c for c in member_set if c in wide["present"].columns)
        if not cols:
            return pd.DataFrame()
        row_mask = wide["present"][cols].any(axis=1)
        if not bool(row_mask.any()):
            return pd.DataFrame()
        adj = wide["adj_factor"].loc[row_mask, cols] if price_mode == "adj_bwd" else 1.0
        close_piv = wide["close"].loc[row_mask, cols] * adj
        open_piv = wide["open"].loc[row_mask, cols] * adj
        high_piv = wide["high"].loc[row_mask, cols] * adj
        low_piv = wide["low"].loc[row_mask, cols] * adj
        amt_piv = wide["amount"].loc[row_mask, cols].fillna(0.0)
        mv_piv = wide["free_float_mv"].loc[row_mask, cols].ffill()

        if spec.weighting == "free_float_mv":
            w_raw = mv_piv.shift(1)
        elif spec.weighting == "turnover":
            w_raw = amt_piv.replace(0.0, np.nan).ffill().shift(1)
        else:
            w_raw = pd.DataFrame(1.0, index=close_piv.index, columns=close_piv.columns)

        active_mask = close_piv.notna()
        w_active = w_raw.where(active_mask, 0.0)
        w_sum = w_active.sum(axis=1).replace(0.0, np.nan)
        fallback_eq = active_mask.astype(float).div(active_mask.sum(axis=1).replace(0, 1), axis=0)
        weights = w_active.div(w_sum, axis=0).where(w_sum.notna(), fallback_eq)
        if spec.weighting == "free_float_mv":
            raw_cnt = active_mask.sum(axis=1).to_numpy()
            cap_vec = np.where(raw_cnt >= 6, np.maximum(0.15, 1.25 / np.maximum(raw_cnt, 1)), 1.0)
            w_arr = weights.to_numpy(copy=True)
            act_arr = active_mask.to_numpy()
            for _ in range(5):
                over = w_arr > (cap_vec[:, None] + 1e-9)
                if not over.any():
                    break
                excess = np.where(over, w_arr - cap_vec[:, None], 0.0).sum(axis=1)
                w_arr = np.where(over, cap_vec[:, None], w_arr)
                room_mask = act_arr & (w_arr < (cap_vec[:, None] - 1e-9))
                room_sum = np.where(room_mask, w_arr, 0.0).sum(axis=1)
                can_redist = room_sum > 1e-9
                scale = np.where(can_redist, 1.0 + excess / np.maximum(room_sum, 1e-9), 1.0)
                w_arr = np.where(room_mask & can_redist[:, None], w_arr * scale[:, None], w_arr)
            row_sums = w_arr.sum(axis=1, keepdims=True)
            w_arr = np.where(row_sums > 1e-9, w_arr / np.maximum(row_sums, 1e-9), w_arr)
            weights = pd.DataFrame(w_arr, index=weights.index, columns=weights.columns)

        rets = close_piv.pct_change().where(active_mask, 0.0).fillna(0.0)
        idx_close = 1000.0 * (1.0 + (rets * weights).sum(axis=1)).cumprod()
        safe_close = close_piv.replace(0.0, np.nan)
        rel_open = ((open_piv / safe_close).where(active_mask, 0.0) * weights).sum(axis=1)
        rel_high = ((high_piv / safe_close).where(active_mask, 0.0) * weights).sum(axis=1)
        rel_low = ((low_piv / safe_close).where(active_mask, 0.0) * weights).sum(axis=1)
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
        with self._lock:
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

    def get_broad_tech_benchmarks(self, fallback_specs: Sequence[AssetSpec] = ()) -> dict[str, Any]:
        """Synthesize survivorship-bias-free Official Broad Tech Composite (45% 000993 + 20% 000994 + 20% 399808 + 15% 513180)."""
        with self._lock:
            return self._compute_broad_tech_benchmarks(fallback_specs)

    def _compute_broad_tech_benchmarks(self, fallback_specs: Sequence[AssetSpec] = ()) -> dict[str, Any]:
        broad_weights = (("000993.CSI", 0.45), ("000994.CSI", 0.20), ("399808.SZ", 0.20), ("513180.SH", 0.15))
        ashare_weights = (("000993.CSI", 0.45), ("000994.CSI", 0.20), ("399808.SZ", 0.20))
        idx_map = self._get_index_map()
        sub_frames = [idx_map[s] for s, _ in broad_weights if s in idx_map and not idx_map[s].empty]
        raw_idx = pd.concat(sub_frames, ignore_index=True) if sub_frames else pd.DataFrame()
        has_official = not raw_idx.empty and any(s in set(raw_idx["symbol"].unique()) for s, _ in ashare_weights)
        if has_official:
            c_piv = raw_idx.pivot(index="trade_date", columns="symbol", values="close").sort_index()
            h_piv = raw_idx.pivot(index="trade_date", columns="symbol", values="high").reindex(c_piv.index)
            l_piv = raw_idx.pivot(index="trade_date", columns="symbol", values="low").reindex(c_piv.index)
            a_piv = raw_idx.pivot(index="trade_date", columns="symbol", values="amount").reindex(c_piv.index).fillna(0.0)

            def _weighted_ohlc(pairs: Sequence[tuple[str, float]]) -> tuple[pd.Series, pd.Series, pd.Series]:
                cols = [s for s, _ in pairs if s in c_piv.columns]
                if not cols:
                    empty = pd.Series(dtype=float)
                    return empty, empty, empty
                sub_c = c_piv[cols]
                sub_h = h_piv[cols].fillna(sub_c)
                sub_l = l_piv[cols].fillna(sub_c)
                w_map = {s: w for s, w in pairs if s in cols}
                w_base = pd.DataFrame({s: w_map[s] for s in cols}, index=sub_c.index)
                act = sub_c.notna()
                w_act = w_base.where(act, 0.0)
                w_sum = w_act.sum(axis=1).replace(0.0, np.nan)
                w_norm = w_act.div(w_sum, axis=0).fillna(0.0)
                rets = sub_c.pct_change().where(act, 0.0).fillna(0.0)
                idx_c = 1000.0 * (1.0 + (rets * w_norm).sum(axis=1)).cumprod()
                rel_h = ((sub_h / sub_c.replace(0.0, np.nan)).where(act, 0.0) * w_norm).sum(axis=1)
                rel_l = ((sub_l / sub_c.replace(0.0, np.nan)).where(act, 0.0) * w_norm).sum(axis=1)
                has_any = act.any(axis=1)
                rel_h = rel_h.where(has_any & (rel_h > 0.0), 1.0)
                rel_l = rel_l.where(has_any & (rel_l > 0.0), 1.0)
                return idx_c, idx_c * np.maximum(rel_h, 1.0), idx_c * np.minimum(rel_l, 1.0)

            tech_c, tech_h, tech_l = _weighted_ohlc(broad_weights)
            ashare_c, _, _ = _weighted_ohlc(ashare_weights)
            hk_c = pd.Series(dtype=float)
            if "513180.SH" in c_piv.columns and c_piv["513180.SH"].dropna().size > 0:
                hk_raw = c_piv["513180.SH"].dropna()
                hk_c = 1000.0 * (hk_raw / max(float(hk_raw.iloc[0]), 1e-6))
            ne_amt = a_piv["399808.SZ"] if "399808.SZ" in a_piv.columns else pd.Series(dtype=float)
            hk_amt = a_piv["513180.SH"] if "513180.SH" in a_piv.columns else pd.Series(dtype=float)
            off_amt = a_piv[[s for s, _ in broad_weights if s in a_piv.columns]].sum(axis=1)
            return {
                "tech_close": tech_c,
                "tech_high": tech_h,
                "tech_low": tech_l,
                "ashare_tech_close": ashare_c,
                "hk_tech_close": hk_c,
                "new_energy_amount": ne_amt,
                "hk_tech_amount": hk_amt,
                "official_tech_amount": off_amt,
                "source_mode": "official_broad_index",
            }

        # Fallback for minimal unit-test fixtures without official tech index bars
        c_dict: dict[str, pd.Series] = {}
        h_dict: dict[str, pd.Series] = {}
        l_dict: dict[str, pd.Series] = {}
        a_dict: dict[str, pd.Series] = {}
        for sp in fallback_specs:
            b = self.get_asset_bars(sp.symbol)
            if not b.empty:
                c_dict[sp.symbol] = b["close"]
                h_dict[sp.symbol] = b["high"]
                l_dict[sp.symbol] = b["low"]
                if "amount" in b.columns:
                    a_dict[sp.symbol] = b["amount"]
        if not c_dict:
            e = pd.Series(dtype=float)
            return {
                "tech_close": e, "tech_high": e, "tech_low": e, "ashare_tech_close": e, "hk_tech_close": e,
                "new_energy_amount": e, "hk_tech_amount": e, "official_tech_amount": e, "source_mode": "basket_fallback",
            }
        c_df = pd.DataFrame(c_dict).sort_index()
        tech_ret = c_df.pct_change().mean(axis=1).fillna(0.0)
        tech_c = 1000.0 * (1.0 + tech_ret).cumprod()
        h_ratio = (pd.DataFrame(h_dict).reindex(c_df.index) / c_df).mean(axis=1).fillna(1.0)
        l_ratio = (pd.DataFrame(l_dict).reindex(c_df.index) / c_df).mean(axis=1).fillna(1.0)
        ashare_cols = [k for k in c_df.columns if "HK" not in k]
        ashare_c = (
            1000.0 * (1.0 + c_df[ashare_cols].pct_change().mean(axis=1).fillna(0.0)).cumprod()
            if ashare_cols
            else tech_c
        )
        hk_c = c_df["SECTOR:HK_TECH"] if "SECTOR:HK_TECH" in c_df.columns else pd.Series(dtype=float)
        off_amt = pd.DataFrame(a_dict).reindex(c_df.index).fillna(0.0).sum(axis=1) if a_dict else pd.Series(dtype=float)
        return {
            "tech_close": tech_c,
            "tech_high": tech_c * np.maximum(h_ratio, 1.0),
            "tech_low": tech_c * np.minimum(l_ratio, 1.0),
            "ashare_tech_close": ashare_c,
            "hk_tech_close": hk_c,
            "new_energy_amount": pd.Series(dtype=float),
            "hk_tech_amount": pd.Series(dtype=float),
            "official_tech_amount": off_amt,
            "source_mode": "basket_fallback",
        }

    def get_broad_internals(self) -> pd.DataFrame:
        with self._lock:
            self._sync_version()
            key = ("broad_internals",)
            if key not in self._cache:
                self._cache[key] = self._clip_index(self.store.read_market_breadth())
            return self._cache[key]

    def get_sw_sector_table(self) -> pd.DataFrame:
        with self._lock:
            self._sync_version()
            key = ("sw_sector_table",)
            if key not in self._cache:
                self._cache[key] = self._clip_col(self.store.read_sw_sector_daily())
            return self._cache[key]

    def _get_futures_map(self) -> dict[str, pd.DataFrame]:
        self._sync_version()
        key = ("_table_futures",)
        if key not in self._cache:
            all_fut = self._clip_col(self.store.read_futures_daily())
            self._cache[key] = {} if all_fut.empty else {str(sym): grp.sort_values("trade_date") for sym, grp in all_fut.groupby("symbol", sort=False)}
        return self._cache[key]

    def get_futures(self, symbol: str) -> pd.DataFrame:
        with self._lock:
            self._sync_version()
            key = ("futures", symbol)
            if key not in self._cache:
                df = self._get_futures_map().get(symbol, pd.DataFrame())
                self._cache[key] = df if df.empty else df.set_index("trade_date").sort_index()
            return self._cache[key]

    def get_industrial_backwardation_pct(self) -> pd.Series:
        with self._lock:
            self._sync_version()
            key = ("industrial_backwardation_pct",)
            if key not in self._cache:
                ind_syms = ["CU", "AL", "RB", "HC", "FG", "SA", "MA", "TA", "JM", "SI"]
                f_map = self._get_futures_map()
                parts = [f_map[s] for s in ind_syms if s in f_map and not f_map[s].empty]
                if not parts:
                    self._cache[key] = pd.Series(dtype=float)
                else:
                    df = pd.concat(parts, ignore_index=True)
                    piv = df.pivot(index="trade_date", columns="symbol", values="near_higher_than_far").sort_index()
                    self._cache[key] = 100.0 * piv.mean(axis=1)
            return self._cache[key]

    def _get_options_map(self) -> dict[str, pd.DataFrame]:
        self._sync_version()
        key = ("_table_options",)
        if key not in self._cache:
            all_opt = self._clip_col(self.store.read_options_daily())
            self._cache[key] = {} if all_opt.empty else {str(u): grp.sort_values("trade_date") for u, grp in all_opt.groupby("underlying", sort=False)}
        return self._cache[key]

    def get_options(self, underlying: str) -> pd.DataFrame:
        with self._lock:
            self._sync_version()
            key = ("options", underlying)
            if key not in self._cache:
                df = self._get_options_map().get(underlying, pd.DataFrame())
                self._cache[key] = df if df.empty else df.set_index("trade_date").sort_index()
            return self._cache[key]

    def get_macro_aligned(self, series_id: str, target_dates: pd.DatetimeIndex | None = None) -> pd.DataFrame:
        with self._lock:
            raw_s, cal = self.get_macro_raw(series_id)
            tgt = target_dates if target_dates is not None else self.get_sse_dates()
            if raw_s.empty or len(tgt) == 0:
                return pd.DataFrame({"value": np.nan, "is_stale": True}, index=tgt)
            cache_key = ("macro_aligned", series_id, len(tgt), tgt[-1])
            if cache_key not in self._cache:
                self._cache[cache_key] = align_series_causal(
                    source=raw_s, source_calendar=cal, target_dates=tgt,
                    target_calendar=ExchangeCalendar.SSE, max_staleness_days=self.max_staleness_days,
                )
            return self._cache[cache_key]

    def _get_macro_map(self) -> dict[str, tuple[pd.Series, ExchangeCalendar]]:
        self._sync_version()
        key = ("_table_macro",)
        if key not in self._cache:
            all_mac = self._clip_col(self.store.read_macro_series())
            m_map: dict[str, tuple[pd.Series, ExchangeCalendar]] = {}
            if not all_mac.empty:
                for sid, grp in all_mac.groupby("series_id", sort=False):
                    cal = ExchangeCalendar(str(grp["calendar"].iloc[0]))
                    m_map[str(sid)] = (grp.set_index("trade_date")["value"].sort_index(), cal)
            self._cache[key] = m_map
        return self._cache[key]

    def get_macro_raw(self, series_id: str) -> tuple[pd.Series, ExchangeCalendar]:
        with self._lock:
            self._sync_version()
            key = ("macro_raw", series_id)
            if key not in self._cache:
                self._cache[key] = self._get_macro_map().get(series_id, (pd.Series(dtype=float), ExchangeCalendar.SSE))
            return self._cache[key]

    @staticmethod
    def _align_t1_disclosed(
        raw_df: pd.DataFrame,
        target_dates: pd.DatetimeIndex,
        value_cols: Sequence[str],
    ) -> pd.DataFrame:
        """Align T+1 ~08:45 CST disclosed exchange margin records onto session T (`obs_dt < session_dt`)."""
        if raw_df.empty or len(target_dates) == 0:
            cols = {c: np.nan for c in value_cols}
            cols["obs_date"] = None
            return pd.DataFrame(cols, index=target_dates)
        left = pd.DataFrame({"session_dt": pd.to_datetime(target_dates)}).sort_values("session_dt")
        right = raw_df.copy()
        right["obs_dt"] = pd.to_datetime(right["trade_date"])
        right["obs_date"] = right["obs_dt"].dt.strftime("%Y-%m-%d")
        right = right.sort_values("obs_dt").drop_duplicates("obs_dt", keep="last")
        avail_cols = [c for c in value_cols if c in right.columns]
        merged = pd.merge_asof(
            left,
            right[["obs_dt", "obs_date", *avail_cols]],
            left_on="session_dt",
            right_on="obs_dt",
            direction="backward",
            allow_exact_matches=False,
        )
        merged = merged.drop(columns=["obs_dt"]).set_index("session_dt")
        merged.index.name = "trade_date"
        return merged.reindex(target_dates)

    def get_margin_market_causal(self, target_dates: pd.DatetimeIndex | None = None) -> pd.DataFrame:
        """Return All-A stock margin balance, cap ratio (`RZYEZB`), and 5D net flow aligned strictly `< T`."""
        with self._lock:
            self._sync_version()
            tgt = target_dates if target_dates is not None else self.get_sse_dates()
            raw_key = ("_table_margin_market",)
            if raw_key not in self._cache:
                self._cache[raw_key] = self._clip_col(self.store.read_margin_market())
            raw = self._cache[raw_key]
            cols = ("rzye_yi", "rzyezb_pct", "rzmre_yi", "rzjme_yi", "rzjme_5d_yi", "ltsz_yi")
            if raw.empty or len(tgt) == 0:
                return self._align_t1_disclosed(pd.DataFrame(), tgt, cols)
            cache_key = ("margin_market_causal", len(tgt), tgt[-1])
            if cache_key not in self._cache:
                work = raw.sort_values("trade_date").drop_duplicates("trade_date", keep="last").copy()
                work["rzjme_5d_yi"] = work["rzjme_yi"].rolling(5, min_periods=1).sum()
                self._cache[cache_key] = self._align_t1_disclosed(work, tgt, cols)
            return self._cache[cache_key]

    def _get_margin_equity_panels(self) -> tuple[dict[str, pd.DataFrame], dict[str, pd.DataFrame], set[str]]:
        self._sync_version()
        key = ("_table_margin_equities",)
        if key not in self._cache:
            m_syms = self._collect_universe_equities()
            for sp in self.universe.list_assets():
                if sp.etf_proxy:
                    m_syms.add(sp.etf_proxy)
            raw = self._clip_col(self.store.read_margin_equities(sorted(m_syms)) if m_syms else self.store.read_margin_equities())
            if raw.empty:
                self._cache[key] = ({}, {"present": pd.DataFrame()}, m_syms)
            else:
                by_sym = {str(sym): grp.sort_values("trade_date") for sym, grp in raw.groupby("symbol", sort=False)}
                wide = self._pivot_wide_panel(raw, ("rzye_yi", "rzyezb_pct", "rzmre_yi", "rzjme_yi"))
                self._cache[key] = (by_sym, wide, m_syms)
        return self._cache[key]

    def get_margin_equity_causal(self, symbols: Sequence[str], target_dates: pd.DatetimeIndex | None = None) -> dict[str, pd.DataFrame]:
        """Return per-equity T+1 causally aligned margin frames (`obs_dt < session_dt`)."""
        with self._lock:
            tgt = target_dates if target_dates is not None else self.get_sse_dates()
            cols = ("rzye_yi", "rzyezb_pct", "rzmre_yi", "rzjme_yi", "rzjme_5d_yi")
            if not symbols or len(tgt) == 0:
                return {}
            by_sym, _, m_syms = self._get_margin_equity_panels()
            missing = [s for s in symbols if s not in m_syms]
            extra_raw = self._clip_col(self.store.read_margin_equities(missing)) if missing else pd.DataFrame()
            out: dict[str, pd.DataFrame] = {}
            for sym in symbols:
                base = by_sym.get(sym, pd.DataFrame()) if sym in m_syms else (extra_raw[extra_raw["symbol"] == sym] if not extra_raw.empty else pd.DataFrame())
                sub = base.sort_values("trade_date").drop_duplicates("trade_date", keep="last").copy() if not base.empty else pd.DataFrame()
                if not sub.empty:
                    sub["rzjme_5d_yi"] = sub["rzjme_yi"].rolling(5, min_periods=1).sum()
                out[sym] = self._align_t1_disclosed(sub, tgt, cols)
            return out

    def get_basket_margin_causal(self, members: Sequence[str], target_dates: pd.DatetimeIndex | None = None) -> pd.DataFrame:
        """Aggregate constituent margin balance & exact implied-float-cap ratio (`RZYE / FloatCap`) causally."""
        with self._lock:
            return self._compute_basket_margin_causal(members, target_dates)

    def _compute_basket_margin_causal(self, members: Sequence[str], target_dates: pd.DatetimeIndex | None = None) -> pd.DataFrame:
        tgt = target_dates if target_dates is not None else self.get_sse_dates()
        cols = ("rzye_yi", "rzyezb_pct", "rzmre_yi", "rzjme_yi", "rzjme_5d_yi")
        if not members or len(tgt) == 0:
            return self._align_t1_disclosed(pd.DataFrame(), tgt, cols)
        _, m_wide, m_syms = self._get_margin_equity_panels()
        mem_set = set(members)
        if not (m_wide and mem_set <= m_syms):
            raw = self._clip_col(self.store.read_margin_equities(list(members)))
            if raw.empty:
                return self._align_t1_disclosed(pd.DataFrame(), tgt, cols)
            m_wide = self._pivot_wide_panel(raw, ("rzye_yi", "rzyezb_pct", "rzmre_yi", "rzjme_yi"))
        p_cols = sorted(c for c in mem_set if c in m_wide["present"].columns)
        if not p_cols:
            return self._align_t1_disclosed(pd.DataFrame(), tgt, cols)
        row_mask = m_wide["present"][p_cols].any(axis=1)
        if not bool(row_mask.any()):
            return self._align_t1_disclosed(pd.DataFrame(), tgt, cols)
        rzye_p = m_wide["rzye_yi"].loc[row_mask, p_cols].ffill(limit=3)
        zb_p = m_wide["rzyezb_pct"].loc[row_mask, p_cols].ffill(limit=3)
        mre_p = m_wide["rzmre_yi"].loc[row_mask, p_cols].fillna(0.0)
        jme_p = m_wide["rzjme_yi"].loc[row_mask, p_cols].fillna(0.0)

        valid = rzye_p.notna() & zb_p.notna() & (zb_p > 0.01)
        implied_cap_p = rzye_p.where(valid) / (zb_p.where(valid) / 100.0)
        tot_rzye = rzye_p.where(valid, 0.0).sum(axis=1)
        tot_cap = implied_cap_p.where(valid, 0.0).sum(axis=1).replace(0.0, np.nan)
        agg_zb = 100.0 * tot_rzye / tot_cap
        tot_mre = mre_p.sum(axis=1)
        tot_jme = jme_p.sum(axis=1)

        agg_df = pd.DataFrame(
            {
                "trade_date": rzye_p.index,
                "rzye_yi": tot_rzye.where(tot_cap.notna(), np.nan).to_numpy(),
                "rzyezb_pct": agg_zb.to_numpy(),
                "rzmre_yi": tot_mre.where(tot_cap.notna(), np.nan).to_numpy(),
                "rzjme_yi": tot_jme.where(tot_cap.notna(), np.nan).to_numpy(),
            }
        ).dropna(subset=["rzyezb_pct"])
        if agg_df.empty:
            return self._align_t1_disclosed(pd.DataFrame(), tgt, cols)
        agg_df["rzjme_5d_yi"] = agg_df["rzjme_yi"].rolling(5, min_periods=1).sum()
        return self._align_t1_disclosed(agg_df, tgt, cols)
