"""Bilingual (EN / ZH) localization engine for cockpit snapshots, indicators, and scenarios."""

from __future__ import annotations

import copy
import math
from typing import Any

from stock_monitor.catalog import get_indicator_names_zh
from stock_monitor.domain.chart_spec import localize_axis_spec_dict
from stock_monitor.domain.signal_labels import resolve_signal_label
from stock_monitor.domain.unit_registry import localize_unit

SCENARIOS_ZH: dict[str, str] = {
    "balanced": "哑铃均衡震荡态（科技与红利双端均衡轮动）",
    "tech_boom_crowded": "硬科技主升末端极度拥挤态（TMT成交占比>41%，防坍塌切红利）",
    "tech_ice_bottom": "大盘与科技恐慌冰点出清态（MA20宽度<12%、TRIN极值、IM减仓见底）",
    "dividend_crowded_trap": "红利极致抱团缩圈与煤油破位态（红利占比>8.5%、利差透支）",
    "double_kill_crisis": "股债双杀系统性流动性冲击态（股债正相关同步急跌、退守短债现金）",
}

ASSET_NAMES_ZH: dict[str, str] = {
    "000985.CSI": "中证全指（全A代表）",
    "000300.SH": "沪深300",
    "000852.SH": "中证1000",
    "000688.SH": "科创50",
    "511090.SH": "30年国债ETF",
    "000993.CSI": "中证全指信息",
    "000994.CSI": "中证全指通信",
    "399808.SZ": "中证新能源",
    "513180.SH": "恒生科技ETF",
    "SECTOR:COMPUTING": "算力基础设施",
    "SECTOR:CN_SUB": "国产替代（自主可控）",
    "SECTOR:SEMICONDUCTOR": "半导体景气周期",
    "SECTOR:AI_SOFTWARE": "AI软件与信创计算机",
    "SECTOR:ROBOTICS_EV": "具身智能机器人与智驾",
    "SECTOR:NEW_ENERGY": "新能源硬科技（锂电/光伏/储能）",
    "SECTOR:HK_TECH": "港股恒生科技（互联网平台）",
    "000922.CSI": "中证红利",
    "H00922.CSI": "中证红利全收益",
    "688981.SH": "中芯国际",
    "300308.SZ": "中际旭创",
    "600900.SH": "长江电力",
}

QUADRANT_ZH: dict[str, str] = {
    "Leading": "领涨象限",
    "Weakening": "走弱象限",
    "Lagging": "落后象限",
    "Improving": "改善象限",
    "Warmup": "预热期",
}

SIGNAL_HINT_ZH: dict[str, str] = {
    "bullish_entry": "积极入场/高赔率机会区",
    "neutral_hold": "中性均衡/顺势持有",
    "warning": "局部风险或结构预警",
    "bearish_exit": "高危拥挤或破位风控区",
    "warmup": "历史样本预热中",
}

SUB_SECTOR_ZH: dict[str, str] = {
    "Electronics": "电子",
    "Computers": "计算机",
    "Communications": "通信",
    "Media": "传媒",
    "NewEnergy": "新能源",
    "HKTechETF": "恒科ETF",
}

OI_RESONANCE_ZH: dict[str, str] = {
    "short_covering_bottom": "空头回补筑底（减仓反弹确认）",
    "bullish_long_build": "多头增仓上攻（量价共振看多）",
    "panic_short_build": "空头增仓杀跌（下跌未尽风控）",
    "rally_long_profit_taking": "多头减仓止盈（缩量获利兑现）",
    "long_liquidation": "多头减仓回落（获利盘兑现）",
    "neutral_equilibrium": "多空持仓均衡震荡",
}

MODULE_TITLES_ZH: dict[str, str] = {
    "broad_market": "模块一：大盘总量内部结构与估值锚",
    "smart_money": "模块二：期权与期货聪明钱雷达（波动率曲面 / VRP / 期指基差）",
    "tech_offense": "模块三：泛科技与七大成长赛道进攻雷达（官方宽基 × 7赛道轮动）",
    "dividend_defense": "模块四：红利低波防守与入场/出场清单雷达",
    "barbell": "模块五：科技-红利剪刀差、波动率对比与总控状态",
}

# Derived directly from `stock_monitor.catalog` single source of truth (all 40 M1–M5 core indicators)
INDICATOR_NAMES_ZH: dict[str, str] = get_indicator_names_zh()

CHECKLIST_TITLES_ZH: dict[str, str] = {
    "DIV_ENTRY_STRATEGIC": "左侧战略高赔率建仓信号",
    "DIV_ENTRY_GOLDEN_PIT_DIP": "红利“黄金坑”回撤低吸信号（-7% ~ -14%）",
    "DIV_ENTRY_TECH_ROTATION": "科技过热 / 长债走牛防御切换入场信号",
    "DIV_EXIT_CROWDED_HUDDLE": "红利抱团过热放量 & 内部缩圈止盈出场信号",
    "DIV_EXIT_VALUE_TRAP_OR_REFLATION": "股息利差透支 / 煤油周期破位排雷出场信号",
}

REGIME_SUMMARY_ZH: dict[str, str] = {
    "cash_defense": "系统性压力触发态：检测到股债正相关共跌或宏观/聪明钱综合分低于安全线",
    "dual_overheat_defense": "双端过热预警态：TMT 成交拥挤红灯与红利出场风控规则同时触发",
    "dividend_defense": "中证红利相对占优态：红利综合分领先硬科技，或 TMT 成交占比处于拥挤红灯区",
    "tech_offense": "硬科技相对占优态：科技趋势综合分领先红利，且 TMT 成交占比处于安全阈值内",
    "balanced_barbell": "多空均衡震荡态：科技与红利综合得分接近，各项极端拥挤与系统性风险均未触发",
}

RESONANCE_ZH: dict[str, str] = {
    "Blocked by Systemic Broad Risk": "大盘系统风险一票否决",
    "Sector/Stock Overheated Warning": "所属板块拥挤/短期乖离过热预警",
    "3-Level Bullish Resonance (Sector Leader)": "三级多头共振（板块领涨真龙头）",
    "Uptrend Follower (Sector Laggard)": "趋势跟随（跑输板块后排）",
    "Below Trend / Consolidation": "均线空头或震荡整固中",
    "Warmup": "样本预热期",
}


def localize_scenarios(scenarios: dict[str, str], lang: str = "en") -> dict[str, str]:
    if lang != "zh":
        return dict(scenarios)
    return {k: SCENARIOS_ZH.get(k, v) for k, v in scenarios.items()}


def _fmt_zh_reading(r: dict[str, Any]) -> str:
    iid = r.get("indicator_id", "")
    raw = r.get("raw_value")
    unit = r.get("unit", "")
    pct = r.get("percentile_3y")
    sig = r.get("signal", "neutral_hold")
    ex = r.get("extra") or {}
    _, hint = resolve_signal_label(iid, sig, lang="zh")
    pct_str = f"近3年分位 {pct:.0f}%" if isinstance(pct, (int, float)) else "预热期"
    val_str = f"{raw:.2f}{unit}" if isinstance(raw, (int, float)) else "N/A"

    if iid == "M1.01":
        pe_v = ex.get("pe_ttm")
        pe_p = ex.get("pe_percentile_3y")
        sse_pe_v = ex.get("sse_pe_ttm")
        sse_pe_p = ex.get("sse_pe_percentile_3y")
        pe_part = f"，中证全指官方PE_TTM={pe_v}倍（近3年分位 {pe_p:.0f}%）" if isinstance(pe_v, (int, float)) and isinstance(pe_p, (int, float)) else ""
        sse_part = (
            f"，上证指数官方PE_TTM={sse_pe_v}倍（近3年分位 {sse_pe_p:.0f}%）"
            if isinstance(sse_pe_v, (int, float)) and isinstance(sse_pe_p, (int, float))
            else ""
        )
        return f"全A盈利收益率减10Y国债利差（ERP）={val_str}（{pct_str}）{pe_part}{sse_part}，状态判定：{hint}。"
    if iid == "M1.13":
        smap = ex.get("style_20d_returns_pct") or {}
        legs = " / ".join(
            f"{lbl} {smap[k]:+.1f}%"
            for k, lbl in (("sse50", "上证50"), ("csi300", "沪深300"), ("csi500", "中证500"), ("chinext", "创业板"), ("csi1000", "中证1000"))
            if isinstance(smap.get(k), (int, float))
        )
        leg_s = f"；五宽基20日：{legs}" if legs else ""
        return f"A股小盘-大盘20日风格剪刀差（中证1000减上证50）={val_str}（{pct_str}{leg_s}；{hint}）。"
    if iid == "M1.14":
        pol = ex.get("policy_rate_pct")
        bp = ex.get("dr007_minus_policy_bp")
        ncd = ex.get("ncd_1y_pct")
        pol_s = f"，对照央行主要政策利率锚 {pol:.2f}%（偏离 {bp:+.1f}bp）" if isinstance(pol, (int, float)) and isinstance(bp, (int, float)) else ""
        ncd_s = f"，1Y AAA同业存单 {ncd:.2f}%" if isinstance(ncd, (int, float)) else ""
        return f"银行间DR007={val_str}{pol_s}{ncd_s}（{pct_str}，{hint}）。"
    if iid == "M1.15":
        c20 = ex.get("cum_20d_net_yi")
        flow_lbl = "净投放" if (isinstance(raw, (int, float)) and raw >= 0) else "净回笼"
        abs_str = f"{abs(raw):.2f}{unit}" if isinstance(raw, (int, float)) else "N/A"
        c20_s = f"，近20日累计净额 {c20:+.0f}亿元" if isinstance(c20, (int, float)) else ""
        return f"央行公开市场当日{flow_lbl} {abs_str}{c20_s}（{pct_str}，{hint}）。"
    if iid == "M2.19":
        ma20 = ex.get("cu_au_ma20")
        nh = ex.get("nhci_ret20_pct")
        m12 = ex.get("m1_m2_spread_pp")
        ma_s = f"（vs 20D均线 {float(ma20):.2f}倍）" if _is_finite_number(ma20) else ""
        nh_s = f"，南华工业品20日涨跌 {nh:+.1f}%" if _is_finite_number(nh) else ""
        m12_s = f"，M1-M2剪刀差 {m12:+.1f}%" if _is_finite_number(m12) else ""
        return f"铜金比（CU/AU）={val_str}{ma_s}{nh_s}{m12_s}（{pct_str}，{hint}）。"
    if iid == "M2.20":
        on_v = ex.get("hibor_on_pct")
        m3_v = ex.get("hibor_3m_pct")
        on_s = f"，隔夜 {on_v:.2f}%" if isinstance(on_v, (int, float)) else ""
        m3_s = f"，3个月 {m3_v:.2f}%" if isinstance(m3_v, (int, float)) else ""
        return f"离岸人民币香港同业拆息 CNH HIBOR 1周={val_str}{on_s}{m3_s}（{pct_str}，{hint}）。"
    if iid == "M1.08":
        mn = ex.get("margin_net_buy_yi")
        ef = ex.get("broad_etf_net_flow_yi")
        brk = ex.get("broken_limit_rate_pct")
        mn_s = f"，融资净买额 {mn:+.1f}亿元" if isinstance(mn, (int, float)) else ""
        ef_s = f"，宽基ETF份额净流向 {ef:+.1f}亿元" if isinstance(ef, (int, float)) else ""
        brk_s = f"，涨停炸板率 {brk:.1f}%" if isinstance(brk, (int, float)) else ""
        return f"融资买入占比={val_str}{mn_s}{ef_s}{brk_s}（{pct_str}，{hint}）。"
    if iid == "M1.11":
        mb_yi = ex.get("margin_balance_yi")
        mn5 = ex.get("margin_net_5d_yi")
        obs = ex.get("margin_obs_date")
        bal_s = f"，融资总余额 {mb_yi:.0f}亿元" if isinstance(mb_yi, (int, float)) else ""
        n5_s = f"，近5日净买入 {mn5:+.1f}亿元" if isinstance(mn5, (int, float)) else ""
        obs_s = f"［T-1披露日 {obs}］" if obs else ""
        return f"全A融资余额占流通市值比={val_str}{bal_s}{n5_s}{obs_s}（{pct_str}，{hint}）。"
    if iid == "M1.12":
        act = ex.get("actual_turnover_tn")
        is_p = bool(ex.get("is_intraday_projected"))
        dyi = ex.get("delta_prev_yi")
        vr5 = ex.get("vol_ratio_5d")
        vr20 = ex.get("vol_ratio_20d")
        intra_s = f"［盘中已成交 {act:.2f}万亿，按U型曲线折算全天］" if is_p and isinstance(act, (int, float)) else ""
        dyi_s = f"，较前日 {dyi:+.0f}亿元" if isinstance(dyi, (int, float)) else ""
        vr_s = (
            f"，5D/20D均量比 {vr5:.2f}x / {vr20:.2f}x"
            if isinstance(vr5, (int, float)) and isinstance(vr20, (int, float))
            else ""
        )
        return f"全A日总成交额={val_str}{intra_s}{dyi_s}{vr_s}（{pct_str}，{hint}）。"
    if iid == "M3.25":
        tbal = ex.get("tech_margin_balance_yi")
        tn5 = ex.get("tech_margin_net_5d_yi")
        div_f = ex.get("leverage_divergence")
        obs = ex.get("margin_obs_date")
        div_tag = "【触发价滞杠杆增背离预警！】" if div_f else ""
        b_s = f"，核心成分融资余额 {tbal:.1f}亿元" if isinstance(tbal, (int, float)) else ""
        n5_s = f"，5日净买入 {tn5:+.1f}亿元" if isinstance(tn5, (int, float)) else ""
        obs_s = f"［T-1披露日 {obs}］" if obs else ""
        return f"{div_tag}硬科技融资占流通市值比={val_str}{b_s}{n5_s}{obs_s}（{pct_str}，{hint}）。"
    if iid == "M1.03":
        return f"全A站上MA20={val_str}，MA60={ex.get('ma60_pct', '--')}%，MA200={ex.get('ma200_pct', '--')}%（{pct_str}，{hint}）。"
    if iid == "M2.09":
        cb = ex.get("contracts_ann_basis") or {}
        pairs = "，".join(f"{k}={v:+.2f}%" for k, v in cb.items())
        return f"分红修正年化基差：{pairs}（{pct_str}，{hint}）。"
    if iid == "M2.16":
        dk = "是（触发股债双杀警报！）" if ex.get("is_double_kill") else "否"
        return f"沪深300与30年国债期货40日相关性 {val_str}，是否股债双杀：{dk}（{hint}）。"
    if iid == "M3.17":
        subs = ex.get("sub_sector_shares_pct") or {}
        sub_txt = " · ".join(f"{SUB_SECTOR_ZH.get(str(k), str(k))} {float(v):.1f}%" for k, v in subs.items() if isinstance(v, (int, float)))
        sub_part = f"；细分占比：{sub_txt}" if sub_txt else ""
        return f"TMT四行业成交额占全A {val_str}（{pct_str}，{hint}{sub_part}）。"
    if iid == "M4.24":
        dy_p = ex.get("dividend_yield_pct_3y")
        dy_p_str = f"（自身3Y分位 {dy_p:.0f}%）" if isinstance(dy_p, (int, float)) else ""
        return f"实现滚动股息率 {ex.get('dividend_yield_ttm_pct', '--')}%{dy_p_str}，减10Y国债利差 {val_str}（{pct_str}），减30Y国债利差 {ex.get('spread_vs_cn30y_pct', '--')}%（{hint}）。"
    if iid == "M4.27":
        sp_d = ex.get("stable_minus_cyclical_20d_pct")
        return f"稳定红利减周期红利20日超额：{sp_d:+.1f}pp" if isinstance(sp_d, (int, float)) else ""
    if iid == "M4.28":
        if sig == "warmup":
            return "煤油趋势体检：历史样本预热中"
        brk = ex.get("broken_commodities") or []
        if len(brk) >= 2:
            return f"⚠️ 多品种破位排雷：{', '.join(brk)}（周期红利价值陷阱预警）"
        if len(brk) == 1:
            return f"⚠️ 单品种破位警戒：{', '.join(brk)}（资源股分红承压）"
        return "煤油趋势体检：0 品种破位（派息现金流稳健）"
    if iid == "M5.33":
        if sig == "warmup":
            return "历史样本预热中（等待至少60个交易日以完成远季基差与1年分位门控计算）。"
        vote_en = str(ex.get("compass_vote", "Balanced"))
        if "Hedge Stress" in vote_en:
            vote_zh = "防守/期指全线对冲承压（门控拦截进攻）"
        elif vote_en.startswith("Growth"):
            vote_zh = "成长/小盘科技占优"
        elif vote_en.startswith("Defensive"):
            vote_zh = "防守/大盘红利占优"
        else:
            vote_zh = "风格均衡"
        rel5 = ex.get("rel_basis_5d_pp")
        mpct = ex.get("mkt_basis_pct_1y")
        extra_bits = []
        if isinstance(rel5, (int, float)):
            extra_bits.append(f"IM-IH远季基差差(5D) {rel5:+.2f}pp")
        if isinstance(mpct, (int, float)):
            extra_bits.append(f"全市场远季基差1年分位 {mpct:.0f}%")
        tail = f"（{'；'.join(extra_bits)}）" if extra_bits else ""
        return f"期指双层风格投票：{vote_zh}{tail}"
    if iid == "M5.34":
        reg_k = str(ex.get("regime", "balanced_barbell"))
        reg_txt = REGIME_SUMMARY_ZH.get(reg_k, hint)
        return f"总控综合评分={val_str}（{reg_txt}；状态判定：{hint}）。"
    if iid == "M5.35":
        vc = ex.get("active_tech_risk_contrib_pct")
        hedge_note = _m535_hedge_note(ex, "zh")
        return (
            f"硬科技20日年化波动率 {ex.get('tech_vol_20d_pct', '--')}% vs 红利 {ex.get('dividend_vol_20d_pct', '--')}%"
            f"（20日相关性 ρ={ex.get('equity_corr_20d', '--')}；"
            f"等资金 1:1 基准下科技方差贡献占比={vc if vc is not None else '--'}%{hedge_note}，"
            f"等波动倒数比 {ex.get('risk_parity_tech_pct', '--')} : {ex.get('risk_parity_dividend_pct', '--')}）。"
        )
    return f"当前读数 {val_str}（{pct_str}，状态判定：{hint}）。"


def _is_finite_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


def _m535_hedge_note(ex: dict[str, Any], lang: str) -> str:
    vc = ex.get("active_tech_risk_contrib_pct")
    if not _is_finite_number(vc) or float(vc) <= 100.0:
        return ""
    dc = ex.get("active_dividend_risk_contrib_pct")
    dc_val = float(dc) if _is_finite_number(dc) else round(100.0 - float(vc), 2)
    label = "红利反向减震" if lang == "zh" else "Dividend hedge offset"
    return f" · {label} {dc_val:+.2f}%"


def _fmt_zh_context_note(r: dict[str, Any]) -> str:
    """Return concise off-curve diagnostic context ONLY when extra non-plotted facts exist."""
    iid = r.get("indicator_id", "")
    ex = r.get("extra") or {}
    if iid == "M1.08":
        ef = ex.get("broad_etf_net_flow_yi")
        return f"补充：宽基ETF份额单日净流向 {ef:+.1f}亿元" if isinstance(ef, (int, float)) else ""
    if iid == "M1.11":
        mb_yi = ex.get("margin_balance_yi")
        obs = ex.get("margin_obs_date")
        parts = []
        if isinstance(mb_yi, (int, float)):
            parts.append(f"全A融资总余额 {mb_yi:,.0f}亿元")
        if obs:
            parts.append(f"T-1披露日 {obs}")
        return " · ".join(parts)
    if iid == "M1.12":
        act = ex.get("actual_turnover_tn")
        is_p = bool(ex.get("is_intraday_projected"))
        dyi = ex.get("delta_prev_yi")
        vr5 = ex.get("vol_ratio_5d")
        vr20 = ex.get("vol_ratio_20d")
        parts = []
        if is_p and isinstance(act, (int, float)):
            parts.append(f"盘中已成交 {act:.2f}万亿（U型曲线折算）")
        if isinstance(dyi, (int, float)):
            parts.append(f"较前日 {dyi:+,.0f}亿元")
        if isinstance(vr5, (int, float)) and isinstance(vr20, (int, float)):
            parts.append(f"5D/20D均量比 {vr5:.2f}x / {vr20:.2f}x")
        return " · ".join(parts)
    if iid == "M2.10":
        fc = ex.get("front_contract", "")
        farc = ex.get("far_contract", "")
        fdte = ex.get("front_dte")
        fardte = ex.get("far_dte")
        df1 = ex.get("front_1d_pp")
        dfar1 = ex.get("far_1d_pp")
        c_part = f"当月 {fc}({fdte}D) vs 远季 {farc}({fardte}D)" if fc and farc and fdte is not None and fardte is not None else f"当月 {fc} vs 远季 {farc}"
        if isinstance(df1, (int, float)) and isinstance(dfar1, (int, float)):
            leg_hint = "近月快速修复主导" if (df1 > 0.5 and df1 > dfar1 + 1.0) else ("远季主动走弱" if dfar1 < -1.0 and dfar1 < df1 - 1.0 else "双腿同步演化")
            return f"{c_part} · 单日当月 {df1:+.2f}pp / 远季 {dfar1:+.2f}pp（{leg_hint}）"
        return c_part
    if iid == "M2.11":
        st = str(ex.get("resonance_state", "neutral_equilibrium"))
        sp5 = ex.get("spot_5d_pct")
        sp_part = f" · 现货5日 {sp5:+.2f}%" if isinstance(sp5, (int, float)) else ""
        return f"三维共振定性：{OI_RESONANCE_ZH.get(st, st)}{sp_part}"
    if iid in {"M2.12", "M2.13"}:
        oip = ex.get("oi_pcr")
        vp = ex.get("volume_pcr")
        fw = ex.get("flow_to_wall_ratio")
        if isinstance(oip, (int, float)) and isinstance(vp, (int, float)):
            regime_zh = (
                "日内追沽升温"
                if isinstance(fw, (int, float)) and fw >= 1.15
                else ("过夜认沽保护墙厚实" if oip >= 0.85 else "日内认购交投活跃" if isinstance(fw, (int, float)) and fw <= 0.80 else "期权多空持仓均衡")
            )
            tag = "沪深300期权墙" if iid == "M2.12" else "中证1000期权墙"
            return f"{tag}：持仓PCR {oip:.2f}x vs 成交PCR {vp:.2f}x（{regime_zh}）"
    if iid == "M2.14":
        v3 = ex.get("vrp_300_pp")
        v10 = ex.get("vrp_1000_pp")
        if isinstance(v3, (int, float)) and isinstance(v10, (int, float)):
            st_zh = (
                "⚠️ 实波击穿隐波倒挂，警惕Gamma冲击"
                if (v3 <= -3.0 or v10 <= -8.0)
                else ("隐波计入丰厚恐慌溢价，左侧赔率优" if v3 >= 5.5 else "隐波风险溢价处于常态区间")
            )
            return f"大盘VRP {v3:+.2f}pp · 小盘VRP {v10:+.2f}pp（{st_zh}）"
    if iid == "M2.15":
        m_iv = ex.get("mo_iv_pct")
        i_iv = ex.get("io_iv_pct")
        sp_pp = ex.get("iv_spread_pp")
        if isinstance(m_iv, (int, float)) and isinstance(i_iv, (int, float)) and isinstance(sp_pp, (int, float)):
            st_zh = "⚠️ 小盘尾部波动显著溢价" if sp_pp >= 14.0 else ("大小盘期权定价收敛温和" if sp_pp <= 9.0 else "小盘隐波常态溢价")
            return f"MO隐波 {m_iv:.1f}% vs IO隐波 {i_iv:.1f}%（{st_zh}）"
    if iid == "M2.16":
        cr = ex.get("curve_regime", "")
        dk_zh = "⚠️ 触发股债双杀系统性警报！" if ex.get("is_double_kill") else "股债双杀监测：未触发"
        return f"{dk_zh} · 曲线形态：{cr}" if cr else dk_zh
    if iid == "M2.17":
        cnh = ex.get("usdcnh")
        return f"离岸人民币汇率 USD/CNH：{cnh:.4f}" if isinstance(cnh, (int, float)) else ""
    if iid == "M2.19":
        cur_r, ma20 = ex.get("cu_au_ratio"), ex.get("cu_au_ma20")
        if _is_finite_number(cur_r) and _is_finite_number(ma20) and float(ma20) > 0.0:
            diff_pct = (float(cur_r) / float(ma20) - 1.0) * 100.0
            diff_pct = 0.0 if abs(diff_pct) < 0.005 else diff_pct
            return f"铜金比 {float(cur_r):.2f}倍 vs 20D均线 {float(ma20):.2f}倍（{diff_pct:+.2f}%）"
        return ""
    if iid == "M3.17":
        subs = ex.get("sub_sector_shares_pct") or {}
        sub_txt = " · ".join(
            f"{SUB_SECTOR_ZH.get(str(k), str(k))} {float(v):.1f}%"
            for k, v in subs.items()
            if isinstance(v, (int, float))
        )
        return f"细分占全A：{sub_txt}" if sub_txt else ""
    if iid == "M3.21":
        ranked = ex.get("ranked_sub_sectors") or []
        if ranked and isinstance(ranked[0], dict):
            top = ranked[0]
            nm = ASSET_NAMES_ZH.get(str(top.get("symbol", "")), str(top.get("name", "")))
            qd = QUADRANT_ZH.get(str(top.get("quadrant", "")), str(top.get("quadrant", "")))
            return f"领涨子赛道：{nm}（{qd} · 综合得分 {top.get('score', '--')}）"
        return ""
    if iid == "M3.24":
        disp = ex.get("sub_sector_dispersion_20d_pct")
        return f"子赛道20日收益离散度：{disp:.1f}%" if isinstance(disp, (int, float)) else ""
    if iid == "M3.25":
        tbal = ex.get("tech_margin_balance_yi")
        div_f = ex.get("leverage_divergence")
        obs = ex.get("margin_obs_date")
        parts = []
        if div_f:
            parts.append("⚠️ 触发「价滞杠杆增」背离预警")
        if isinstance(tbal, (int, float)):
            parts.append(f"核心成分融资余额 {tbal:,.1f}亿元")
        if obs:
            parts.append(f"T-1披露日 {obs}")
        return " · ".join(parts)
    if iid == "M4.27":
        sp_d = ex.get("stable_minus_cyclical_20d_pct")
        return f"稳定红利减周期红利20日超额：{sp_d:+.1f}pp" if isinstance(sp_d, (int, float)) else ""
    if iid == "M4.28":
        if str(r.get("signal", "")) == "warmup":
            return "煤油趋势体检：历史样本预热中"
        brk = ex.get("broken_commodities") or []
        if len(brk) >= 2:
            return f"⚠️ 多品种破位排雷：{', '.join(brk)}"
        if len(brk) == 1:
            return f"⚠️ 单品种破位警戒：{', '.join(brk)}"
        return "煤油趋势体检：0 品种破位（派息现金流稳健）"
    if iid == "M5.33":
        if str(r.get("signal", "")) == "warmup":
            return "历史样本预热中（等待远季基差与1年分位门控就绪）"
        vote_en = str(ex.get("compass_vote", "Balanced"))
        if "Hedge Stress" in vote_en:
            vote_zh = "防守/期指全线对冲承压"
        elif vote_en.startswith("Growth"):
            vote_zh = "成长/小盘科技占优"
        elif vote_en.startswith("Defensive"):
            vote_zh = "防守/大盘红利占优"
        else:
            vote_zh = "风格均衡"
        mpct = ex.get("mkt_basis_pct_1y")
        suffix = f" · 远季基差1Y分位 {mpct:.0f}%" if isinstance(mpct, (int, float)) else ""
        return f"期指双层风格投票：{vote_zh}{suffix}"
    if iid == "M5.34":
        reg_k = str(ex.get("regime", "balanced_barbell"))
        return REGIME_SUMMARY_ZH.get(reg_k, "")
    if iid == "M5.35":
        corr = ex.get("equity_corr_20d")
        vc = ex.get("active_tech_risk_contrib_pct")
        if corr is not None and vc is not None:
            return f"科技-红利20日相关性 ρ={corr} · 等资金1:1科技方差占比 {vc}%{_m535_hedge_note(ex, 'zh')}"
    return ""


def _localize_trace_item(tr: dict[str, Any], lang: str, indicator_id: str = "") -> None:
    sig_k = str(tr.get("signal", "neutral_hold"))
    tr_key = str(tr.get("key") or "")
    s_short, s_text = resolve_signal_label(indicator_id, sig_k, trace_key=tr_key or None, lang=lang)
    tr["signal_short"] = s_short
    tr["signal_text"] = s_text
    tr["label"] = tr.get("label_zh", tr.get("label", "")) if lang == "zh" else tr.get("label_en", tr.get("label", ""))
    tr["unit"] = localize_unit(str(tr.get("unit") or ""), lang)
    if isinstance(tr.get("axis_spec"), dict):
        tr["axis_spec"] = localize_axis_spec_dict(tr["axis_spec"], lang)
        if tr["unit"]:
            tr["axis_spec"]["unit"] = tr["unit"]


def _fmt_en_context_note(r: dict[str, Any]) -> str:
    """Return concise English off-curve diagnostic context ONLY when extra non-plotted facts exist."""
    iid = r.get("indicator_id", "")
    ex = r.get("extra") or {}
    if iid == "M1.08":
        ef = ex.get("broad_etf_net_flow_yi")
        return f"Broad ETF daily net flow {ef / 10.0:+.2f}B RMB" if isinstance(ef, (int, float)) else ""
    if iid == "M1.11":
        mb_yi = ex.get("margin_balance_yi")
        obs = ex.get("margin_obs_date")
        parts = []
        if isinstance(mb_yi, (int, float)):
            parts.append(f"All-A margin balance {mb_yi / 10.0:,.1f}B RMB")
        if obs:
            parts.append(f"T-1 {obs}")
        return " · ".join(parts)
    if iid == "M1.12":
        act = ex.get("actual_turnover_tn")
        is_p = bool(ex.get("is_intraday_projected"))
        dyi = ex.get("delta_prev_yi")
        vr5 = ex.get("vol_ratio_5d")
        vr20 = ex.get("vol_ratio_20d")
        parts = []
        if is_p and isinstance(act, (int, float)):
            parts.append(f"Intraday {act:.2f}T (U-curve projected)")
        if isinstance(dyi, (int, float)):
            parts.append(f"vs Prev {dyi / 10.0:+,.1f}B RMB")
        if isinstance(vr5, (int, float)) and isinstance(vr20, (int, float)):
            parts.append(f"5D/20D Vol Ratio {vr5:.2f}x / {vr20:.2f}x")
        return " · ".join(parts)
    if iid == "M2.10":
        fc = ex.get("front_contract", "")
        farc = ex.get("far_contract", "")
        fdte = ex.get("front_dte")
        fardte = ex.get("far_dte")
        df1 = ex.get("front_1d_pp")
        dfar1 = ex.get("far_1d_pp")
        c_part = f"Front {fc}({fdte}D) vs Far {farc}({fardte}D)" if fc and farc and fdte is not None and fardte is not None else f"Front {fc} vs Far {farc}"
        if isinstance(df1, (int, float)) and isinstance(dfar1, (int, float)):
            return f"{c_part} · 1D Δ Front {df1:+.2f}pp / Far {dfar1:+.2f}pp"
        return c_part
    if iid == "M2.11":
        st = str(ex.get("resonance_state", "neutral_equilibrium")).replace("_", " ")
        sp5 = ex.get("spot_5d_pct")
        sp_part = f" · Spot 5D {sp5:+.2f}%" if isinstance(sp5, (int, float)) else ""
        return f"3D OI-Price-Basis State: {st}{sp_part}"
    if iid in {"M2.12", "M2.13"}:
        oip = ex.get("oi_pcr")
        vp = ex.get("volume_pcr")
        fw = ex.get("flow_to_wall_ratio")
        if isinstance(oip, (int, float)) and isinstance(vp, (int, float)):
            tag = "CSI300 IO" if iid == "M2.12" else "CSI1000 MO"
            return f"{tag} Put/Call Wall: OI PCR {oip:.2f}x vs Vol PCR {vp:.2f}x (Flow/Wall {fw:.2f}x)" if isinstance(fw, (int, float)) else f"{tag}: OI PCR {oip:.2f}x vs Vol PCR {vp:.2f}x"
    if iid == "M2.14":
        v3 = ex.get("vrp_300_pp")
        v10 = ex.get("vrp_1000_pp")
        if isinstance(v3, (int, float)) and isinstance(v10, (int, float)):
            st_en = "RV > IV inversion active" if (v3 <= -3.0 or v10 <= -8.0) else ("Rich fear premium" if v3 >= 5.5 else "Normal VRP regime")
            return f"CSI300 VRP {v3:+.2f}pp · CSI1000 VRP {v10:+.2f}pp ({st_en})"
    if iid == "M2.15":
        m_iv = ex.get("mo_iv_pct")
        i_iv = ex.get("io_iv_pct")
        sp_pp = ex.get("iv_spread_pp")
        if isinstance(m_iv, (int, float)) and isinstance(i_iv, (int, float)) and isinstance(sp_pp, (int, float)):
            return f"MO IV {m_iv:.1f}% vs IO IV {i_iv:.1f}% (Spread {sp_pp:+.2f}pp)"
    if iid == "M2.16":
        cr = ex.get("curve_regime", "")
        dk_en = "⚠️ Systemic stock-bond double-kill triggered!" if ex.get("is_double_kill") else "Stock-bond double-kill: Inactive"
        return f"{dk_en} · {cr}" if cr else dk_en
    if iid == "M2.17":
        cnh = ex.get("usdcnh")
        return f"Offshore FX USD/CNH: {cnh:.4f}" if isinstance(cnh, (int, float)) else ""
    if iid == "M2.19":
        cur_r, ma20 = ex.get("cu_au_ratio"), ex.get("cu_au_ma20")
        if _is_finite_number(cur_r) and _is_finite_number(ma20) and float(ma20) > 0.0:
            diff_pct = (float(cur_r) / float(ma20) - 1.0) * 100.0
            diff_pct = 0.0 if abs(diff_pct) < 0.005 else diff_pct
            return f"CU/AU {float(cur_r):.2f}x vs MA20 {float(ma20):.2f}x ({diff_pct:+.2f}%)"
        return ""
    if iid == "M3.17":
        subs = ex.get("sub_sector_shares_pct") or {}
        sub_txt = " · ".join(f"{k} {float(v):.1f}%" for k, v in subs.items() if isinstance(v, (int, float)))
        return f"Sub-sector shares: {sub_txt}" if sub_txt else ""
    if iid == "M3.21":
        ranked = ex.get("ranked_sub_sectors") or []
        if ranked and isinstance(ranked[0], dict):
            top = ranked[0]
            return f"Top leader: {top.get('name', '')} ({top.get('quadrant', '')} · Score {top.get('score', '--')})"
        return ""
    if iid == "M3.24":
        disp = ex.get("sub_sector_dispersion_20d_pct")
        return f"Sub-sector 20D dispersion: {disp:.1f}%" if isinstance(disp, (int, float)) else ""
    if iid == "M3.25":
        tbal = ex.get("tech_margin_balance_yi")
        div_f = ex.get("leverage_divergence")
        obs = ex.get("margin_obs_date")
        parts = []
        if div_f:
            parts.append("⚠️ Price-Stall / Leverage-Surge Divergence!")
        if isinstance(tbal, (int, float)):
            parts.append(f"Tech margin balance {tbal / 10.0:,.1f}B RMB")
        if obs:
            parts.append(f"T-1 {obs}")
        return " · ".join(parts)
    if iid == "M4.27":
        sp_d = ex.get("stable_minus_cyclical_20d_pct")
        return f"Stable minus Cyclical 20D spread: {sp_d:+.1f}pp" if isinstance(sp_d, (int, float)) else ""
    if iid == "M4.28":
        if str(r.get("signal", "")) == "warmup":
            return "Commodity trend guard: warmup"
        brk = ex.get("broken_commodities") or []
        if len(brk) >= 2:
            return f"⚠️ Value-trap breakdown ({len(brk)}): {', '.join(brk)}"
        if len(brk) == 1:
            return f"⚠️ Single breakdown warning: {', '.join(brk)}"
        return "Commodity trend guard: 0 broken"
    if iid == "M5.33":
        if str(r.get("signal", "")) == "warmup":
            return "Warmup: waiting for sufficient far-quarter basis history (1Y gate)"
        vote_en = str(ex.get("compass_vote", "Balanced"))
        mpct = ex.get("mkt_basis_pct_1y")
        suffix = f" · Mkt Far-Basis 1Y Pct {mpct:.0f}%" if isinstance(mpct, (int, float)) else ""
        return f"Dual-layer futures vote: {vote_en}{suffix}"
    if iid == "M5.34":
        return str(r.get("interpretation") or "")
    if iid == "M5.35":
        corr = ex.get("equity_corr_20d")
        vc = ex.get("active_tech_risk_contrib_pct")
        if corr is not None and vc is not None:
            return f"20D Tech-Div corr ρ={corr} · 1:1 equal-capital Tech variance share {vc}%{_m535_hedge_note(ex, 'en')}"
    return ""


def localize_snapshot(snapshot: dict[str, Any], lang: str = "en", cfg: Any = None) -> dict[str, Any]:
    """Return an English or Chinese localized deep copy of a cockpit snapshot dictionary."""
    out = copy.deepcopy(snapshot)
    names_zh = get_indicator_names_zh(cfg) if cfg is not None else INDICATOR_NAMES_ZH
    if lang != "zh":
        for mod in (out.get("modules") or {}).values():
            for r in mod.get("readings") or []:
                iid = str(r.get("indicator_id") or "")
                sig_r = str(r.get("signal") or "neutral_hold")
                r["unit"] = localize_unit(str(r.get("unit") or ""), "en")
                ex_r = r.get("extra")
                if isinstance(ex_r, dict):
                    ex_r["signal_short"], ex_r["signal_text"] = resolve_signal_label(iid, sig_r, lang="en")
                    if isinstance(ex_r.get("axis_spec"), dict):
                        ex_r["axis_spec"] = localize_axis_spec_dict(ex_r["axis_spec"], "en")
                    if isinstance(ex_r.get("series_list"), list):
                        for tr in ex_r["series_list"]:
                            if isinstance(tr, dict):
                                _localize_trace_item(tr, "en", indicator_id=iid)
                    if isinstance(ex_r.get("curve_summaries"), list):
                        for cs in ex_r["curve_summaries"]:
                            if isinstance(cs, dict):
                                _localize_trace_item(cs, "en", indicator_id=iid)
                    ex_r["context_note"] = _fmt_en_context_note(r)
        return out
    reg = str(out.get("recommended_regime", "balanced_barbell"))
    if reg in REGIME_SUMMARY_ZH:
        out["headline"] = REGIME_SUMMARY_ZH[reg]

    for mod_key, mod in (out.get("modules") or {}).items():
        mod["title"] = MODULE_TITLES_ZH.get(mod_key, mod.get("title", ""))
        sc = mod.get("score")
        st_hint = SIGNAL_HINT_ZH.get(mod.get("state", "neutral_hold"), "")
        mod["summary"] = (
            f"模块综合评分 {sc:.1f} / 100 —— {st_hint}"
            if isinstance(sc, (int, float))
            else "历史数据样本预热中"
        )
        for r in mod.get("readings") or []:
            iid = r.get("indicator_id", "")
            sig_r = str(r.get("signal") or "neutral_hold")
            r["unit"] = localize_unit(str(r.get("unit") or ""), "zh")
            r["name"] = names_zh.get(iid, r.get("name", ""))
            r["interpretation"] = _fmt_zh_reading(r)
            ex_r = r.get("extra")
            if isinstance(ex_r, dict):
                ex_r["signal_short"], ex_r["signal_text"] = resolve_signal_label(iid, sig_r, lang="zh")
                if isinstance(ex_r.get("axis_spec"), dict):
                    ex_r["axis_spec"] = localize_axis_spec_dict(ex_r["axis_spec"], "zh")
                if isinstance(ex_r.get("series_list"), list):
                    for tr in ex_r["series_list"]:
                        if isinstance(tr, dict):
                            _localize_trace_item(tr, "zh", indicator_id=iid)
                if isinstance(ex_r.get("curve_summaries"), list):
                    for cs in ex_r["curve_summaries"]:
                        if isinstance(cs, dict):
                            _localize_trace_item(cs, "zh", indicator_id=iid)
                ex_r["context_note"] = _fmt_zh_context_note(r)

        for chk in mod.get("checklist") or []:
            rid = chk.get("rule_id", "")
            chk["title"] = CHECKLIST_TITLES_ZH.get(rid, chk.get("title", ""))
            trig_txt = "【已触发】" if chk.get("triggered") else "【未触发】"
            dir_txt = "入场条件" if chk.get("direction") == "entry" else "出场风控条件"
            chk["detail"] = f"{trig_txt}{dir_txt} —— {chk.get('detail', '')}"

    for sec in out.get("sector_rankings") or []:
        sym = sec.get("symbol", "")
        sec["name"] = ASSET_NAMES_ZH.get(sym, sec.get("name", sym))
        q_en = sec.get("rrg_quadrant", "")
        sec["rrg_quadrant"] = QUADRANT_ZH.get(q_en, q_en)
        m_cap = sec.get("margin_cap_ratio_pct")
        m_part = f" | 融资占流通：{m_cap:.2f}%" if isinstance(m_cap, (int, float)) else ""
        sec["verdict"] = (
            f"RRG所处：{sec['rrg_quadrant']} | 拥挤度分位：{sec.get('crowding_percentile_3y', 0):.0f}% | "
            f"MA20宽度：{sec.get('ma20_breadth_pct', 0):.1f}%{m_part} | 综合得分：{sec.get('score', 0)}"
        )

    for stk in out.get("stock_diagnostics") or []:
        sym = stk.get("symbol", "")
        stk["name"] = ASSET_NAMES_ZH.get(sym, stk.get("name", sym))
        res_en = stk.get("resonance_state", "")
        stk["resonance_state"] = RESONANCE_ZH.get(res_en, res_en)
        sm_cap = stk.get("margin_cap_ratio_pct")
        sm_n5 = stk.get("margin_net_5d_yi")
        sm_part = (
            f"，融资占流通 {sm_cap:.2f}%（5日净买 {sm_n5:+.1f}亿）"
            if isinstance(sm_cap, (int, float)) and isinstance(sm_n5, (int, float))
            else (f"，融资占流通 {sm_cap:.2f}%" if isinstance(sm_cap, (int, float)) else "")
        )
        stk["verdict"] = (
            f"{stk['resonance_state']}：相对所属板块20日超额 {stk.get('alpha_vs_sector_20d_pct', 0):+.1f}%，"
            f"右偏RSRS {stk.get('right_skewed_rsrs', 0):+.2f}{sm_part}，2×ATR波动率参考位 {stk.get('stop_loss_2atr', 0):.2f}。"
        )

    return out
