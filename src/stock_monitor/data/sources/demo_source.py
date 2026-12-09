"""Deterministic multi-regime market generator supporting scenario stress-testing & custom assets."""

from __future__ import annotations

import hashlib
from typing import Sequence

import numpy as np
import pandas as pd

from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.domain.enums import AssetClass, BarbellRole
from stock_monitor.domain.universe import AssetSpec

DEMO_SCENARIOS: dict[str, str] = {
    "balanced": "Balanced Barbell Regime (Normal Structural Rotation)",
    "tech_boom_crowded": "Hard Tech Late-Stage Crowding Mania (TMT Share > 41%, Rotate to Dividend)",
    "tech_ice_bottom": "Broad & Tech Capitulation Bottom (MA20 < 12%, Extreme TRIN, IM Short Covering)",
    "dividend_crowded_trap": "Dividend Huddling Shrinkage & Cyclical Breakdown (Share > 8.5%, Tight Spread, Coal/Oil Drop)",
    "double_kill_crisis": "Stock-Bond Double-Kill Liquidity Shock (Positive Stock-Bond Corr Crash, Move to Cash)",
}


def _symbol_seed(symbol: str) -> int:
    digest = hashlib.sha256(symbol.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "little")


class DemoScenarioSource:
    """Populates canonical SQLite tables with realistic multi-asset A-share & derivatives regimes."""

    def __init__(self, scenario: str = "balanced", lookback_days: int = 320) -> None:
        if scenario not in DEMO_SCENARIOS:
            raise ValueError(f"Unknown scenario '{scenario}'. Choose from {list(DEMO_SCENARIOS)}")
        self.scenario = scenario
        self.lookback_days = max(120, int(lookback_days))

    def ingest_all(self, store: SQLiteStore, assets: Sequence[AssetSpec]) -> str:
        dates = pd.bdate_range(end="2026-11-30", periods=self.lookback_days)
        d_str = dates.strftime("%Y-%m-%d")
        n = len(dates)
        rng = np.random.default_rng(20261130 + _symbol_seed(self.scenario) % 997)

        # Tail window (last 30 trading days) drives distinct regime characteristics
        tail = np.zeros(n)
        tail[-30:] = np.linspace(0.1, 1.0, 30)

        broad_ret = rng.normal(0.0003, 0.0085, n)
        tech_ret_boost = rng.normal(0.0005, 0.014, n)
        div_ret_boost = rng.normal(0.0003, 0.006, n)
        tl_bond_ret = -0.35 * broad_ret + rng.normal(0.00015, 0.0025, n)

        if self.scenario == "tech_boom_crowded":
            broad_ret[-30:] += 0.004
            tech_ret_boost[-30:] += 0.013
            div_ret_boost[-30:] -= 0.003
        elif self.scenario == "tech_ice_bottom":
            broad_ret[-30:-3] -= 0.009
            broad_ret[-3:] += 0.004
            tech_ret_boost[-30:-3] -= 0.014
            tech_ret_boost[-3:] += 0.008
        elif self.scenario == "dividend_crowded_trap":
            div_ret_boost[-35:-5] += 0.009
            div_ret_boost[-5:] -= 0.008
            tech_ret_boost[-30:] -= 0.002
            tl_bond_ret[-30:] += 0.0012
        elif self.scenario == "double_kill_crisis":
            liq_shock = rng.normal(-0.006, 0.007, 40) - np.linspace(0.001, 0.006, 40)
            broad_ret[-40:] = liq_shock + rng.normal(0.0, 0.002, 40)
            tl_bond_ret[-40:] = 0.45 * liq_shock + rng.normal(-0.0005, 0.0008, 40)
            tech_ret_boost[-40:] = liq_shock * 1.25
            div_ret_boost[-40:] = liq_shock * 0.55

        csi300_close = 3600.0 * np.cumprod(1.0 + broad_ret)
        all_a_close = 4800.0 * np.cumprod(1.0 + broad_ret * 1.08 + rng.normal(0, 0.002, n))
        csi1000_close = 5600.0 * np.cumprod(1.0 + broad_ret * 1.25 + tech_ret_boost * 0.35)
        star50_close = 950.0 * np.cumprod(1.0 + broad_ret * 0.8 + tech_ret_boost * 0.85)
        div_close = 5200.0 * np.cumprod(1.0 + broad_ret * 0.3 + div_ret_boost)
        tl_close = 108.0 * np.cumprod(1.0 + tl_bond_ret)

        total_mkt_amt = 9.5e11 * (1.0 + 0.25 * np.sin(np.linspace(0, 8, n)))
        if self.scenario == "tech_boom_crowded":
            total_mkt_amt[-30:] *= np.linspace(1.1, 1.85, 30)
        elif self.scenario == "tech_ice_bottom":
            total_mkt_amt[-30:] *= np.linspace(0.9, 0.56, 30)

        # 1. Index & Bond ETF bars
        pe_all_a = 16.5 * (all_a_close / all_a_close[0])
        if self.scenario == "tech_ice_bottom":
            pe_all_a[-30:] = np.linspace(14.0, 12.2, 30)

        div_yield = 5.25 + 0.25 * np.sin(np.linspace(0, 6, n))
        if self.scenario == "dividend_crowded_trap":
            div_yield[-30:] = np.linspace(4.4, 3.55, 30)
        elif self.scenario == "tech_boom_crowded":
            div_yield[-30:] = np.linspace(5.3, 5.85, 30)

        index_rows: list[pd.DataFrame] = []
        div_amt_arr = total_mkt_amt * (
            0.045 + (0.045 * tail if self.scenario == "dividend_crowded_trap" else -0.012 * tail if self.scenario == "tech_boom_crowded" else 0.0)
        )
        div_tr_close = div_close * np.cumprod(1.0 + div_yield / 25200.0)
        infotech_close = 6800.0 * np.cumprod(1.0 + broad_ret * 0.92 + tech_ret_boost * 1.05)
        comm_close = 4200.0 * np.cumprod(1.0 + broad_ret * 0.85 + tech_ret_boost * 0.95 + rng.normal(0, 0.0025, n))
        ne_close = 2400.0 * np.cumprod(1.0 + broad_ret * 0.95 + tech_ret_boost * 0.78 + rng.normal(0, 0.003, n))
        hk_etf_close = 0.72 * np.cumprod(1.0 + broad_ret * 0.78 + tech_ret_boost * 0.88 + rng.normal(0, 0.004, n))
        ne_amt_arr = total_mkt_amt * (0.055 * (1.0 + (0.55 * tail if self.scenario == "tech_boom_crowded" else -0.25 * tail if self.scenario == "tech_ice_bottom" else 0.0)))
        hk_amt_arr = total_mkt_amt * (
            0.0042
            * (
                1.0
                + 0.22 * np.sin(np.linspace(0, 6, n))
                + (0.65 * tail if self.scenario == "tech_boom_crowded" else -0.30 * tail if self.scenario == "tech_ice_bottom" else 0.0)
            )
        )
        sse50_close = 2650.0 * np.cumprod(1.0 + broad_ret * 0.88 + div_ret_boost * 0.25)
        csi500_close = 5400.0 * np.cumprod(1.0 + broad_ret * 1.12 + tech_ret_boost * 0.22)
        chinext_close = 2150.0 * np.cumprod(1.0 + broad_ret * 1.15 + tech_ret_boost * 0.65)
        bse50_close = 1050.0 * np.cumprod(1.0 + broad_ret * 1.35 + tech_ret_boost * 0.55)
        csi300_sh = 0.26 + 0.02 * np.sin(np.linspace(0, 5, n)) + (0.04 * tail if self.scenario == "dividend_crowded_trap" else -0.02 * tail if self.scenario == "tech_boom_crowded" else 0.0)
        sse50_sh = csi300_sh * 0.34
        csi500_sh = 0.16 + 0.012 * np.cos(np.linspace(0, 5, n))
        csi1000_sh = 0.21 + 0.018 * np.sin(np.linspace(1, 6, n)) + (0.03 * tail if self.scenario == "tech_boom_crowded" else 0.0)
        chinext_sh = 0.085 + 0.015 * np.sin(np.linspace(0, 6, n)) + (0.035 * tail if self.scenario == "tech_boom_crowded" else -0.02 * tail if self.scenario == "tech_ice_bottom" else 0.0)
        bse50_sh = 0.014 + 0.004 * np.sin(np.linspace(0, 7, n)) + (0.016 * tail if self.scenario == "tech_boom_crowded" else -0.005 * tail if self.scenario == "tech_ice_bottom" else 0.0)
        idx_map = {
            "000985.CSI": (all_a_close, total_mkt_amt, pe_all_a, 2.1),
            "000001.SH": (sse50_close * 1.28, total_mkt_amt * 0.45, pe_all_a * 0.80, 2.8),
            "000016.SH": (sse50_close, total_mkt_amt * sse50_sh, pe_all_a * 0.65, 3.8),
            "000300.SH": (csi300_close, total_mkt_amt * csi300_sh, pe_all_a * 0.78, 3.0),
            "000905.SH": (csi500_close, total_mkt_amt * csi500_sh, pe_all_a * 1.35, 1.8),
            "000852.SH": (csi1000_close, total_mkt_amt * csi1000_sh, pe_all_a * 1.8, 1.2),
            "399006.SZ": (chinext_close, total_mkt_amt * chinext_sh, pe_all_a * 2.1, 1.0),
            "000688.SH": (star50_close, total_mkt_amt * 0.09, pe_all_a * 2.4, 0.8),
            "899050.BJ": (bse50_close, total_mkt_amt * bse50_sh, pe_all_a * 2.6, 0.6),
            "511090.SH": (tl_close, 8.0e9 * np.ones(n), np.nan, 2.3),
            "000922.CSI": (div_close, div_amt_arr, 7.2 * np.ones(n), div_yield),
            "H00922.CSI": (div_tr_close, div_amt_arr, 7.2 * np.ones(n), div_yield),
            "000993.CSI": (infotech_close, total_mkt_amt * 0.17, pe_all_a * 2.3, 0.9),
            "000994.CSI": (comm_close, total_mkt_amt * 0.08, pe_all_a * 2.0, 1.4),
            "399808.SZ": (ne_close, ne_amt_arr, pe_all_a * 1.5, 1.6),
            "513180.SH": (hk_etf_close, hk_amt_arr, np.nan, np.nan),
            "513630.SH": (div_close / 4200.0, hk_amt_arr * 0.65, np.nan, div_yield * 1.15),
        }
        for sym, (cls_arr, amt_arr, pe_arr, dy_arr) in idx_map.items():
            ma20_arr = np.clip(50.0 + 25.0 * np.sin(np.linspace(0, 6, n)), 8.0, 92.0)
            if sym in {"000922.CSI", "H00922.CSI"} and self.scenario == "dividend_crowded_trap":
                ma20_arr[-30:] = np.linspace(45.0, 28.0, 30)
            elif sym == "513180.SH" and self.scenario == "tech_boom_crowded":
                ma20_arr[-30:] = np.linspace(75.0, 88.0, 30)
            elif sym == "513180.SH" and self.scenario == "tech_ice_bottom":
                ma20_arr[-30:] = np.linspace(24.0, 10.0, 30)
            mv_arr = 4.0e10 * (cls_arr / max(float(cls_arr[-1]), 1e-6)) if sym in {"513180.SH", "513630.SH"} else total_mkt_amt * 38.0
            index_rows.append(
                pd.DataFrame(
                    {
                        "symbol": sym,
                        "trade_date": d_str,
                        "open": cls_arr * (1.0 + rng.normal(0, 0.003, n)),
                        "high": cls_arr * (1.0 + np.abs(rng.normal(0.006, 0.004, n))),
                        "low": cls_arr * (1.0 - np.abs(rng.normal(0.006, 0.004, n))),
                        "close": cls_arr,
                        "amount": amt_arr,
                        "pe_ttm": pe_arr,
                        "div_yield_ttm": dy_arr,
                        "free_float_mv": mv_arr,
                        "ma20_breadth_pct": ma20_arr,
                        "ma60_breadth_pct": np.clip(52.0 + 20.0 * np.sin(np.linspace(0, 4, n)), 12.0, 88.0),
                    }
                )
            )
        store.upsert_index_bars(pd.concat(index_rows, ignore_index=True))

        # 2. Equity bars for all declared equity watchlist items and basket members
        eq_symbols: set[str] = set()
        sym_role: dict[str, str] = {}
        for spec in assets:
            if spec.asset_class == AssetClass.EQUITY:
                eq_symbols.add(spec.symbol)
                sym_role[spec.symbol] = spec.parent_sector or "custom"
            for m in spec.members:
                eq_symbols.add(m)
                sym_role[m] = spec.symbol
            for b_name, b_members in spec.sub_bucket_map.items():
                for m in b_members:
                    eq_symbols.add(m)
                    sym_role[m] = f"{spec.symbol}:{b_name}"

        eq_frames: list[pd.DataFrame] = []
        for sym in sorted(eq_symbols):
            s_rng = np.random.default_rng(_symbol_seed(sym))
            role_tag = sym_role.get(sym, "")
            idio = s_rng.normal(0.0002, 0.012, n)
            if any(k in role_tag for k in ("SEMICONDUCTOR", "COMPUTING", "CN_SUB", "AI", "ROBOTICS", "NEW_ENERGY")):
                r = broad_ret * 0.9 + tech_ret_boost * (1.15 if "COMPUTING" in role_tag else 1.0) + idio
                amt_share = 0.008 * (1.0 + (0.9 * tail if self.scenario == "tech_boom_crowded" else 0.0))
            elif "000922.CSI:cyclical" in role_tag:
                cyc_drag = -0.012 * tail if self.scenario == "dividend_crowded_trap" else 0.0
                r = broad_ret * 0.35 + div_ret_boost + cyc_drag + idio * 0.5
                amt_share = 0.011 * (1.0 + (0.95 * tail if self.scenario == "dividend_crowded_trap" else -0.25 * tail if self.scenario == "tech_boom_crowded" else 0.0))
            elif "000922.CSI" in role_tag:
                # In dividend_crowded_trap, make half of stable stocks stagnate slightly to create <40% MA20 shrinkage
                shrink = -0.004 * tail if (self.scenario == "dividend_crowded_trap" and sym.endswith("8.SH")) else 0.005 * tail if self.scenario == "dividend_crowded_trap" else 0.0
                r = broad_ret * 0.25 + div_ret_boost * (1.6 if self.scenario == "dividend_crowded_trap" else 0.8) + shrink + idio * 0.4
                amt_share = 0.012 * (1.0 + (1.1 * tail if self.scenario == "dividend_crowded_trap" else -0.25 * tail if self.scenario == "tech_boom_crowded" else 0.0))
            else:
                r = broad_ret + idio * 0.8
                amt_share = 0.004

            px_base = 20.0 + (_symbol_seed(sym) % 80)
            close_s = px_base * np.cumprod(1.0 + r)
            prev_s = np.roll(close_s, 1)
            prev_s[0] = px_base
            spread = np.abs(s_rng.normal(0.012, 0.006, n))
            high_s = close_s * (1.0 + spread * (1.35 if r[-1] > 0 else 0.9))
            low_s = close_s * (1.0 - spread)
            open_s = (high_s + low_s) * 0.5
            amt_s = total_mkt_amt * amt_share * (1.0 + 0.15 * np.abs(s_rng.normal(0, 1, n)))
            vol_s = amt_s / np.maximum(close_s, 1.0)
            eq_frames.append(
                pd.DataFrame(
                    {
                        "symbol": sym,
                        "trade_date": d_str,
                        "open": open_s,
                        "high": high_s,
                        "low": low_s,
                        "close": close_s,
                        "prev_close": prev_s,
                        "volume": vol_s,
                        "amount": amt_s,
                        "adj_factor": 1.0 + np.linspace(0.0, 0.06, n),
                        "free_float_mv": amt_s * 35.0,
                        "is_st": 0,
                        "listed_days": np.arange(300, 300 + n),
                    }
                )
            )
        store.upsert_equity_bars(pd.concat(eq_frames, ignore_index=True))

        # 2b. Seed Exchange Margin Tables (`margin_market_daily` & `margin_equity_daily`) using isolated RNGs
        m_rng = np.random.default_rng(20261202 + _symbol_seed(self.scenario) % 991)
        m_cap_ratio = 2.22 + 0.18 * np.sin(np.linspace(0, 6, n))
        m_net_flow = m_rng.normal(8.0, 45.0, n)
        if self.scenario == "tech_boom_crowded":
            m_cap_ratio[-30:] = np.linspace(2.38, 2.72, 30)
            m_net_flow[-30:] = np.linspace(45.0, 120.0, 30)
        elif self.scenario == "tech_ice_bottom":
            m_cap_ratio[-30:] = np.linspace(2.05, 1.74, 30)
            m_net_flow[-30:] = np.linspace(-65.0, -12.0, 30)
        elif self.scenario == "double_kill_crisis":
            m_cap_ratio[-30:] = np.linspace(2.58, 2.48, 30)
            m_net_flow[-30:] = np.linspace(-40.0, -180.0, 30)
        mkt_cap_yi = (total_mkt_amt / 1e8) * 38.0
        store.upsert_margin_market(
            pd.DataFrame(
                {
                    "trade_date": d_str,
                    "rzye_yi": mkt_cap_yi * (m_cap_ratio / 100.0),
                    "rzyezb_pct": m_cap_ratio,
                    "rzmre_yi": (total_mkt_amt / 1e8) * 0.088,
                    "rzjme_yi": m_net_flow,
                    "ltsz_yi": mkt_cap_yi,
                }
            )
        )
        m_eq_frames = []
        for eq_df_item in eq_frames:
            sym_i = str(eq_df_item["symbol"].iloc[0])
            eq_m_rng = np.random.default_rng(_symbol_seed(sym_i) + 77)
            r_tag = sym_role.get(sym_i, "watchlist")
            is_tech_eq = any(k in r_tag for k in ("SEMICONDUCTOR", "COMPUTING", "CN_SUB", "AI", "ROBOTICS", "NEW_ENERGY"))
            zb_base = 3.15 if is_tech_eq else 1.05
            zb_arr = zb_base + 0.35 * np.sin(np.linspace(0, 5, n))
            jme_arr = eq_m_rng.normal(0.5 if is_tech_eq else 0.05, 1.8, n)
            if is_tech_eq and self.scenario == "tech_boom_crowded":
                zb_arr[-30:] = np.linspace(3.40, 4.65, 30)
                jme_arr[-30:] = np.linspace(2.5, 8.5, 30)
            elif is_tech_eq and self.scenario == "tech_ice_bottom":
                zb_arr[-30:] = np.linspace(2.60, 1.85, 30)
                jme_arr[-30:] = np.linspace(-4.5, -0.8, 30)
            cap_i_yi = eq_df_item["free_float_mv"].to_numpy() / 1e8
            m_eq_frames.append(
                pd.DataFrame(
                    {
                        "symbol": sym_i,
                        "trade_date": d_str,
                        "rzye_yi": cap_i_yi * (zb_arr / 100.0),
                        "rzyezb_pct": zb_arr,
                        "rzmre_yi": (eq_df_item["amount"].to_numpy() / 1e8) * (0.12 if is_tech_eq else 0.04),
                        "rzjme_yi": jme_arr,
                    }
                )
            )
        hk_etf_zb = 18.5 + 1.2 * np.sin(np.linspace(0, 5, n))
        m_eq_frames.append(
            pd.DataFrame(
                {
                    "symbol": "513180.SH",
                    "trade_date": d_str,
                    "rzye_yi": 400.0 * (hk_etf_zb / 100.0),
                    "rzyezb_pct": hk_etf_zb,
                    "rzmre_yi": 6.5 * np.ones(n),
                    "rzjme_yi": m_rng.normal(0.3, 1.2, n),
                }
            )
        )
        if m_eq_frames:
            store.upsert_margin_equities(pd.concat(m_eq_frames, ignore_index=True))

        # 3. Shenwan TMT 4-sector turnover shares
        tmt_total_share = 0.25 + 0.04 * np.sin(np.linspace(0, 6, n))
        if self.scenario == "tech_boom_crowded":
            tmt_total_share[-30:] = np.linspace(0.31, 0.435, 30)
        elif self.scenario == "tech_ice_bottom":
            tmt_total_share[-30:] = np.linspace(0.21, 0.148, 30)
        elif self.scenario == "dividend_crowded_trap":
            tmt_total_share[-30:] = np.linspace(0.23, 0.185, 30)

        sw_weights = {"Electronics": 0.40, "Communications": 0.22, "Computers": 0.25, "Media": 0.13}
        sw_frames = []
        for sec_name, w in sw_weights.items():
            sec_ma20 = np.clip(52.0 + 25.0 * np.sin(np.linspace(0, 7, n)), 8.0, 92.0)
            if self.scenario == "tech_boom_crowded":
                sec_ma20[-30:] = np.linspace(78.0, 86.0, 30)
            elif self.scenario == "tech_ice_bottom":
                sec_ma20[-30:] = np.linspace(22.0, 9.5, 30)
            sw_frames.append(
                pd.DataFrame(
                    {
                        "sector_name": sec_name,
                        "trade_date": d_str,
                        "amount": total_mkt_amt * tmt_total_share * w,
                        "total_market_amount": total_mkt_amt,
                        "ma20_pct": sec_ma20,
                        "ma60_pct": np.clip(sec_ma20 * 0.92, 10.0, 90.0),
                    }
                )
            )
        store.upsert_sw_sector_daily(pd.concat(sw_frames, ignore_index=True))

        # 4. Broad Market Internals (market_breadth_daily)
        ma20 = np.clip(50.0 + 22.0 * np.sin(np.linspace(0, 7, n)), 8.0, 90.0)
        ma60 = np.clip(50.0 + 18.0 * np.sin(np.linspace(0, 5, n)), 12.0, 86.0)
        ma200 = np.clip(48.0 + 15.0 * np.sin(np.linspace(0, 3, n)), 15.0, 82.0)
        trin = np.clip(0.98 + rng.normal(0, 0.18, n), 0.45, 2.8)
        turnover_pct = np.clip(2.6 + 0.6 * np.sin(np.linspace(0, 8, n)), 1.2, 6.2)
        illiq = 0.045 + 0.008 * np.abs(rng.normal(0, 1, n))
        top5 = 39.0 + 3.5 * np.sin(np.linspace(0, 5, n))
        margin_pct = 8.4 + 0.9 * np.sin(np.linspace(0, 6, n))
        broken_rate = 28.0 + 6.0 * np.abs(rng.normal(0, 1, n))

        if self.scenario == "tech_boom_crowded":
            ma20[-30:] = np.linspace(70.0, 84.5, 30)
            trin[-15:] = np.linspace(0.75, 0.62, 15)
            turnover_pct[-20:] = np.linspace(3.8, 5.35, 20)
            top5[-20:] = np.linspace(44.0, 50.8, 20)
            margin_pct[-20:] = np.linspace(9.8, 11.6, 20)
            broken_rate[-10:] = np.linspace(35.0, 48.5, 10)
        elif self.scenario == "tech_ice_bottom":
            ma20[-25:] = np.linspace(26.0, 11.2, 25)
            ma60[-25:] = np.linspace(30.0, 16.5, 25)
            trin[-15:] = np.linspace(1.35, 1.68, 15)
            turnover_pct[-20:] = np.linspace(2.1, 1.42, 20)
            margin_pct[-20:] = np.linspace(7.4, 6.25, 20)
        elif self.scenario == "double_kill_crisis":
            ma20[-20:] = np.linspace(38.0, 10.5, 20)
            illiq[-15:] = np.linspace(0.06, 0.16, 15)
            trin[-15:] = np.linspace(1.4, 2.1, 15)

        adv_cnt = np.clip((5100 * (0.5 + 18.0 * broad_ret)).astype(int), 300, 4800)
        dec_cnt = 5100 - adv_cnt
        log_trin_arr = np.log(trin)
        top10_demo = np.clip(top5 * 1.44, 48.0, 76.0)
        bot50_demo = np.clip(100.0 - top5 * 1.92, 5.5, 22.0)
        mid10_50_demo = np.clip(100.0 - top10_demo - bot50_demo, 0.0, 100.0)
        mb_df = pd.DataFrame(
            {
                "trade_date": d_str,
                "adv_count": adv_cnt,
                "dec_count": dec_cnt,
                "total_count": 5100,
                "ma20_pct": ma20,
                "ma60_pct": ma60,
                "ma200_pct": ma200,
                "nh60_nl60_pct": (ma20 - 50.0) * 0.45,
                "nh250_nl250_pct": (ma200 - 50.0) * 0.35,
                "trin": trin,
                "log_trin": log_trin_arr,
                "trin_ma10": np.exp(pd.Series(log_trin_arr).rolling(10, min_periods=1).mean().to_numpy()),
                "free_float_turnover_pct": turnover_pct,
                "amihud_illiq": illiq,
                "top1_conc_pct": np.clip(top5 * 0.42, 10.0, 32.0),
                "top5_conc_pct": top5,
                "top10_conc_pct": top10_demo,
                "mid10_50_conc_pct": mid10_50_demo,
                "bottom50_conc_pct": bot50_demo,
                "pairwise_corr": np.clip(0.32 + (0.35 * tail if self.scenario in {"double_kill_crisis", "tech_ice_bottom"} else 0.05 * np.sin(np.arange(n) * 0.1)), 0.08, 0.85),
                "margin_buy_ratio_pct": margin_pct,
                "broad_etf_net_flow_yi": np.where(self.scenario == "tech_ice_bottom", 85.0 * tail + 5.0, rng.normal(2.0, 18.0, n)),
                "limit_up_count": np.clip((65 + 90 * (ma20 - 50) / 40).astype(int), 12, 220),
                "limit_down_count": np.clip((18 - 35 * (ma20 - 50) / 40).astype(int), 2, 180),
                "broken_limit_rate_pct": broken_rate,
                "prev_limit_up_prem_pct": np.where(self.scenario == "tech_boom_crowded", 3.2 - 4.5 * tail, 1.6 + 2.0 * np.sin(np.linspace(0, 6, n))),
            }
        )
        store.upsert_market_breadth(mb_df)

        # 5. Futures: CFFEX Index (IH, IF, IC, IM), Treasury (TL, T, TS), Commodities
        fut_frames: list[pd.DataFrame] = []
        im_disc = -0.006 + 0.002 * np.sin(np.linspace(0, 7, n))
        im_oi = 260000.0 * (1.0 + 0.08 * np.sin(np.linspace(0, 5, n)))
        if self.scenario == "tech_ice_bottom":
            im_disc[-10:-3] = -0.016
            im_disc[-3:] = -0.004
            im_oi[-5:] = np.linspace(295000, 240000, 5)  # Short covering OI drop!
        elif self.scenario == "double_kill_crisis":
            im_disc[-10:] = np.linspace(-0.008, -0.022, 10)
            im_oi[-10:] = np.linspace(260000, 340000, 10)  # Panic short build!
        elif self.scenario == "tech_boom_crowded":
            im_disc[-10:] = 0.003

        idx_fut_specs = {
            "IH": (csi300_close * 0.72, im_disc * 0.25, 130000.0 * np.ones(n)),
            "IF": (csi300_close, im_disc * 0.45, 220000.0 * np.ones(n)),
            "IC": (csi1000_close * 0.95, im_disc * 0.80, 250000.0 * np.ones(n)),
            "IM": (csi1000_close, im_disc, im_oi),
        }
        for f_sym, (sp_arr, disc_arr, oi_arr) in idx_fut_specs.items():
            ns_ratio = 0.11 + (0.05 * tail if self.scenario == "double_kill_crisis" else -0.03 * tail if self.scenario == "tech_ice_bottom" else 0.01 * np.sin(np.arange(n) * 0.08))
            fut_frames.append(
                pd.DataFrame(
                    {
                        "symbol": f_sym,
                        "trade_date": d_str,
                        "spot_price": sp_arr,
                        "front_price": sp_arr * (1.0 + disc_arr),
                        "front_dte": 22,
                        "far_price": sp_arr * (1.0 + disc_arr * 2.4),
                        "far_dte": 112,
                        "expected_div_pts": 0.0,
                        "volume": oi_arr * (1.55 if self.scenario in {"tech_boom_crowded", "double_kill_crisis"} else 0.75),
                        "total_oi": oi_arr,
                        "top20_long": oi_arr * 0.62,
                        "top20_short": oi_arr * (0.62 + ns_ratio),
                        "near_higher_than_far": (disc_arr > 0).astype(int),
                    }
                )
            )

        # Treasury futures: TL (30Y), T (10Y), TS (2Y)
        t10_close = 104.5 * np.cumprod(1.0 + tl_bond_ret * 0.45)
        ts2_close = 101.8 * np.cumprod(1.0 + tl_bond_ret * 0.12)
        for b_sym, b_cls in [("TL", tl_close), ("T", t10_close), ("TS", ts2_close)]:
            fut_frames.append(
                pd.DataFrame(
                    {
                        "symbol": b_sym,
                        "trade_date": d_str,
                        "spot_price": b_cls,
                        "front_price": b_cls * 0.999,
                        "front_dte": 45,
                        "far_price": b_cls * 0.996,
                        "far_dte": 135,
                        "expected_div_pts": 0.0,
                        "volume": 85000.0,
                        "total_oi": 120000.0,
                        "top20_long": 75000.0,
                        "top20_short": 76000.0,
                        "near_higher_than_far": 1,
                    }
                )
            )

        # Commodity futures: Industrial/Gold, HC/RB, Coal/Oil trap guard (JM/J/SC), Silicon (SI), etc.
        au_px = 560.0 * np.cumprod(1.0 + rng.normal(0.0004, 0.005, n))
        ind_trend = broad_ret * 0.5 + rng.normal(0.0002, 0.006, n)
        if self.scenario == "dividend_crowded_trap":
            # Coal & Crude break down sharply while dividend stocks huddle -> triggers value trap guard!
            coal_oil_ret = np.where(np.arange(n) >= n - 30, -0.011, 0.0002) + rng.normal(0, 0.005, n)
        else:
            coal_oil_ret = ind_trend

        comm_map = {
            "CU": 74000.0 * np.cumprod(1.0 + ind_trend),
            "AU": au_px,
            "NHCI": 3900.0 * np.cumprod(1.0 + ind_trend),
            "HC": 3650.0 * np.cumprod(1.0 + ind_trend + 0.0003),
            "RB": 3450.0 * np.cumprod(1.0 + ind_trend),
            "JM": 1550.0 * np.cumprod(1.0 + coal_oil_ret),
            "J": 2150.0 * np.cumprod(1.0 + coal_oil_ret),
            "SC": 560.0 * np.cumprod(1.0 + coal_oil_ret),
            "SI": 11800.0 * np.cumprod(1.0 + ind_trend * 0.8),
            "AL": 19800.0 * np.cumprod(1.0 + ind_trend),
            "FG": 1450.0 * np.cumprod(1.0 + ind_trend),
            "SA": 1620.0 * np.cumprod(1.0 + ind_trend),
            "MA": 2500.0 * np.cumprod(1.0 + ind_trend),
            "TA": 5300.0 * np.cumprod(1.0 + ind_trend),
        }
        back_flag_default = 0 if self.scenario in {"double_kill_crisis", "dividend_crowded_trap"} else 1
        for c_sym, c_px in comm_map.items():
            fut_frames.append(
                pd.DataFrame(
                    {
                        "symbol": c_sym,
                        "trade_date": d_str,
                        "spot_price": c_px * 1.005,
                        "front_price": c_px,
                        "front_dte": 30,
                        "far_price": c_px * (0.985 if back_flag_default else 1.02),
                        "far_dte": 120,
                        "expected_div_pts": 0.0,
                        "volume": 150000.0,
                        "total_oi": 220000.0,
                        "top20_long": 110000.0,
                        "top20_short": 112000.0,
                        "near_higher_than_far": back_flag_default,
                    }
                )
            )
        store.upsert_futures_daily(pd.concat(fut_frames, ignore_index=True))

        # 6. Options (CSI300 510300.SH, CSI1000 000852.SH, STAR50 588000.SH)
        opt_frames = []
        for und in ("510300.SH", "000852.SH", "588000.SH"):
            if und == "588000.SH":
                base_iv, base_pcr, base_skew, phase = 27.0, 0.86, 1.5, 0.7
            elif und == "000852.SH":
                base_iv, base_pcr, base_skew, phase = 23.8, 0.82, -5.8, 0.4
            else:
                base_iv, base_pcr, base_skew, phase = 16.4, 0.68, -1.8, 0.0
            iv = base_iv + (3.4 if und == "000852.SH" else 2.5) * np.sin(np.linspace(phase, 6 + phase, n))
            pcr = base_pcr + 0.12 * np.sin(np.linspace(phase, 5 + phase, n))
            oi_pcr = base_pcr * 1.06 + 0.10 * np.cos(np.linspace(phase, 4.5 + phase, n))
            skew = base_skew + (1.8 if und == "000852.SH" else 1.2) * np.sin(np.linspace(phase, 7 + phase, n))
            if self.scenario == "tech_boom_crowded":
                iv[-15:] = base_iv + np.linspace(4.0, 14.0, 15)
                skew[-15:] = np.linspace(4.0, 11.5, 15)  # Extreme call-buying FOMO skew!
                pcr[-15:] = 0.62
            elif self.scenario in {"tech_ice_bottom", "double_kill_crisis"}:
                iv[-10:] = base_iv + np.linspace(6.0, 18.0 if und == "000852.SH" else 14.0, 10)
                pcr[-10:] = 1.42
                oi_pcr[-10:] = 1.28
                skew[-10:] = -9.5 if und == "000852.SH" else -5.8
            opt_frames.append(
                pd.DataFrame(
                    {
                        "underlying": und,
                        "trade_date": d_str,
                        "ivix": iv,
                        "volume_pcr": pcr,
                        "oi_pcr": oi_pcr,
                        "skew_25d": skew,
                    }
                )
            )
        store.upsert_options_daily(pd.concat(opt_frames, ignore_index=True))

        # 7. Macro yields & Offshore indices (with explicit ExchangeCalendar)
        cn10y = 2.05 - 0.18 * np.linspace(0, 1, n) + 0.04 * np.sin(np.linspace(0, 5, n))
        cn30y = cn10y + 0.22 + (0.08 * tail if self.scenario == "tech_boom_crowded" else -0.06 * tail if self.scenario == "dividend_crowded_trap" else 0.0)
        hsahp = 141.0 + 7.0 * np.sin(np.linspace(0, 4, n))
        if self.scenario == "dividend_crowded_trap":
            hsahp[-20:] = 151.0  # A-share dividend expensive vs HK dividend
        sox = 215.0 * np.cumprod(1.0 + tech_ret_boost * 0.75 + rng.normal(0.0004, 0.011, n))
        ndx = 510.0 * np.cumprod(1.0 + tech_ret_boost * 0.65 + rng.normal(0.0003, 0.009, n))
        hstech = 3800.0 * np.cumprod(1.0 + broad_ret * 0.6 + tech_ret_boost * 0.65)
        a50 = 12500.0 * np.cumprod(1.0 + broad_ret * 0.85)
        usdcnh = 7.18 - 0.06 * np.sin(np.linspace(0, 5, n))

        us10y = 4.25 + 0.25 * np.sin(np.linspace(0, 4, n))
        if self.scenario == "double_kill_crisis":
            us10y[-25:] = np.linspace(4.35, 4.78, 25)
        elif self.scenario == "tech_ice_bottom":
            us10y[-20:] = np.linspace(4.40, 3.95, 20)

        pol_rate = np.where(np.arange(n) < int(n * 0.85), 1.40, 1.25)
        dr007 = pol_rate + 0.08 + 0.14 * np.sin(np.linspace(0, 9, n)) + rng.normal(0, 0.03, n)
        ncd_1y = pol_rate + 0.35 + 0.12 * np.cos(np.linspace(0, 5, n))
        omo_net = rng.normal(80.0, 650.0, n)
        outright_net = np.where(np.arange(n) % 21 == 0, rng.normal(1200.0, 800.0, n), 0.0)
        mlf_net = np.where(np.arange(n) % 22 == 10, rng.normal(-300.0, 900.0, n), 0.0)
        total_net = omo_net + outright_net + mlf_net
        hibor_on = 1.65 + 0.45 * np.sin(np.linspace(0, 8, n)) + np.abs(rng.normal(0, 0.18, n))
        hibor_1w = hibor_on + 0.18 + 0.10 * np.cos(np.linspace(0, 6, n))
        hibor_3m = hibor_1w + 0.28 + 0.08 * np.sin(np.linspace(0, 4, n))

        macro_specs = [
            ("CN10Y", "SSE", cn10y),
            ("CN30Y", "SSE", cn30y),
            ("US10Y", "US", us10y),
            ("HSAHP", "SSE", hsahp),
            ("HSTECH", "SSE", hstech),
            ("A50", "SSE", a50),
            ("USDCNH", "FX24", usdcnh),
            ("SOX", "US", sox),
            ("NDX", "US", ndx),
            ("DR007", "SSE", dr007),
            ("PBOC_POLICY_RATE", "SSE", pol_rate),
            ("NCD_1Y_AAA", "SSE", ncd_1y),
            ("PBOC_OMO_NET_YI", "SSE", omo_net),
            ("PBOC_OUTRIGHT_NET_YI", "SSE", outright_net),
            ("PBOC_MLF_NET_YI", "SSE", mlf_net),
            ("PBOC_TOTAL_NET_YI", "SSE", total_net),
            ("CNH_HIBOR_ON", "HKEX", hibor_on),
            ("CNH_HIBOR_1W", "HKEX", hibor_1w),
            ("CNH_HIBOR_3M", "HKEX", hibor_3m),
        ]
        macro_frames = [
            pd.DataFrame(
                {"series_id": sid, "calendar": cal, "trade_date": d_str, "value": arr}
            )
            for sid, cal, arr in macro_specs
        ]
        store.upsert_macro_series(pd.concat(macro_frames, ignore_index=True))
        return str(d_str[-1])
