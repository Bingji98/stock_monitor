"""Single-source-of-truth Bilingual Indicator & Methodology Catalog (`stock_monitor.catalog`)."""

from __future__ import annotations

from typing import Any

from stock_monitor.catalog.entries_learning import ENTRIES_LEARNING
from stock_monitor.catalog.entries_m1 import ENTRIES_M1
from stock_monitor.catalog.entries_m2 import ENTRIES_M2
from stock_monitor.catalog.entries_m3 import ENTRIES_M3
from stock_monitor.catalog.entries_m4 import ENTRIES_M4
from stock_monitor.catalog.entries_m5_m6 import ENTRIES_M5_M6
from stock_monitor.catalog.schema import (
    BiText,
    IndicatorDocSpec,
    ModuleDocSpec,
    PolarityKind,
    SignalPlaybook,
    build_template_params,
)
from stock_monitor.config import AppConfig

INDICATORS_CATALOG: tuple[IndicatorDocSpec, ...] = (
    ENTRIES_M1 + ENTRIES_M2 + ENTRIES_M3 + ENTRIES_M4 + ENTRIES_M5_M6 + ENTRIES_LEARNING
)
INDICATORS_BY_ID: dict[str, IndicatorDocSpec] = {item.indicator_id: item for item in INDICATORS_CATALOG}

MODULES_CATALOG: tuple[ModuleDocSpec, ...] = (
    ModuleDocSpec(
        module_id="broad_market",
        order=1,
        title=BiText(
            zh="模块一：大盘总量内部结构与估值赔率锚（12项）",
            en="Module 1: Broad Market Internals & Valuation Odds (12 Indicators)",
        ),
        summary=BiText(
            zh="回答“当前全市场整体水位是便宜还是昂贵、多数股票在真涨还是假涨、微观流动性与存量两融杠杆有无挤兑风险”。",
            en="Evaluates broad equity valuation odds (ERP), true equal-weighted participation breadth, microstructural liquidity, and T+1 stock-level margin fragility.",
        ),
        scoring_formula=BiText(
            zh="综合得分 = 加权合成(ERP与PE赔率 ×2.2 + 均线宽度 ×1.5 + 修正TRIN逆向 ×1.3 + 麦克连动量 ×1.0 + 换手流动性 ×1.1 + 集中度逆向 ×1.0 + 两融流量 ×0.9 + 两融存量占比 ×0.9 + 华泰牛熊逆向 ×1.2 + ZBT冲量 ×1.0)",
            en="Weighted 0–100 synthesis across ERP/PE (2.2), MA Breadth (1.5), Inverse TRIN (1.3), Bull-Bear Ratio (1.2), Turnover/Amihud (1.1), Concentration (1.0), McClellan (1.0), ZBT (1.0), and Margin Flow/Stock (0.9 each).",
        ),
    ),
    ModuleDocSpec(
        module_id="smart_money",
        order=2,
        title=BiText(
            zh="模块二：期权与期货聪明钱雷达（10项：4项期权 + 3项期指 + 3项跨资产/离岸）",
            en="Module 2: Options & Futures Smart Money Radar (10 Indicators: 4 Options + 3 Futures + 3 Macro)",
        ),
        summary=BiText(
            zh="以期权波动率曲面（IO/MO 隐波、持仓/成交 PCR、25D 偏度、波动率风险溢价 VRP、大小盘隐波剪刀差）为核心，配合精简期指基差/期限斜率/持仓席位共振及股债双杀与离岸汇率锚，全方位捕捉衍生品聪明钱先行信号。",
            en="Centers on a 4-pillar institutional Options suite (CSI 300 IO & CSI 1000 MO surfaces, IV-RV20 Volatility Risk Premium, and MO-IO surface divergence), paired with streamlined CFFEX basis/slope/OI-seat resonance and Stock-Bond / Offshore guards.",
        ),
        scoring_formula=BiText(
            zh="综合得分 = 加权合成(股债防双杀 M2.16 ×2.0 + 期权VRP赔率 M2.14 ×1.4 + 分红修正基差 M2.09 ×1.3 + 期指持仓席位共振 M2.11 ×1.3 + 沪深300期权 M2.12 ×1.2 + 中证1000期权 M2.13 ×1.2 + 大小盘期权剪刀差 M2.15 ×1.0 + 离岸先行 M2.17 ×1.0 + 期指跨期斜率 M2.10 ×0.8 + 中美利差 M2.18 ×0.8)",
            en="Weighted 0–100 synthesis led by the 4-card Options Suite (M2.14 VRP ×1.4, M2.12 IO ×1.2, M2.13 MO ×1.2, M2.15 MO-IO ×1.0; total 4.8) alongside Stock-Bond Guard M2.16 (2.0), Futures Basis M2.09 (1.3), OI-Seat Resonance M2.11 (1.3), Offshore M2.17 (1.0), Term Slope M2.10 (0.8) & CN-US Spread M2.18 (0.8).",
        ),
    ),
    ModuleDocSpec(
        module_id="tech_offense",
        order=3,
        title=BiText(
            zh="模块三：双层泛科技与七大赛道进攻雷达 —— 官方宽基 × 7赛道轮动（9项）",
            en="Module 3: Dual-Layer Broad Tech & 7-Track Offense Radar (9 Indicators)",
        ),
        summary=BiText(
            zh="采用「顶层官方宽基无幸存者偏差基准（000993信息 45% + 000994通信 20% + 399808新能源 20% + 513180恒科ETF 15%）× 中层七大零重叠赛道（算力基建/国产替代/半导体/AI软件/具身机器人智驾/新能源硬科技/港股恒科，单票权重上限15%）」双层架构：一面用右偏 RSRS、LLT 与 JdK RRG 捕捉领涨主线，一面保留 TMT 38.5% 拥挤红灯与 60 股融资背离防高位踩踏。",
            en="Dual-layer architecture pairing survivorship-bias-free Official Broad Tech Indices (000993 InfoTech 45% + 000994 Comm 20% + 399808 New Energy 20% + 513180 HK Tech ETF 15%) with 7 zero-overlap rotation tracks (60 A-shares w/ 15% single-stock cap + HK Tech ETF), enforcing TMT >{tmt_crowding_red_pct}% crowding and margin-divergence guards.",
        ),
        scoring_formula=BiText(
            zh="综合得分 = 加权合成(TMT非线性拥挤度 ×2.2 + 七大赛道综合分 ×2.2 + 泛科技超额RS ×1.4 + 右偏RSRS与LLT ×1.4 + 60股科技融资拥挤度 ×1.1 + 量价相关性 ×0.9 + 全球SOX/NDX映射 ×0.8)",
            en="Weighted 0–100 synthesis led by Non-Linear TMT Crowding (2.2) and 7-Track Composite (2.2), plus Broad Tech Excess RS (1.4), Right-Skewed RSRS/LLT (1.4), 60-Stock Margin Crowding (1.1), VPC (0.9) & SOX/NDX (0.8).",
        ),
    ),
    ModuleDocSpec(
        module_id="dividend_defense",
        order=4,
        title=BiText(
            zh="模块四：红利低波防守雷达与 5 条进退决策清单（8项指标 + 5条规则）",
            en="Module 4: Dividend Low-Vol Defense & 5-Rule Entry/Exit Checklist (8 Indicators + 5 Rules)",
        ),
        summary=BiText(
            zh="聚焦哑铃防守端压舱石：锚定股息减国债双利差与黄金坑回撤低吸，同时严防抱团放量缩圈与煤炭原油周期价值陷阱。",
            en="Governs the defensive Barbell anchor via yield spreads over 10Y/30Y bonds, Golden Pit dip-buying, crowded-huddling exits, and coal/crude value-trap guards.",
        ),
        scoring_formula=BiText(
            zh="综合得分 = 加权合成(股息国债利差 ×2.5 + 红利成交占比非线性分 ×2.0 + 波动率逆向分 ×1.2 + 周期商品排雷 ×1.5 + 季节性与回撤黄金坑加成)，若触发出场规则4/5则强制封顶预警。",
            en="Weighted 0–100 synthesis anchored on Sovereign Yield Spread (2.5), Non-Linear Turnover Crowding (2.0), Commodity Trap Guard (1.5), and Inverse Volatility (1.2), capped when exit rules fire.",
        ),
    ),
    ModuleDocSpec(
        module_id="barbell",
        order=5,
        title=BiText(
            zh="模块五：科技-红利剪刀差、波动率对比与总控状态判定（5项）",
            en="Module 5: Tech-Dividend Scissors, Volatility Ratio & Master Regime State (5 Indicators)",
        ),
        summary=BiText(
            zh="把硬科技与红利放在同一标尺对比：监控超额剪刀差极值回归、核算含相关性 Σ 的 1:1 欧拉方差贡献占比，并输出五类客观市场状态与风控触发结果。",
            en="Compares Tech vs Dividend side-by-side: tracks mean-reverting return/crowding scissors, 1:1 Euler covariance variance share, and 5 objective regime states.",
        ),
        scoring_formula=BiText(
            zh="总控按五层客观触发优先级判定：【系统性风险触发态】→【双端拥挤预警态】→【红利相对占优态】→【硬科技相对占优态】→【多空均衡震荡态】。",
            en="5-state trigger hierarchy: Systemic Stress → Dual-Overheat Warning → Dividend Relative Lead → Hard Tech Relative Lead → Neutral Equilibrium.",
        ),
    ),
    ModuleDocSpec(
        module_id="custom_universe",
        order=6,
        title=BiText(
            zh="模块六：自定义板块 RRG 合成引擎与自选股三级共振（2项核心模型）",
            en="Module 6: Extensible Sector RRG Synthesizer & Stock 3-Level Resonance (2 Pipeline Models)",
        ),
        summary=BiText(
            zh="支持零改代码动态扩展任意行业篮子与自选个股，自动完成流通市值加权合成、JdK RRG 四象限映射与 2倍ATR 动态止损计算。",
            en="Zero-code extensibility pipelines for custom thematic sector baskets (JdK RRG synthesis) and individual watchlist stocks (Macro×Sector×Stock + 2×ATR stop).",
        ),
        scoring_formula=BiText(
            zh="板块得分由 RRG 象限、右偏 RSRS、内部 MA20 宽度与非线性拥挤度合成；个股诊断由大盘否决门、父板块超额 Alpha 与 2×ATR 吊灯止损联合输出。",
            en="Sector score synthesizes RRG quadrant, Right-Skewed RSRS, MA20 breadth & crowding; Stock pipeline enforces Macro gate × Sector Alpha × 2×ATR trailing stop.",
        ),
    ),
)

METHODOLOGY_PILLARS: tuple[dict[str, BiText], ...] = (
    {
        "id": "causal_pct",
        "title": BiText(
            zh="① {percentile_lookback}日（约3年）严格因果滚动标准化",
            en="1. Causal {percentile_lookback}-Session (~3Y) Rolling Normalization",
        ),
        "body": BiText(
            zh="所有分位数（Percentile）与标准分（Z-Score）在任意历史日期 t 仅使用 [t-{percentile_lookback}, t] 的已发生样本并经 5×MAD 极值缩尾处理，100% 杜绝全样本前视偏差（Look-ahead Bias）。",
            en="Every percentile and Z-score at date t uses strictly historical [t-{percentile_lookback}, t] observations with 5×MAD winsorization—zero look-ahead bias.",
        ),
    },
    {
        "id": "utc_alignment",
        "title": BiText(
            zh="② 跨市场与 T+1 数据严格 UTC 时间戳因果对齐",
            en="2. Strict UTC Timestamp Causal Alignment Across Global Markets",
        ),
        "body": BiText(
            zh="美股费城半导体（SOX）、美债10Y收益率及 T+1 披露的两融数据均按真实发布时间戳对齐至 A 股 15:00 收盘截面，绝不将隔夜才发生的美股行情错误归入当日白天。",
            en="US SOX, US10Y yields, and T+1 margin disclosures are aligned by exact UTC publication timestamps prior to 15:00 CST close—preventing overnight data leakage.",
        ),
    },
    {
        "id": "polarity_scoring",
        "title": BiText(
            zh="③ 五维指标极性分类与非线性拥挤度熔断",
            en="3. Five-Class Indicator Polarity & Non-Linear Crowding Circuit Breakers",
        ),
        "body": BiText(
            zh="不同指标方向含义截然不同：本系统明确区分【顺势动量型】、【逆向赔率型】、【风险反向型】、【拥挤舒适区型（低位逆向潜伏+中位顺势持有+高位红灯熔断）】与【风格罗盘型】。",
            en="Indicators are explicitly typed into Momentum-Up, Contrarian-Value, Inverse-Risk, Sweet-Spot Crowding (rewarding ice-bottoms & healthy trends while penalizing >90th pct mania), and Regime Compass.",
        ),
    },
)

POLARITY_META: dict[PolarityKind, BiText] = {
    "momentum_up": BiText(zh="顺势动量型（越高越强）", en="Momentum / Trend (Higher = Stronger)"),
    "contrarian_value": BiText(zh="逆向赔率型（越高越便宜/见底）", en="Contrarian Value / Washout (Higher = Better Odds)"),
    "inverse_risk": BiText(zh="风险反向型（越低越安全，飙升预警）", en="Inverse Risk Gauge (Lower = Safer, Spike = Warning)"),
    "sweet_spot": BiText(zh="双向极值/舒适区型（适中最佳，过热熔断/冰点抄底）", en="Sweet-Spot / Crowding Band (Moderate Ideal, Extremes Mean-Revert)"),
    "regime_compass": BiText(zh="风格与状态罗盘（决定仓位倾斜方向）", en="Style & Regime Compass (Guides Tilt Direction)"),
}


def get_indicator_names_zh(cfg: AppConfig | None = None) -> dict[str, str]:
    """Return `{indicator_id: zh_name}` map for core indicators so `i18n.py` stays DRY."""
    params = build_template_params(cfg) if cfg is not None else {}
    out: dict[str, str] = {}
    for spec in INDICATORS_CATALOG:
        if spec.category == "core_indicator":
            out[spec.indicator_id] = spec.name.render("zh", params)
    return out


def _extract_live_map(snapshot_dict: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    if not snapshot_dict:
        return {}
    live_map: dict[str, dict[str, Any]] = {}
    for mod in (snapshot_dict.get("modules") or {}).values():
        for r in mod.get("readings") or []:
            iid = r.get("indicator_id")
            if iid:
                ex_r = r.get("extra") if isinstance(r.get("extra"), dict) else {}
                live_map[iid] = {
                    "raw_value": r.get("raw_value"),
                    "unit": r.get("unit", ""),
                    "percentile_3y": r.get("percentile_3y"),
                    "signal": r.get("signal", "neutral_hold"),
                    "signal_short": ex_r.get("signal_short"),
                    "signal_text": ex_r.get("signal_text"),
                    "delta_5d": r.get("delta_5d"),
                    "delta_20d": r.get("delta_20d"),
                }
        for chk in mod.get("checklist") or []:
            rid = chk.get("rule_id")
            if rid:
                trig = bool(chk.get("triggered"))
                direction = chk.get("direction", "entry")
                sig = (
                    ("bullish_entry" if direction == "entry" else "bearish_exit")
                    if trig
                    else "neutral_hold"
                )
                live_map[rid] = {
                    "raw_value": 1.0 if trig else 0.0,
                    "unit": "triggered" if trig else "inactive",
                    "percentile_3y": None,
                    "signal": sig,
                    "triggered": trig,
                    "direction": direction,
                }
    secs = snapshot_dict.get("sector_rankings") or []
    if secs:
        top_sec = secs[0]
        live_map["M6.A"] = {
            "raw_value": top_sec.get("score"),
            "unit": f"pts ({top_sec.get('name', '')})",
            "percentile_3y": top_sec.get("crowding_percentile_3y"),
            "signal": top_sec.get("signal", "neutral_hold"),
        }
    stks = snapshot_dict.get("stock_diagnostics") or []
    if stks:
        top_stk = stks[0]
        live_map["M6.B"] = {
            "raw_value": top_stk.get("stop_loss_2atr"),
            "unit": f"stop ({top_stk.get('name', '')})",
            "percentile_3y": None,
            "signal": top_stk.get("signal", "neutral_hold"),
        }
    return live_map


def render_catalog(
    cfg: AppConfig,
    lang: str = "zh",
    snapshot_dict: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render full localized catalog payload with interpolated YAML parameters and optional live readings."""
    lang_norm = "zh" if str(lang).lower().startswith("zh") else "en"
    params = build_template_params(cfg)
    live_map = _extract_live_map(snapshot_dict)

    return {
        "lang": lang_norm,
        "as_of_date": snapshot_dict.get("as_of_date") if snapshot_dict else None,
        "total_items": len(INDICATORS_CATALOG),
        "core_indicator_count": sum(1 for x in INDICATORS_CATALOG if x.category == "core_indicator"),
        "polarities": {k: v.render(lang_norm, params) for k, v in POLARITY_META.items()},
        "methodology": [
            {
                "id": p["id"],
                "title": p["title"].render(lang_norm, params),
                "body": p["body"].render(lang_norm, params),
            }
            for p in METHODOLOGY_PILLARS
        ],
        "modules": [m.render(lang_norm, params) for m in MODULES_CATALOG],
        "indicators": [
            item.render(lang_norm, params, live_reading=live_map.get(item.indicator_id))
            for item in INDICATORS_CATALOG
        ],
    }


__all__ = [
    "BiText",
    "INDICATORS_BY_ID",
    "INDICATORS_CATALOG",
    "METHODOLOGY_PILLARS",
    "MODULES_CATALOG",
    "IndicatorDocSpec",
    "ModuleDocSpec",
    "POLARITY_META",
    "PolarityKind",
    "SignalPlaybook",
    "build_template_params",
    "get_indicator_names_zh",
    "render_catalog",
]
