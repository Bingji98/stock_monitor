"""Bilingual (EN / ZH) localization engine for cockpit snapshots, indicators, and scenarios."""

from __future__ import annotations

import copy
from typing import Any

from stock_monitor.catalog import get_indicator_names_zh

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
    "SECTOR:COMPUTING": "算力基础设施",
    "SECTOR:CN_SUB": "国产替代（自主可控）",
    "SECTOR:SEMICONDUCTOR": "半导体景气周期",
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
    "warning": "局部过热或背离预警",
    "bearish_exit": "高危拥挤或破位风控区",
    "warmup": "历史样本预热中",
}

MODULE_TITLES_ZH: dict[str, str] = {
    "broad_market": "模块一：大盘总量内部结构与估值锚",
    "smart_money": "模块二：股指/国债/商品期货与期权聪明钱雷达",
    "tech_offense": "模块三：硬科技进攻雷达（算力基建 / 国产替代 / 半导体周期）",
    "dividend_defense": "模块四：红利低波防守与入场/出场清单雷达",
    "barbell": "模块五：哑铃剪刀差、风险平价与总控驾驶舱",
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

REGIME_HEADLINES_ZH: dict[str, tuple[str, list[str]]] = {
    "cash_defense": (
        "系统性避险状态：检测到股债共跌或流动性压力 —— 优先退守短债与货币ETF",
        [
            "建议将权益总仓位上限压缩至 25% 以内，75% 停泊于短久期货币或国债 ETF 缓冲波动。",
            "观察中金所 IM 期指减仓企稳与股债相关性回归后再恢复常态配置。",
        ],
    ),
    "dual_overheat_defense": (
        "双端过热谨慎状态：硬科技拥挤与红利出场清单同时触发 —— 提高国债/短融缓冲垫至 60%",
        [
            "硬科技（TMT 拥挤红灯）与中证红利（出场清单触发）同时面临阶段性风险，不宜将止盈资金追高切换至另一过热端。",
            "建议压降权益上限至 40%（15% 硬科技 / 25% 中证红利 / 60% 国债短融缓冲垫），静待拥挤度或股息利差修复。",
        ],
    ),
    "dividend_defense": (
        "哑铃防守倾斜状态：降低高拥挤硬科技暴露，侧重中证红利防守端",
        [
            "TMT 成交占比进入拥挤警戒区或长债趋势占优，分批兑现硬科技浮盈并向中证红利倾斜。",
            "结合 A+H 双重上市溢价（HSAHP）在 A 股中证红利与港股通高股息产品之间比较税后性价比。",
        ],
    ),
    "tech_offense": (
        "哑铃进攻倾斜状态：超配硬科技领涨主线（算力基建 / 国产替代 / 半导体周期）",
        [
            "在 TMT 成交占比低于 38.5% 红灯线的前提下，重点持有 RRG 处于领涨/改善象限的前 1~2 只科技 ETF。",
            "若红利出场清单已触发（利差透支、放量抱团或煤油期货破位），将红利仓位降回基础底仓。",
        ],
    ),
    "balanced_barbell": (
        "标准哑铃均衡状态：硬科技进攻端与红利防守端等权均衡配置",
        [
            "建议维持 37.5% 硬科技 ETF + 37.5% 红利低波 ETF + 25% 国债/短融现金机动垫。",
            "仅当科技-红利收益剪刀差或单一板块拥挤度突破 90% 极端分位时执行逆向再平衡高低切。",
        ],
    ),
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
    hint = SIGNAL_HINT_ZH.get(sig, "")
    pct_str = f"近3年分位 {pct:.0f}%" if isinstance(pct, (int, float)) else "预热期"
    val_str = f"{raw:.2f}{unit}" if isinstance(raw, (int, float)) else "N/A"

    if iid == "M1.01":
        pe_v = ex.get("pe_ttm")
        pe_p = ex.get("pe_percentile_3y")
        pe_part = f"，中证全指官方PE_TTM={pe_v}倍（近3年分位 {pe_p:.0f}%）" if isinstance(pe_v, (int, float)) and isinstance(pe_p, (int, float)) else ""
        return f"全A盈利收益率减10Y国债利差（ERP）={val_str}（{pct_str}）{pe_part}，状态判定：{hint}。"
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
    if iid == "M2.13":
        dk = "是（触发股债双杀警报！）" if ex.get("is_double_kill") else "否"
        return f"沪深300与30年国债期货40日相关性 {val_str}，是否股债双杀：{dk}（{hint}）。"
    if iid == "M3.17":
        subs = ex.get("sub_sector_shares_pct") or {}
        return f"TMT四行业成交额占全A {val_str}（{pct_str}，{hint}；细分占比：{subs}）。"
    if iid == "M4.24":
        dy_p = ex.get("dividend_yield_pct_3y")
        dy_p_str = f"（自身3Y分位 {dy_p:.0f}%）" if isinstance(dy_p, (int, float)) else ""
        return f"实现滚动股息率 {ex.get('dividend_yield_ttm_pct', '--')}%{dy_p_str}，减10Y国债利差 {val_str}（{pct_str}），减30Y国债利差 {ex.get('spread_vs_cn30y_pct', '--')}%（{hint}）。"
    if iid == "M5.35":
        return (
            f"等风险预算基准配比为 {ex.get('risk_parity_tech_pct', '--')}% 科技 / {ex.get('risk_parity_dividend_pct', '--')}% 红利"
            f"（科技波动率 {ex.get('tech_vol_20d_pct', '--')}% vs 红利 {ex.get('dividend_vol_20d_pct', '--')}%；"
            f"当前建议仓位下科技风险贡献度占比={ex.get('active_tech_risk_contrib_pct', '--')}%）。"
        )
    return f"当前读数 {val_str}（{pct_str}，状态判定：{hint}）。"


def localize_snapshot(snapshot: dict[str, Any], lang: str = "en") -> dict[str, Any]:
    """Return an English or Chinese localized deep copy of a cockpit snapshot dictionary."""
    if lang != "zh":
        return snapshot

    out = copy.deepcopy(snapshot)
    reg = str(out.get("recommended_regime", "balanced_barbell"))
    if reg in REGIME_HEADLINES_ZH:
        zh_head, zh_notes = REGIME_HEADLINES_ZH[reg]
        out["headline"] = zh_head
        out["action_notes"] = list(zh_notes)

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
            if iid == "M1.12":
                r["unit"] = "万亿"
            r["name"] = INDICATOR_NAMES_ZH.get(iid, r.get("name", ""))
            r["interpretation"] = _fmt_zh_reading(r)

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
