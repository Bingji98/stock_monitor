"""Bilingual (EN / ZH) localization engine for cockpit snapshots, indicators, and scenarios."""

from __future__ import annotations

import copy
from typing import Any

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
    "000922.CSI": "中证红利低波",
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

INDICATOR_NAMES_ZH: dict[str, str] = {
    "M1.01": "全A股债风险溢价 ERP（100/PE - 10Y国债）",
    "M1.02": "A股成交额修正版 TRIN（10日几何均值 & 对数TRIN）",
    "M1.03": "全A多周期均线宽度矩阵（MA20 / MA60 / MA200占比）",
    "M1.04": "扩容归一化麦克连摆动指标（McClellan）",
    "M1.05": "全A创60日/250日新高减新低净占比（NH-NL%）",
    "M1.06": "全A自由流通换手率 & Amihud非流动性冲击",
    "M1.07": "全A前5%成交额集中度 & 个股平均相关性",
    "M1.08": "融资买入占比、宽基ETF净流向 & 涨停炸板热度",
    "M1.09": "华泰牛熊指标（20日波动率 / 20日换手率比值）",
    "M1.10": "Zweig宽度冲量（ZBT）& 250日麦克连累积指数",
    "M2.09": "中金所 IH/IF/IC/IM 分红修正年化基差率",
    "M2.10": "股指期货跨期期限结构斜率（远季 - 当月）",
    "M2.11": "期指 持仓量(OI) × 价格 × 基差 三维共振状态",
    "M2.12": "中金所前20会员净空单占比 & 日内投机度（Vol/OI）",
    "M2.13": "股债40日滚动相关性（沪深300 vs 30年国债TL）& 曲线形态",
    "M2.14": "工业品/沪金比、商品近月升水占比 & 热卷/螺纹比",
    "M2.15": "沪深300期权隐波（iVIX）、认沽认购比（PCR）& 偏度",
    "M2.16": "跨时段离岸先行锚（富时A50、恒科期指 & 离岸人民币）",
    "M2.17": "中美10年期国债利差（CN10Y - 因果对齐US10Y）",
    "M3.17": "TMT四行业总成交额占比 & 细分拥挤度红绿灯",
    "M3.18": "硬科技子赛道内部 MA20/MA60 宽度 & 缩圈背离",
    "M3.19": "硬科技超额相对强弱（RS vs 沪深300）& 20日乖离率",
    "M3.20": "符号安全版右偏 RSRS 标准分 & LLT 低延迟趋势斜率",
    "M3.21": "科技内部 JdK RRG 四象限排名 & 20日夏普动量",
    "M3.22": "科创50ETF期权（588000）隐波、PCR & 看涨偏度",
    "M3.23": "全球硬科技映射（因果对齐费城半导体SOX & 广期所工业硅）",
    "M3.24": "硬科技20日量价相关性（VPC）& 子赛道收益离散度",
    "M4.24": "中证红利股息率减 10Y / 30Y 国债双利差",
    "M4.25": "中证红利成交额占全A比例（拥挤逃顶/冷清低吸锚）",
    "M4.26": "红利20日已实现波动率分位 & RSI(14)顶背离监测",
    "M4.27": "红利内部 MA20 缩圈度 & 稳定红利 vs 周期红利分化",
    "M4.28": "周期红利排雷锚（焦煤JM / 焦炭J / 原油SC 趋势）",
    "M4.29": "恒生沪深港通 AH 股溢价指数（HSAHP）",
    "M4.30": "A股分红抢权/除权日历季节性窗口",
    "M4.31": "红利250日高点回撤（黄金坑低吸锚）& 60日长债Beta",
    "M5.31": "科技减红利 20日 / 60日 收益率剪刀差",
    "M5.32": "TMT / 中证红利 成交额拥挤度天平比值",
    "M5.33": "期指风格久期风向标（IM/IH比价 + 基差差值 + 30Y国债）",
    "M5.34": "全景三维驾驶舱总评分 & 哑铃仓位体制建议",
    "M5.35": "哑铃逆波动率风险平价基准 & 实际风险预算占比",
}

CHECKLIST_TITLES_ZH: dict[str, str] = {
    "DIV_ENTRY_STRATEGIC": "左侧战略高赔率建仓信号",
    "DIV_ENTRY_GOLDEN_PIT_DIP": "红利“黄金坑”回撤低吸信号（-7% ~ -14%）",
    "DIV_ENTRY_TECH_ROTATION": "科技过热 / 长债走牛防御切换入场信号",
    "DIV_EXIT_CROWDED_HUDDLE": "红利抱团过热放量 & 内部缩圈止盈出场信号",
    "DIV_EXIT_VALUE_TRAP_OR_REFLATION": "股息利差透支 / 煤油周期破位排雷出场信号",
}

REGIME_HEADLINES_ZH: dict[str, tuple[str, list[str]]] = {
    "cash_defense": (
        "系统性避险状态：检测到股债双杀或流动性冲击 —— 优先退守短债与货币ETF",
        [
            "将权益总仓位上限压缩至 25% 以内，75% 停泊于短融或国债政金债 ETF 规避负反馈冲击。",
            "耐心等待中金所 IM 期指恐慌增仓杀跌结束、股债相关性恢复负相关后再重新加仓。",
        ],
    ),
    "dividend_defense": (
        "哑铃防守倾斜状态：止盈高拥挤硬科技，超配红利低波防守端",
        [
            "TMT 成交占比进入高危拥挤区或长债占优，分批兑现硬科技浮盈并切换至红利低波。",
            "结合恒生 AH 溢价指数（HSAHP）在 A 股中证红利与港股通高股息 ETF 之间择优分配。",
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
        return f"股息率 {ex.get('dividend_yield_ttm_pct', '--')}%，减10Y国债利差 {val_str}（{pct_str}），减30Y国债利差 {ex.get('spread_vs_cn30y_pct', '--')}%（{hint}）。"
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
        sec["verdict"] = (
            f"RRG所处：{sec['rrg_quadrant']} | 拥挤度分位：{sec.get('crowding_percentile_3y', 0):.0f}% | "
            f"MA20宽度：{sec.get('ma20_breadth_pct', 0):.1f}% | 综合得分：{sec.get('score', 0)}"
        )

    for stk in out.get("stock_diagnostics") or []:
        sym = stk.get("symbol", "")
        stk["name"] = ASSET_NAMES_ZH.get(sym, stk.get("name", sym))
        res_en = stk.get("resonance_state", "")
        stk["resonance_state"] = RESONANCE_ZH.get(res_en, res_en)
        stk["verdict"] = (
            f"{stk['resonance_state']}：相对所属板块20日超额 {stk.get('alpha_vs_sector_20d_pct', 0):+.1f}%，"
            f"右偏RSRS {stk.get('right_skewed_rsrs', 0):+.2f}，2倍ATR风控止损参考位 {stk.get('stop_loss_2atr', 0):.2f}。"
        )

    return out
