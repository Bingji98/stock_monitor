"""Domain-accurate per-indicator and per-trace bilingual signal labels.

Single source of truth mapping `(indicator_id, trace_key, signal_state)` to
concise card-header badges (`short_zh` / `short_en`) and descriptive curve/card
readout labels (`text_zh` / `text_en`). Eliminates global one-size-fits-all
mislabeling such as rendering commodity breakdowns, liquidity drains, or bond
bulls as "overheat".
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SignalLabelPair:
    """Bilingual short pill label and descriptive semantic readout label."""

    short_zh: str
    text_zh: str
    short_en: str
    text_en: str


def _lbl(sz: str, tz: str, se: str, te: str) -> SignalLabelPair:
    return SignalLabelPair(short_zh=sz, text_zh=tz, short_en=se, text_en=te)


def _pack(
    bull: tuple[str, str, str, str],
    neut: tuple[str, str, str, str],
    warn: tuple[str, str, str, str],
    bear: tuple[str, str, str, str],
) -> dict[str, SignalLabelPair]:
    return {
        "bullish_entry": _lbl(*bull),
        "neutral_hold": _lbl(*neut),
        "warning": _lbl(*warn),
        "bearish_exit": _lbl(*bear),
    }


WARMUP_LABEL = _lbl("预热期", "历史样本预热中", "WARMUP", "Warmup")

DEFAULT_SIGNAL_LABELS: dict[str, SignalLabelPair] = _pack(
    ("偏多机会", "指标处于偏多机会区", "BULLISH", "Bullish / Favorable"),
    ("中性常态", "指标处于中性常态区", "NEUTRAL", "Neutral / Balanced"),
    ("风险预警", "指标触发局部结构预警", "WARNING", "Risk / Structural Warning"),
    ("风控防守", "指标触发高危风控区间", "RISK-OFF", "Risk-Off / Defensive"),
)


# ---------------------------------------------------------------------------
# All 49 Core Indicators — bespoke semantic labels across all 4 active states
# ---------------------------------------------------------------------------
INDICATOR_SIGNAL_LABELS: dict[str, dict[str, SignalLabelPair]] = {
    # --- Module 1: Broad Market Internals & Monetary Liquidity ---
    "M1.01": _pack(
        ("低估高赔率", "股债估值低估区（高赔率安全垫）", "CHEAP ERP", "Undervalued ERP (High Margin of Safety)"),
        ("估值均衡", "股债风险溢价处于中性区间", "FAIR ERP", "Balanced Equity-Bond Valuation"),
        ("估值偏贵", "股债性价比收窄预警", "RICH ERP", "Valuation Cushion Thinning"),
        ("估值透支", "股债性价比透支（安全垫过薄）", "EXPENSIVE", "ERP Compressed (Low Valuation Cushion)"),
    ),
    "M1.02": _pack(
        ("恐慌出清", "恐慌抛压出清（左侧逆向区）", "WASHED OUT", "Panic Selling Exhausted (Contrarian)"),
        ("买卖均衡", "盘面买卖力道均衡", "BALANCED", "Balanced Buying/Selling Pressure"),
        ("买盘过热", "短期买盘过热透支（防回踩）", "OVERBOUGHT", "Short-Term Buying Stretched"),
        ("极度过热", "短线追涨极端过热风控", "EXTREME HEAT", "Extreme Short-Term Buying Euphoria"),
    ),
    "M1.03": _pack(
        ("宽度冰点", "全A均线宽度冰点（高赔率反弹区）", "BREADTH ICE", "All-A Breadth Washed Out (Ice Point)"),
        ("宽度中性", "全A均线宽度处于常态区间", "NEUTRAL", "All-A Breadth Neutral"),
        ("普涨过热", "全A普涨过热预警（易轮动休整）", "OVERHEATED", "Broad Rally Overheated (Rotation Risk)"),
        ("极端过热", "全A宽度极度拥挤风控", "EXTREME", "Extreme Broad Overextension"),
    ),
    "M1.04": _pack(
        ("宽度上冲", "麦克连宽度正向扩张（普涨推力）", "THRUST", "Positive Breadth Expansion Thrust"),
        ("动量中性", "全A宽度动量处于中性区间", "NEUTRAL", "Breadth Momentum Neutral"),
        ("宽度顶背离", "指数上涨但个股宽度背离走弱", "DIVERGENCE", "Bearish Breadth Divergence"),
        ("宽度破位", "全A宽度深度转弱风控", "BREAKDOWN", "Deep Breadth Deterioration"),
    ),
    "M1.05": _pack(
        ("新高扩张", "全A创60日新高广泛扩张（趋势强）", "NEW HIGHS", "Broad 60D New-High Expansion"),
        ("新高均衡", "全A新高与新低占比均衡", "BALANCED", "New Highs vs New Lows Balanced"),
        ("新低走弱", "全A新低蔓延走弱（趋势承压）", "NEW LOWS", "New Lows Expanding (Weak Breadth)"),
        ("新低破位", "全A新低加速蔓延（弱势风控）", "SELLOFF", "Accelerating New-Low Breakdown"),
    ),
    "M1.06": _pack(
        ("地量见底", "总流通换手进入地量区（卖盘枯竭）", "DRY FLOOR", "Dry-Volume Floor (Seller Exhaustion)"),
        ("换手健康", "全A换手与盘口流动性健康", "HEALTHY", "Healthy Turnover & Liquidity"),
        ("放量偏热", "全A换手率偏高预警（派发分歧）", "HIGH CHURN", "Elevated Turnover Churn Risk"),
        ("流动性冲击", "Amihud冲击飙升（盘口脆弱高危）", "ILLIQUIDITY", "Amihud Illiquidity Shock Risk"),
    ),
    "M1.07": _pack(
        ("筹码分散", "成交分布健康分散（普涨轮动）", "DISPERSED", "Healthy Dispersed Turnover"),
        ("分层均衡", "大中小盘成交分层均衡", "BALANCED", "Balanced Pareto Turnover Tiers"),
        ("抱团警戒", "头部抱团过密或全市场同跌警戒", "CROWDED", "Concentration / Herding Alert"),
        ("极致抱团", "筹码极致拥挤踩踏高危", "HERDING", "Extreme Crowding / Correlation Risk"),
    ),
    "M1.08": _pack(
        ("杠杆冰点", "融资买入占比低迷（杠杆出清）", "LEVERAGE ICE", "Margin Leverage Washed Out"),
        ("情绪中性", "两融与打板短线情绪常态", "NEUTRAL", "Neutral Retail & Margin Sentiment"),
        ("情绪偏热", "融资偏热或涨停炸板率偏高预警", "SENTIMENT HOT", "Margin Heat or High Broken-Limit Rate"),
        ("双高逃顶", "融资过热且炸板飙升（双高风控）", "EUPHORIA TOP", "Dual Margin Euphoria & Failed Breakouts"),
    ),
    "M1.09": _pack(
        ("放量顺畅", "低波放量顺畅吸收（牛市低阻力）", "LOW FRICTION", "Smooth Volume Absorbing Volatility"),
        ("量波常态", "华泰牛熊波动/换手比处于常态", "NEUTRAL", "Normal Vol-to-Turnover Ratio"),
        ("缩量高波", "缩量剧烈震荡（熊市恐慌摩擦）", "HIGH FRICTION", "High Volatility on Thin Turnover"),
        ("无量急跌", "极端缩量高波摩擦风控", "PANIC DRAG", "Extreme Thin-Volume Volatility Drag"),
    ),
    "M1.10": _pack(
        ("宽度冲量", "Zweig冲量触发或冰点超跌区", "ZBT THRUST", "Zweig Breadth Thrust / Oversold Setup"),
        ("冲量常态", "宽度冲量与累积指标常态", "NEUTRAL", "Breadth Thrust Normal"),
        ("动能走弱", "宽度累积动能转弱预警", "FADING", "Breadth Momentum Fading"),
        ("中线破位", "中线累积宽度深度破位", "WEAK MSI", "Medium-Term Breadth Breakdown"),
    ),
    "M1.11": _pack(
        ("存量出清", "融资存量占比低位（杠杆安全）", "DELEVERAGED", "Margin Balance Deleveraged"),
        ("杠杆适中", "全A融资存量占流通市值适中", "MODERATE", "Moderate Margin-to-Float Leverage"),
        ("杠杆拥挤", "全A融资存量偏高预警（杠杆拥挤）", "HIGH MARGIN", "Elevated Margin Balance Crowding"),
        ("杠杆去化", "高杠杆破位去化踩踏风控", "UNWIND RISK", "High-Leverage Unwind Risk"),
    ),
    "M1.12": _pack(
        ("良性量能", "温和放量上攻或缩量企稳区", "HEALTHY VOL", "Healthy Volume Expansion / Floor"),
        ("量能温和", "全A日总成交额处于温和常态", "NORMAL VOL", "Normal All-A Daily Turnover"),
        ("天量巨震", "天量换手偏热预警（谨防剧烈分歧）", "CLIMAX VOL", "Climax Volume Churn Alert"),
        ("天量滞涨", "天量滞涨见顶派发风控", "BLOW-OFF", "Climax Volume Blow-Off Risk"),
    ),
    "M1.13": _pack(
        ("小盘占优", "小盘成长显著跑赢大盘蓝筹", "SMALL-CAP LEAD", "Small-Cap Outperforming Large-Cap"),
        ("风格均衡", "大小盘市值风格相对均衡", "BALANCED", "Balanced Cap-Style Spectrum"),
        ("小盘走弱", "小盘显著跑输大盘（大盘防御占优）", "LARGE-CAP LEAD", "Small-Cap Lagging / Large-Cap Defensive"),
        ("微小盘踩踏", "微小盘流动性踩踏风控", "SMALL-CAP STRESS", "Severe Small-Cap Liquidation"),
    ),
    "M1.14": _pack(
        ("资金宽松", "DR007贴近政策锚（银行间宽松）", "AMPLE CASH", "Interbank Liquidity Ample"),
        ("利率平稳", "银行间利率走廊运行平稳", "STABLE", "Balanced Interbank Rate Corridor"),
        ("资金偏紧", "DR007明显高于政策利率（资金收紧）", "TIGHT CASH", "Interbank Funding Tightening"),
        ("资金紧张", "银行间流动性显著收紧风控", "CASH CRUNCH", "Severe Interbank Funding Stress"),
    ),
    "M1.15": _pack(
        ("持续净投放", "央行20日累计净投放（呵护资金面）", "NET INJECT", "PBOC 20D Net Liquidity Injection"),
        ("对冲平稳", "公开市场投放与回笼基本均衡", "BALANCED", "PBOC Open Market Flows Neutral"),
        ("持续净回笼", "央行20日累计净回笼（抽水警戒）", "NET DRAIN", "PBOC 20D Net Liquidity Drain"),
        ("显著收水", "央行公开市场大幅收紧流动性", "TIGHTENING", "Heavy PBOC Liquidity Withdrawal"),
    ),
    # --- Module 2: Options & Futures Smart Money ---
    "M2.09": _pack(
        ("期指升水", "期指年化升水轧空（机构看多）", "PREMIUM", "Futures Premium (Bullish Squeeze)"),
        ("基差温和", "四大期指年化基差处于温和区间", "NORMAL BASIS", "Normal Futures Annualized Basis"),
        ("深度贴水", "期指深度贴水警戒（对冲压制重）", "DEEP DISCOUNT", "Deep Futures Discount (Heavy Hedging)"),
        ("极端贴水", "期指极端贴水踩踏风控", "STRESS BASIS", "Extreme Futures Discount Stress"),
    ),
    "M2.10": _pack(
        ("远月改善", "远季贴水收敛或升水（中线改善）", "CONTANGO", "Far-Contract Term Structure Improving"),
        ("曲线平稳", "股指期货跨期期限结构平稳", "FLAT CURVE", "Balanced Futures Term Structure"),
        ("远月深贴水", "远季贴水显著走阔（中线承压）", "STEEP DISC", "Far-Quarter Discount Deepening"),
        ("曲线坍塌", "跨期结构极端倒挂坍塌", "CURVE STRESS", "Severe Term-Structure Inversion"),
    ),
    "M2.11": _pack(
        ("共振看多", "空头回补或多头增仓（量价共振）", "BULL OI", "Short Covering / Bullish Long Build"),
        ("持仓均衡", "期指持仓与多空席位均衡", "BALANCED", "Balanced Futures OI & Positioning"),
        ("投机偏热", "期指日内成交/持仓比偏高预警", "HIGH CHURN", "Elevated Intraday Speculative Churn"),
        ("增仓杀跌", "空头增仓杀跌（下跌未尽风控）", "SHORT BUILD", "Panic Short Build (Selloff Unfinished)"),
    ),
    "M2.12": _pack(
        ("恐慌见底", "300期权认沽恐慌达极值（逆向机会）", "FEAR FLOOR", "IO Put-Protection Climax (Contrarian)"),
        ("期权平稳", "沪深300期权隐波与偏度平稳", "CALM IV", "CSI 300 Option Surface Calm"),
        ("隐波/偏度警", "300期权隐波抬升或看涨FOMO偏热", "IV / FOMO", "IO Implied Vol Elevated or Call FOMO"),
        ("尾部高危", "300期权极端尾部避险风控", "TAIL RISK", "IO Extreme Tail-Risk Pricing"),
    ),
    "M2.13": _pack(
        ("小盘恐慌底", "1000期权认沽恐慌见底（逆向机会）", "FEAR FLOOR", "MO Put-Protection Climax (Contrarian)"),
        ("小盘期权稳", "中证1000期权隐波与偏度平稳", "CALM IV", "CSI 1000 Option Surface Calm"),
        ("小盘高波警", "1000期权隐波飙升或看涨过热", "HIGH IV", "MO Vol Turbulence or Call FOMO"),
        ("小盘尾部危", "1000期权极端尾部风险风控", "TAIL RISK", "MO Extreme Small-Cap Tail Stress"),
    ),
    "M2.14": _pack(
        ("高溢价缓冲", "期权VRP正溢价丰厚（恐慌定价充分）", "RICH VRP", "Positive VRP Cushion (Vol Overpriced)"),
        ("溢价中性", "期权隐波与实现波动差处于常态", "NEUTRAL VRP", "Balanced Volatility Risk Premium"),
        ("负VRP冲击", "实现波动反超隐波（现货剧震冲击）", "NEG VRP", "Negative VRP (Realized Vol Shock)"),
        ("波动失控", "极端负VRP黑天鹅波动失控", "VOL SHOCK", "Extreme Realized Volatility Breakout"),
    ),
    "M2.15": _pack(
        ("大小盘平稳", "大小盘隐波剪刀差健康（风格平稳）", "HEALTHY GAP", "Healthy Small-vs-Large IV Spread"),
        ("剪刀差常态", "大小盘期权波动与偏度均衡", "BALANCED", "Balanced Cross-Size Option Pricing"),
        ("小盘尾险警", "MO-IO隐波差过大（小盘尾部恐慌）", "SMALL-CAP IV", "MO-IO IV Spread Surging (Small-Cap Fear)"),
        ("风格撕裂", "大小盘期权波动率极端撕裂", "IV TEAR", "Extreme Small-vs-Large Vol Tear"),
    ),
    "M2.16": _pack(
        ("跷跷板健康", "股债负相关叠加陡峭曲线（宏观顺风）", "SEESAW OK", "Healthy Negative Stock-Bond Seesaw"),
        ("相关性常态", "股债40日相关性处于常态区间", "NORMAL CORR", "Normal Stock-Bond Correlation"),
        ("相关性转正", "股债相关性抬升警戒（避险失效前兆）", "CORR RISING", "Stock-Bond Correlation Turning Positive"),
        ("股债双杀", "股债同跌流动性冲击（退守短债现金）", "DOUBLE-KILL", "Systemic Stock-Bond Double-Kill"),
    ),
    "M2.17": _pack(
        ("离岸顺风", "A50与恒科5日共振走强（外盘顺风）", "OFFSHORE UP", "Offshore Anchors Rallying (Tailwind)"),
        ("离岸平稳", "离岸A50、恒科与汇率表现平稳", "NEUTRAL", "Offshore Preceding Anchors Calm"),
        ("离岸走弱", "离岸A50/恒科明显走弱（外盘拖累）", "OFFSHORE WEAK", "Offshore Anchors Dragging (Headwind)"),
        ("离岸急跌", "离岸市场全线急跌风控", "OFFSHORE DROP", "Severe Offshore Risk-Off Drop"),
    ),
    "M2.18": _pack(
        ("美债回落", "美债利率明显回落（贴现率顺风）", "US10Y EASING", "US 10Y Yield Easing (Valuation Tailwind)"),
        ("利差常态", "中美10年期国债利差波动平稳", "NEUTRAL", "Stable CN-US 10Y Yield Spread"),
        ("美债压制", "美债利率高位飙升（外资贴现承压）", "US10Y SURGE", "US 10Y Yield Surge (Discount Headwind)"),
        ("利率冲击", "海外利率极端飙升风控", "RATE SHOCK", "Global Discount-Rate Shock"),
    ),
    "M2.19": _pack(
        ("再通胀回暖", "铜金比站上均线且工业品走强（顺周期）", "REFLATION", "Macro Reflation (CU/AU & Commodities Up)"),
        ("周期震荡", "宏观增长与商品周期处于震荡区", "NEUTRAL", "Macro Growth Clock Neutral"),
        ("增长走弱", "铜金比破位且工业品走软（通缩警戒）", "SLOWDOWN", "Growth Slowdown / Deflation Warning"),
        ("衰退风险", "顺周期商品与铜金比深度走弱", "CONTRACTION", "Deep Macro Contraction Risk"),
    ),
    "M2.20": _pack(
        ("离岸宽松", "离岸人民币拆息低位（流动性充裕）", "CNH AMPLE", "Offshore CNH Liquidity Benign"),
        ("拆息平稳", "CNH HIBOR 各期限利率平稳", "NORMAL", "Normal Offshore CNH HIBOR"),
        ("离岸抽紧", "CNH HIBOR 飙升（离岸流动性抽紧）", "CNH SQUEEZE", "Offshore CNH Funding Squeeze Alert"),
        ("极端挤空", "离岸人民币拆息极端飙升风控", "SEVERE SQUEEZE", "Extreme Offshore CNH Liquidity Crunch"),
    ),
    # --- Module 3: Broad Tech & 7-Track Offense ---
    "M3.17": _pack(
        ("科技冰点", "TMT成交占比跌入冷清区（左侧低吸）", "TMT ICE", "TMT Turnover Washed Out (Cold Entry)"),
        ("成交健康", "TMT成交额占比处于健康常态", "HEALTHY", "Healthy TMT Turnover Share"),
        ("科技偏热", "TMT成交占比偏高预警（拥挤升温）", "TMT HEATING", "TMT Turnover Share Heating Up"),
        ("拥挤逃顶", "TMT成交极度拥挤（触发逃顶红线）", "CROWDED EXIT", "TMT Overcrowded Red Alert"),
    ),
    "M3.18": _pack(
        ("科技超跌底", "科技内部MA20宽度冰点（超跌反弹）", "OVERSOLD", "Tech Breadth Capitulated (Oversold)"),
        ("宽度健康", "科技全市场与赛道MA20宽度健康", "HEALTHY", "Healthy Tech Internal Breadth"),
        ("宽度背离", "科技内部宽度背离（龙头独舞/后排弱）", "NARROW LEAD", "Narrow Leadership / Breadth Divergence"),
        ("科技破位", "科技内部宽度全面破位风控", "BREADTH BREAK", "Broad Tech Breadth Breakdown"),
    ),
    "M3.19": _pack(
        ("超额主升", "科技相对沪深300处于多头主升趋势", "ALPHA UP", "Tech Relative Strength Uptrend"),
        ("超额震荡", "科技相对强弱围绕均线震荡", "NEUTRAL", "Tech Relative Strength Consolidating"),
        ("乖离过热", "科技短期乖离率过大（防追高回踩）", "STRETCHED", "Tech 20D BIAS Overextended"),
        ("超额破位", "科技相对强弱深度破位走弱", "ALPHA BREAK", "Tech Relative Strength Breakdown"),
    ),
    "M3.20": _pack(
        ("趋势看多", "右偏RSRS与LLT共振确认多头趋势", "TREND UP", "RSRS + LLT Bullish Trend Confirmed"),
        ("趋势震荡", "科技右侧动量处于震荡过渡区", "NEUTRAL", "Tech Trend Signals Consolidating"),
        ("动能转弱", "科技右侧趋势斜率转弱预警", "LOSING STEAM", "Tech Trend Momentum Weakening"),
        ("趋势转空", "RSRS与LLT共振破位（右侧风控）", "TREND DOWN", "RSRS + LLT Bearish Breakdown"),
    ),
    "M3.21": _pack(
        ("赛道主升", "领涨科技赛道处于Leading强势象限", "LEADING", "Top Tech Track in Leading Quadrant"),
        ("赛道轮动", "七大科技赛道处于震荡轮动期", "ROTATING", "Tech Tracks in Neutral Rotation"),
        ("动能衰减", "领涨赛道步入Weakening衰减象限", "WEAKENING", "Tech Track Momentum Weakening"),
        ("赛道滞后", "科技赛道集体落入Lagging弱势象限", "LAGGING", "Tech Tracks in Lagging Quadrant"),
    ),
    "M3.22": _pack(
        ("恐慌低吸", "科创期权认沽恐慌达极值（逆向区）", "FEAR FLOOR", "STAR50 Put Protection Climax"),
        ("期权平稳", "科创50期权隐波与偏度平稳", "CALM", "STAR50 Option Surface Calm"),
        ("看涨偏热", "科创认购偏度抬升（看涨杠杆升温）", "CALL HEAT", "STAR50 Call Skew Heating Up"),
        ("认购拥挤", "科创认购极度拥挤（过热见顶警示）", "CALL CROWDED", "STAR50 Call Crowding Extreme"),
    ),
    "M3.23": _pack(
        ("外盘领涨", "美股费城半导体强势领涨（景气映射）", "SOXX RALLY", "US Semis / SOXX Strong Tailwind"),
        ("外盘平稳", "全球科技产业链映射走势平稳", "NEUTRAL", "Global Tech Chain Neutral"),
        ("外盘走弱", "美股芯片链急跌拖累（海外映射承压）", "SOXX WEAK", "US Semis / Global Tech Chain Drag"),
        ("外盘重挫", "全球科技映射深度下挫风控", "GLOBAL DROP", "Severe Global Tech Selloff"),
    ),
    "M3.24": _pack(
        ("量价齐升", "科技20日量价正相关健康上攻", "HEALTHY VPC", "Healthy Tech Price-Volume Expansion"),
        ("量价常态", "科技量价相关性与赛道离散度常态", "NEUTRAL", "Normal Tech Volume-Price Structure"),
        ("量价背离", "科技缩量虚涨或放量高潮预警", "VPC ALERT", "Volume-Price Divergence or Climax"),
        ("放量滞涨", "科技放量滞涨派发风控", "DISTRIBUTION", "High-Volume Tech Distribution"),
    ),
    "M3.25": _pack(
        ("融资出清", "科技赛道融资杠杆回落至冰点区", "DELEVERAGED", "Tech Margin Leverage Washed Out"),
        ("融资温和", "科技六大赛道融资占比温和", "MODERATE", "Moderate Tech Margin Crowding"),
        ("融资拥挤", "科技赛道融资占比偏高预警", "MARGIN CROWD", "Tech Margin Crowding Alert"),
        ("价滞杠杆", "科技高位加杠杆滞涨（高危逃顶）", "STALL+MARGIN", "Tech Price Stall with Surging Margin"),
    ),
    # --- Module 4: Dividend Defense ---
    "M4.24": _pack(
        ("股息高赔率", "股息减国债利差厚实（高安全垫）", "RICH YIELD", "Wide Dividend-Bond Spread (Entry Anchor)"),
        ("利差中性", "红利股息率与国债利差均衡", "FAIR SPREAD", "Balanced Dividend-Bond Yield Spread"),
        ("利差收窄", "红利股息利差收窄预警（性价比降）", "THIN SPREAD", "Dividend-Bond Spread Narrowing"),
        ("性价比透支", "股息利差压缩至低位（安全垫薄）", "LOW SPREAD", "Dividend Spread Compressed (Exit Watch)"),
    ),
    "M4.25": _pack(
        ("冷清低吸", "红利成交冷清被忽视（逆向低吸区）", "COLD ENTRY", "Dividend Turnover Neglected (Entry)"),
        ("成交平稳", "中证红利成交占比处于平稳常态", "CALM", "Calm Dividend Turnover Share"),
        ("抱团升温", "红利成交占比抬升预警（拥挤升温）", "HEATING", "Dividend Turnover Crowding Rising"),
        ("拥挤逃顶", "红利极致抱团（触发成交拥挤红线）", "CROWDED EXIT", "Dividend Overcrowded Exit Alert"),
    ),
    "M4.26": _pack(
        ("低波超卖", "红利低波回踩超卖区（稳健低吸）", "OVERSOLD", "Low-Vol Dividend Oversold Dip"),
        ("低波平稳", "红利20日波动率与RSI运行平稳", "LOW VOL", "Calm Low-Vol Dividend Regime"),
        ("高波/顶背离", "红利波动放大或RSI顶背离（防震荡）", "VOL/RSI WARN", "Dividend Vol Spike or RSI Divergence"),
        ("波动失控", "红利波动率失控（低波属性失效）", "VOL BREAK", "Dividend Low-Vol Regime Broken"),
    ),
    "M4.27": _pack(
        ("广度扩散", "红利内部普涨扩散（结构健康）", "BROAD UP", "Broad Dividend Internal Participation"),
        ("广度健康", "红利内部MA20宽度与风格均衡", "HEALTHY", "Healthy Dividend Internal Breadth"),
        ("抱团缩圈", "红利内部宽度收窄（仅剩防御股硬撑）", "SHRINKAGE", "Dividend Huddling Shrinkage Alert"),
        ("内部瓦解", "红利内部宽度深度破位瓦解", "BREAKDOWN", "Severe Dividend Breadth Breakdown"),
    ),
    "M4.28": _pack(
        ("煤油稳健", "煤油商品趋势稳健（支撑周期分红）", "HEALTHY", "Commodities Healthy (Payout Supported)"),
        ("煤油平稳", "煤油期货位于破位阈值上方（分红稳）", "STABLE", "Commodities Above Breakdown Threshold"),
        ("破位警戒", "单品种煤油破位警戒（资源分红承压）", "BREAKDOWN", "Single Commodity Breakdown (Payout Risk)"),
        ("多品破位", "多品种煤油共振破位（价值陷阱排雷）", "VALUE TRAP", "Multi-Commodity Value-Trap Alert"),
    ),
    "M4.29": _pack(
        ("优选港股息", "AH溢价高位（港股高息折价优势大）", "PREFER HK", "High AH Premium (Favor HK Dividend)"),
        ("AH均衡", "AH股红利估值溢价处于均衡区间", "BALANCED", "Balanced A/H Dividend Valuation Gap"),
        ("优选A股息", "AH溢价压缩至低位（A股红利更优）", "PREFER A-SHR", "Compressed AH Premium (Favor A-Share)"),
        ("溢价倒挂", "AH溢价极端偏离风控", "EXTREME AH", "Extreme AH Premium Inversion"),
    ),
    "M4.30": _pack(
        ("抢权旺季", "11-4月分红抢权旺季（日历顺风）", "ACCUM SEASON", "Dividend Pre-Ex Accumulation Season"),
        ("日历中性", "处于常规过渡期（无显著日历效应）", "NEUTRAL", "Neutral Calendar Seasonality Window"),
        ("除权淡季", "5-7月集中除权填权期（短期承压）", "EX-DIV DRAG", "Concentrated Ex-Dividend Season Drag"),
        ("除权抛压", "集中除权抛压高发窗口", "HEAVY EX-DIV", "Peak Ex-Dividend Selling Pressure"),
    ),
    "M4.31": _pack(
        ("黄金坑低吸", "红利回撤到位且估值佳（黄金坑机会）", "GOLDEN PIT", "Dividend Golden-Pit Drawdown Entry"),
        ("回撤温和", "红利距250日高点回撤温和可控", "MILD DD", "Mild Dividend Drawdown Regime"),
        ("深幅回撤", "红利回撤超15%警戒（防基本面恶化）", "DEEP DD", "Deep Drawdown >15% (Fundamental Watch)"),
        ("趋势破位", "红利深度回撤且护城河失效", "TREND BREAK", "Severe Dividend Drawdown Breakdown"),
    ),
    # --- Module 5: Barbell Scissors & Master Cockpit ---
    "M5.31": _pack(
        ("偏向切科技", "科技显著落后红利（逆向切科技窗口）", "TILT TECH", "Tech Deeply Lagged (Rebalance to Tech)"),
        ("剪刀差均衡", "科技与红利相对收益剪刀差均衡", "BALANCED", "Balanced Tech-Dividend Return Scissors"),
        ("偏向切红利", "科技极度领先红利（防均值回归切红利）", "TILT DIV", "Tech Overextended vs Div (Rotate to Div)"),
        ("超额见顶", "科技相对红利超额极致见顶", "EXTREME GAP", "Extreme Tech-vs-Div Spread Peak"),
    ),
    "M5.32": _pack(
        ("天平偏科技", "科技冷红利热（拥挤度天平偏切科技）", "TILT TECH", "Tech Cold vs Div Hot (Tilt Tech)"),
        ("天平均衡", "科技与红利成交额拥挤度天平均衡", "BALANCED", "Balanced Tech-Dividend Crowding Ratio"),
        ("天平偏红利", "科技热红利冷（拥挤度天平偏切红利）", "TILT DIV", "Tech Hot vs Div Cold (Tilt Dividend)"),
        ("拥挤极致", "科技相对红利拥挤度比值极端", "EXTREME RATIO", "Extreme Tech-to-Div Crowding Ratio"),
    ),
    "M5.33": _pack(
        ("偏科技进攻", "期指双层投票偏科技进攻（无压力门控）", "GROWTH VOTE", "Futures Compass: Growth / Tech Tilt"),
        ("风格均衡", "期指风格均衡或常规红利防守态", "BALANCED/DEF", "Futures Compass: Balanced / Dividend"),
        ("对冲承压", "全市场期指深贴水（门控拦截盲目进攻）", "HEDGE STRESS", "Systemic Hedge Stress (Attack Vetoed)"),
        ("系统性避险", "衍生品全面避险防守状态", "RISK-OFF", "Systemic Derivatives Risk-Off"),
    ),
    "M5.34": _pack(
        ("总控顺风", "三维总控综合高分（进攻顺风环境）", "RISK-ON", "Master Cockpit High Score (Offense)"),
        ("哑铃均衡", "三维总控中性均衡（标准哑铃持有）", "BALANCED", "Master Cockpit Balanced Barbell"),
        ("总控承压", "三维总控综合偏弱（提高防御比重）", "CAUTIOUS", "Master Cockpit Cautious (Raise Defense)"),
        ("总控防御", "三维总控高危预警（全面降仓防御）", "DEFENSIVE", "Master Cockpit Defensive Risk-Off"),
    ),
    "M5.35": _pack(
        ("方差均衡", "科技与红利风险方差配比均衡", "BALANCED VAR", "Balanced Tech-Dividend Variance Share"),
        ("方差常态", "1:1等资金科技方差占比处于常态", "NORMAL VAR", "Normal 1:1 Tech Variance Share"),
        ("方差主导", "科技方差占比≥82%（风险高度集中）", "TECH RISK HIGH", "Tech Variance Dominance (>=82% Share)"),
        ("波动失衡", "科技风险贡献极端失衡风控", "EXTREME VAR", "Extreme Tech Variance Imbalance"),
    ),
}


# ---------------------------------------------------------------------------
# Sub-series Trace Overrides (where a sub-curve's semantics differ from card)
# ---------------------------------------------------------------------------
TRACE_SIGNAL_LABELS: dict[tuple[str, str], dict[str, SignalLabelPair]] = {
    ("M1.01", "pe"): _pack(
        ("估值低位", "全A市盈率处于历史低估区", "LOW PE", "All-A PE in Historical Low Zone"),
        ("估值适中", "全A市盈率处于中性区间", "FAIR PE", "All-A PE Neutral"),
        ("估值偏贵", "全A市盈率偏高预警", "RICH PE", "All-A PE Elevated"),
        ("估值泡沫", "全A市盈率处于高估风险区", "HIGH PE", "All-A PE Overvalued"),
    ),
    ("M1.01", "cn10y"): _pack(
        ("低利率顺风", "10Y国债利率低位（支撑股票估值）", "LOW YIELD", "Low CN10Y Yield (Valuation Support)"),
        ("利率常态", "10Y国债收益率运行平稳", "NEUTRAL", "CN10Y Yield Neutral"),
        ("利率压制", "10Y国债利率偏高（估值承压）", "HIGH YIELD", "Elevated CN10Y Yield Headwind"),
        ("利率冲击", "无风险利率大幅上行压制", "RATE SPIKE", "CN10Y Yield Spike Pressure"),
    ),
    ("M1.02", "trin1"): _pack(
        ("单日恐慌底", "单日TRIN极高（恐慌抛售出清）", "PANIC DAY", "Single-Day Panic Selling Climax"),
        ("单日均衡", "单日TRIN量价力道均衡", "NEUTRAL", "Daily TRIN Balanced"),
        ("单日买盘热", "单日TRIN偏低（追涨买盘过热）", "HOT BUYING", "Single-Day Buying Overheated"),
        ("单日极热", "单日买盘极端透支", "EUPHORIA", "Extreme Daily Buying Stretch"),
    ),
    ("M1.05", "nh250"): _pack(
        ("长周期走强", "250日新高广泛扩张（中长期多头）", "250D HIGHS", "250D New Highs Expanding"),
        ("长周期均衡", "250日新高与新低占比均衡", "NEUTRAL", "250D NH-NL Balanced"),
        ("长周期走弱", "250日新低蔓延（中长期趋势走弱）", "250D LOWS", "250D New Lows Expanding (Weak Trend)"),
        ("长周期破位", "250日新低深度破位", "250D BREAK", "250D New-Low Breakdown"),
    ),
    ("M1.06", "illiq"): _pack(
        ("盘口充裕", "Amihud非流动性低位（承接顺畅）", "DEEP BOOK", "Low Amihud Illiquidity (Deep Book)"),
        ("流动性正常", "Amihud非流动性处于正常区间", "NORMAL", "Normal Order-Book Depth"),
        ("流动性趋紧", "Amihud冲击成本抬升（流动性偏紧）", "THIN BOOK", "Amihud Illiquidity Rising (Thin Book)"),
        ("流动性枯竭", "Amihud冲击飙升（盘口脆弱高危）", "ILLIQUID", "Severe Order-Book Illiquidity Shock"),
    ),
    ("M1.07", "corr"): _pack(
        ("分化健康", "个股相关性低（结构阿尔法健康）", "LOW CORR", "Low Pairwise Corr (Healthy Alpha)"),
        ("相关性常态", "个股40日相关性处于常态", "NEUTRAL", "Normal Pairwise Correlation"),
        ("同涨同跌警", "个股相关性飙升（系统性同跌风险）", "HIGH CORR", "High Stock Correlation (Herding Risk)"),
        ("系统性共振", "全市场极端齐涨齐跌风险", "EXTREME CORR", "Extreme Market-Wide Herding"),
    ),
    ("M1.07", "mid10_50"): _pack(
        ("中盘活跃", "中腰部10%-50%成交占比活跃健康", "MID ACTIVE", "Mid-Tier Turnover Active"),
        ("中盘平稳", "中腰部成交占比平稳", "NEUTRAL", "Mid-Tier Turnover Normal"),
        ("中盘失血", "中腰部成交占比萎缩（失血警戒）", "MID DRAIN", "Mid-Tier Turnover Draining"),
        ("中盘枯竭", "中腰部流动性严重失血", "MID DRY", "Severe Mid-Tier Liquidity Drain"),
    ),
    ("M1.07", "bottom50"): _pack(
        ("尾部普涨", "后50%尾部个股成交活跃（普涨）", "BROAD TAIL", "Bottom-50% Turnover Active"),
        ("尾部常态", "后50%尾部成交占比常态", "NEUTRAL", "Bottom-50% Turnover Normal"),
        ("尾部失血", "后50%个股边缘化失血（微盘流动性弱）", "TAIL DRAIN", "Bottom-50% Liquidity Draining"),
        ("尾部枯竭", "后50%微盘流动性枯竭高危", "TAIL DRY", "Bottom-50% Liquidity Exhaustion"),
    ),
    ("M1.08", "broad_etf_flow"): _pack(
        ("ETF净申购", "宽基ETF大幅净申购（长线资金入场）", "ETF INFLOW", "Strong Broad-ETF Net Inflow"),
        ("ETF平稳", "宽基ETF申赎流向平稳", "NEUTRAL", "Broad-ETF Flows Balanced"),
        ("ETF净赎回", "宽基ETF明显净赎回（资金撤离警戒）", "ETF OUTFLOW", "Broad-ETF Net Outflow Alert"),
        ("ETF大赎回", "宽基ETF持续大规模撤离", "HEAVY OUTFLOW", "Heavy Broad-ETF Redemptions"),
    ),
    ("M1.08", "broken_rate"): _pack(
        ("封板稳健", "涨停炸板率低（短线承接良好）", "STRONG LIMIT", "Low Broken-Limit Rate (Solid Tape)"),
        ("炸板常态", "涨停炸板率处于常规震荡区间", "NORMAL", "Normal Broken-Limit Rate"),
        ("炸板偏高", "涨停炸板率偏高（短线分歧/接力弱）", "HIGH BROKEN", "Elevated Broken-Limit Rate (Fragile)"),
        ("炸板踩踏", "涨停炸板率极端飙升（短线核按钮）", "LIMIT CRASH", "Extreme Broken-Limit Flush"),
    ),
    ("M1.10", "msi"): _pack(
        ("中线多头", "250日麦克连累积宽度处于多头区", "BULL MSI", "Medium-Term MSI Bullish"),
        ("中线震荡", "麦克连累积宽度处于中性区", "NEUTRAL", "MSI Neutral"),
        ("中线走弱", "麦克连累积宽度回落预警", "WEAK MSI", "MSI Weakening"),
        ("中线破位", "250日麦克连累积宽度破位防守", "MSI BREAK", "Medium-Term MSI Breakdown"),
    ),
    ("M1.11", "net5d"): _pack(
        ("去杠杆企稳", "5日融资净买出清（去杠杆企稳）", "DELEVERAGE", "5D Margin Outflow Washout"),
        ("融资流平稳", "5日融资净买额平稳", "NEUTRAL", "5D Margin Flow Neutral"),
        ("杠杆急涌", "5日融资加速净买入（短线过热）", "MARGIN SURGE", "5D Margin Buying Surge"),
        ("杠杆疯狂", "5日融资杠杆极端涌入", "LEVERAGE FOMO", "Extreme 5D Margin Inflow"),
    ),
    ("M1.15", "total_net"): _pack(
        ("当日大额投放", "央行当日公开市场大额净投放", "DAY INJECT", "Large Daily PBOC Net Injection"),
        ("当日平稳", "央行当日公开市场净额平稳", "DAY NEUTRAL", "Daily PBOC Net Flow Balanced"),
        ("当日大额回笼", "央行当日公开市场大额净回笼", "DAY DRAIN", "Large Daily PBOC Net Withdrawal"),
        ("当日强抽水", "央行当日大幅净回笼流动性", "HEAVY DRAIN", "Heavy Daily PBOC Liquidity Drain"),
    ),
    ("M1.15", "roll20_net"): _pack(
        ("20日净投放", "央行20日累计净投放（资金呵护）", "20D INJECT", "20D Cumulative PBOC Net Injection"),
        ("20日均衡", "央行20日累计公开市场投放均衡", "20D NEUTRAL", "20D Cumulative PBOC Flows Neutral"),
        ("20日净回笼", "央行20日累计净回笼（持续抽水警戒）", "20D DRAIN", "20D Cumulative PBOC Net Drain"),
        ("20日强收水", "央行20日大幅净回笼流动性", "20D TIGHT", "Heavy 20D PBOC Liquidity Withdrawal"),
    ),
    ("M2.11", "nsr"): _pack(
        ("净空极值底", "前20席位净空比低位或回补见底", "SHORT COVER", "Top-20 Net Short Relief / Bottom"),
        ("席位均衡", "前20席位净空比处于常规区间", "NEUTRAL", "Top-20 Net Short Ratio Balanced"),
        ("净空加码", "前20席位净空比偏高（机构套保重）", "HEAVY SHORT", "Elevated Top-20 Net Short Ratio"),
        ("空头主导", "前20席位净空极端压制", "SHORT DOMIN", "Extreme Top-20 Net Short Dominance"),
    ),
    ("M2.11", "spec"): _pack(
        ("交投温和", "期指成交/持仓投机度低位温和", "CALM", "Calm Futures Turnover/OI"),
        ("投机常态", "期指成交/持仓比处于常态", "NEUTRAL", "Normal Futures Vol/OI"),
        ("投机过热", "日内成交/持仓比偏高（短线投机热）", "SPEC HEAT", "Elevated Intraday Speculative Vol/OI"),
        ("极度投机", "期指短线博弈极度过热", "SPEC MANIA", "Extreme Speculative Churn"),
    ),
    ("M2.14", "rv_300"): _pack(
        ("低波平稳", "沪深300实现波动率低位平稳", "LOW RV", "Low CSI 300 Realized Volatility"),
        ("波动常态", "沪深300实现波动率常态", "NORMAL RV", "Normal CSI 300 Realized Vol"),
        ("高波震荡", "沪深300实际波动飙升（现货剧震）", "HIGH RV", "Elevated CSI 300 Realized Volatility"),
        ("剧烈动荡", "沪深300现货极端波动风险", "VOL SPIKE", "Extreme CSI 300 Volatility Spike"),
    ),
    ("M2.14", "rv_1000"): _pack(
        ("小盘低波", "中证1000实现波动率温和", "LOW RV", "Low CSI 1000 Realized Volatility"),
        ("小盘常态", "中证1000实现波动率常态", "NORMAL RV", "Normal CSI 1000 Realized Vol"),
        ("小盘剧震", "中证1000实际波动飙升（弹性剧震）", "HIGH RV", "Elevated CSI 1000 Realized Volatility"),
        ("小盘动荡", "中证1000现货极端波动风险", "VOL SPIKE", "Extreme CSI 1000 Volatility Spike"),
    ),
    ("M2.16", "curve_bp"): _pack(
        ("曲线陡峭", "30Y-10Y期限利差走阔（复苏宽信用）", "STEEP CURVE", "Steep 30Y-10Y Curve (Reflation)"),
        ("曲线常态", "国债期限利差处于常态区间", "NORMAL", "Normal Bond Yield Curve Slope"),
        ("曲线扁平", "国债期限利差扁平（增长偏弱/资产荒）", "FLAT CURVE", "Flat Bond Curve (Weak Growth)"),
        ("曲线倒挂", "国债期限利差极度扁平倒挂", "INVERTED", "Severely Flattened Bond Curve"),
    ),
    ("M2.17", "usdcnh"): _pack(
        ("汇率升值", "离岸人民币走强（外资汇率顺风）", "CNH STRONG", "CNH Strengthening (FX Tailwind)"),
        ("汇率平稳", "离岸人民币汇率窄幅震荡", "FX STABLE", "USD/CNH Range-Bound"),
        ("汇率贬值警", "离岸人民币走弱承压（外资顾虑）", "CNH WEAK", "CNH Depreciation Headwind"),
        ("汇率急贬", "离岸人民币快速贬值冲击", "FX STRESS", "Severe CNH Depreciation Stress"),
    ),
    ("M2.18", "cn10y"): _pack(
        ("国内低利率", "国内10Y国债利率低位（无风险锚友好）", "LOW CN10Y", "Low Domestic CN10Y Yield"),
        ("国内稳利率", "国内10Y国债利率运行平稳", "NEUTRAL", "Domestic CN10Y Yield Neutral"),
        ("国内利率升", "国内10Y国债利率抬升承压", "HIGH CN10Y", "Domestic CN10Y Yield Rising"),
        ("利率收紧", "国内长端利率显著抬升", "TIGHT CN10Y", "Sharp Domestic Yield Rise"),
    ),
    ("M2.18", "us10y"): _pack(
        ("美债回落", "美债10Y收益率低位缓和（贴现顺风）", "LOW US10Y", "US 10Y Yield Supportive"),
        ("美债平稳", "美债10Y收益率处于震荡区间", "NEUTRAL", "US 10Y Yield Neutral"),
        ("美债高位压", "美债10Y收益率高位压制全球估值", "HIGH US10Y", "US 10Y Yield High (Valuation Drag)"),
        ("美债飙升", "美债10Y收益率极端飙升冲击", "US10Y SHOCK", "Extreme US 10Y Yield Shock"),
    ),
    ("M2.19", "nhci_ret20"): _pack(
        ("工业品回暖", "南华工业品20日动量转正（顺周期）", "NHCI UP", "Industrial Commodities Momentum Up"),
        ("工业品震荡", "南华工业品20日走势平稳", "NEUTRAL", "Industrial Commodities Flat"),
        ("工业品走弱", "南华工业品20日跌超2%（需求走弱）", "NHCI WEAK", "Industrial Commodities Weakening"),
        ("工业品重挫", "南华工业品深度下跌（通缩压力）", "NHCI DROP", "Industrial Commodities Breakdown"),
    ),
    ("M3.18", "tracks_ma20"): _pack(
        ("赛道冰点", "七大科技赛道宽度冰点（超跌机会）", "TRACKS ICE", "7-Track Breadth Washed Out"),
        ("赛道健康", "七大科技赛道内部宽度健康", "HEALTHY", "7-Track Breadth Healthy"),
        ("赛道宽度警", "科技赛道内部宽度走弱或过热分化", "BREADTH WARN", "7-Track Breadth Weak or Overextended"),
        ("赛道普跌", "七大科技赛道全面跌破20日线", "TRACKS DOWN", "Broad 7-Track Breakdown"),
    ),
    ("M3.19", "rs_ashare"): _pack(
        ("A股科技强", "A股科技相对沪深300处于强势区", "A-TECH STRONG", "A-Share Tech Outperforming"),
        ("A股科技稳", "A股科技相对强弱平稳", "NEUTRAL", "A-Share Tech RS Neutral"),
        ("A股科技弱", "A股科技显著跑输大盘（弱势警戒）", "A-TECH WEAK", "A-Share Tech Lagging Benchmark"),
        ("A股科技破", "A股科技相对强弱深度破位", "A-TECH BREAK", "A-Share Tech RS Breakdown"),
    ),
    ("M3.19", "rs_hk"): _pack(
        ("恒科强势", "恒生科技相对强势（港股科技领涨）", "HKTECH UP", "Hang Seng Tech Outperforming"),
        ("恒科震荡", "恒生科技相对强弱震荡", "NEUTRAL", "Hang Seng Tech RS Neutral"),
        ("恒科跑输", "恒生科技显著跑输大盘（弱势警戒）", "HKTECH WEAK", "Hang Seng Tech Lagging (Weak RS)"),
        ("恒科破位", "恒生科技相对强弱深度破位", "HKTECH BREAK", "Hang Seng Tech RS Breakdown"),
    ),
    ("M3.19", "bias"): _pack(
        ("乖离健康", "科技20日乖离处于超跌或健康主升区", "BIAS HEALTHY", "Tech 20D BIAS Healthy / Oversold"),
        ("乖离常态", "科技20日乖离率处于常态震荡区", "BIAS NORMAL", "Tech 20D BIAS Normal"),
        ("乖离过热", "科技20日乖离过大（短期追高过热）", "BIAS STRETCH", "Tech 20D BIAS Overextended"),
        ("乖离极端", "科技20日乖离极度偏离均线风控", "EXTREME BIAS", "Tech 20D BIAS Extreme Extension"),
    ),
    ("M3.20", "llt_slope"): _pack(
        ("斜率向上", "LLT低延迟趋势斜率强势向上", "SLOPE UP", "LLT Trend Slope Rising"),
        ("斜率走平", "LLT低延迟趋势斜率走平震荡", "FLAT", "LLT Trend Slope Flat"),
        ("斜率转弱", "LLT趋势斜率走弱预警", "SLOPE FADE", "LLT Trend Slope Weakening"),
        ("趋势转跌", "LLT低延迟趋势拐头向下（动量破位）", "SLOPE DOWN", "LLT Trend Turned Downward"),
    ),
    ("M3.23", "ndx"): _pack(
        ("纳指强势", "纳斯达克100强势领涨（海外科技顺风）", "NDX RALLY", "Nasdaq 100 Strong Tailwind"),
        ("纳指平稳", "纳斯达克100走势处于震荡常态", "NDX NEUTRAL", "Nasdaq 100 Neutral"),
        ("纳指走弱", "纳斯达克100明显走弱（海外科技承压）", "NDX WEAK", "Nasdaq 100 Weak (Overseas Drag)"),
        ("纳指重挫", "纳斯达克100深度下挫风控", "NDX DROP", "Nasdaq 100 Sharp Selloff"),
    ),
    ("M3.23", "si"): _pack(
        ("上游景气强", "工业硅等上游材料处于强势景气区", "SI STRONG", "Upstream Silicon Trend Strong"),
        ("上游平稳", "工业硅期货走势处于震荡常态", "NEUTRAL", "Upstream Silicon Neutral"),
        ("上游走弱", "工业硅价格走弱至低位（上游承压）", "SI WEAK", "Upstream Silicon Weak (Price Drag)"),
        ("上游破位", "工业硅价格深度破位下挫", "SI BREAK", "Upstream Silicon Breakdown"),
    ),
    ("M3.24", "dispersion"): _pack(
        ("赛道共振", "七大科技赛道涨跌高度一致", "ALIGNED", "Low Track Dispersion (Cohesive)"),
        ("分化适中", "科技赛道收益离散度处于常态", "NORMAL", "Normal Track Return Dispersion"),
        ("赛道撕裂", "科技赛道内部极端分化（选错风险高）", "HIGH DISP", "High Track Dispersion (Split Tape)"),
        ("极度撕裂", "科技赛道轮动极度撕裂", "EXTREME DISP", "Extreme Track Return Dispersion"),
    ),
    ("M3.25", "tech_net5"): _pack(
        ("科技去杠杆", "科技5日融资净买出清企稳", "DELEVERAGE", "Tech 5D Margin Outflow Washout"),
        ("科技流平稳", "科技5日融资净买额平稳", "NEUTRAL", "Tech 5D Margin Flow Neutral"),
        ("科技杠杆急涌", "科技5日融资加速净买（短线过热）", "MARGIN SURGE", "Tech 5D Margin Buying Surge"),
        ("科技杠杆狂热", "科技5日融资杠杆极端涌入", "LEVERAGE FOMO", "Extreme Tech 5D Margin Inflow"),
    ),
    ("M4.24", "dy"): _pack(
        ("高股息安全垫", "中证红利实现股息率处于历史高位", "HIGH YIELD", "High Realized Dividend Yield"),
        ("股息率适中", "中证红利股息率处于常规区间", "FAIR YIELD", "Fair Realized Dividend Yield"),
        ("股息率走低", "中证红利股息率回落（估值抬升）", "LOWER YIELD", "Dividend Yield Declining"),
        ("股息率偏低", "中证红利股息率偏低（估值偏贵）", "LOW YIELD", "Low Dividend Yield (Rich Valuation)"),
    ),
    ("M4.26", "rsi"): _pack(
        ("短线超卖", "红利RSI(14)进入短线超卖低吸区", "RSI OVERSOLD", "Dividend RSI(14) Oversold"),
        ("RSI中性", "红利RSI(14)处于中性震荡区", "RSI NEUTRAL", "Dividend RSI(14) Neutral"),
        ("短线超买", "红利RSI(14)进入短线超买偏热区", "RSI OVERBOUGHT", "Dividend RSI(14) Overbought"),
        ("极度超买", "红利RSI(14)极度超买见顶风险", "EXTREME RSI", "Dividend RSI(14) Extreme Overbought"),
    ),
    ("M4.27", "stable_cyclical_spread"): _pack(
        ("周期红利修复", "周期红利跑赢稳定红利（广度修复）", "CYCLICAL UP", "Cyclical Dividend Catching Up"),
        ("内部均衡", "稳定红利与周期红利强弱均衡", "BALANCED", "Stable vs Cyclical Dividend Balanced"),
        ("防御抱团缩圈", "稳定红利大幅跑赢周期（抱团缩圈）", "DEF HUDDLE", "Stable Outpacing Cyclical (Shrinkage)"),
        ("极致缩圈", "红利极端缩圈防御风控", "EXTREME HUDDLE", "Extreme Defensive Huddling"),
    ),
    ("M5.33", "im_ih"): _pack(
        ("小盘趋势强", "IM/IH现货比价站上MA20（偏科技）", "SMALL-CAP UP", "IM/IH Spot Above MA20 (Tech Tilt)"),
        ("大盘偏强", "IM/IH现货比价弱于MA20（偏红利）", "LARGE-CAP", "IM/IH Spot Below MA20 (Div Tilt)"),
        ("小盘承压", "IM/IH现货比价走弱承压", "SMALL-CAP WEAK", "IM/IH Spot Ratio Weakening"),
        ("小盘破位", "IM/IH现货比价深度走弱", "SMALL-CAP BREAK", "IM/IH Spot Ratio Breakdown"),
    ),
    ("M5.33", "im_ih_far_basis"): _pack(
        ("远季基差改善", "IM-IH远季基差5D上穿20D（偏科技）", "REL BASIS UP", "IM-IH Far Basis Improving (Tech)"),
        ("远季基差稳", "IM-IH远季相对基差震荡中性", "NEUTRAL", "IM-IH Far Basis Neutral"),
        ("贴水门控拦截", "全线贴水压力门控触发（拦截进攻）", "STRESS VETO", "Hedge Stress Gate Veto Active"),
        ("相对贴水恶化", "小盘相对远季基差显著恶化", "REL BASIS DROP", "IM-IH Far Basis Deteriorating"),
    ),
    ("M5.33", "mkt_far_basis"): _pack(
        ("市场基差健康", "全市场远季基差处于1年高位健康区", "HEALTHY BASIS", "Market Far Basis Healthy (1Y High)"),
        ("市场基差常态", "全市场远季基差处于常态区间", "NEUTRAL", "Market Far Basis Neutral"),
        ("全线贴水承压", "全市场远季基差跌入1年底部分位（门控触发）", "HEDGE STRESS", "Market-Wide Deep Discount Stress"),
        ("系统性深贴水", "全市场期指远季极端深贴水", "SEVERE STRESS", "Extreme Systemic Futures Discount"),
    ),
    ("M5.33", "tl30"): _pack(
        ("债弱利好科技", "长债走弱/利率回升（类债红利久期承压）", "BOND WEAK", "Long Bond Weak (Favors Tech vs Div)"),
        ("债市震荡", "30Y国债期货趋势震荡中性", "BOND NEUTRAL", "Long Bond Trend Neutral"),
        ("债牛偏防守", "长债站稳MA20/MA60（趋势债牛偏红利防守）", "BOND BULL", "Long Bond Bull (Favors Dividend Defense)"),
        ("极致避险债牛", "长债避险急涨（权益全面防守）", "FLIGHT TO BOND", "Extreme Safe-Haven Bond Rally"),
    ),
    ("M5.35", "rp_tech"): _pack(
        ("等波配比佳", "等波动倒数比支持较高科技配置", "BALANCED RP", "Inverse-Vol Supports Tech Allocation"),
        ("等波常态", "等波动倒数配比处于常态区间", "NORMAL RP", "Normal Inverse-Vol Ratio"),
        ("科技波动偏大", "等波建议科技仓位≤28%（科技波动偏大）", "HIGH TECH VOL", "Low Inv-Vol Tech Weight (High Tech Vol)"),
        ("波动极度悬殊", "科技与红利波动率极度悬殊", "EXTREME VOL", "Extreme Tech-vs-Div Vol Gap"),
    ),
    ("M5.35", "vol_tech"): _pack(
        ("科技低波", "科技20日年化波动率处于低位温和区", "LOW VOL", "Tech 20D Volatility Calm"),
        ("科技波常态", "科技20日年化波动率处于常态", "NORMAL VOL", "Tech 20D Volatility Normal"),
        ("科技高波警", "科技20日年化波动率飙升至高位", "HIGH VOL", "Tech 20D Volatility Elevated"),
        ("科技剧震", "科技20日年化波动率极端飙升", "VOL SPIKE", "Tech 20D Volatility Spike"),
    ),
    ("M5.35", "vol_div"): _pack(
        ("红利低波", "红利20日年化波动率处于低波稳健区", "LOW VOL", "Dividend 20D Volatility Calm"),
        ("红利波常态", "红利20日年化波动率处于常态", "NORMAL VOL", "Dividend 20D Volatility Normal"),
        ("红利高波警", "红利20日年化波动率抬升至高位", "HIGH VOL", "Dividend 20D Volatility Elevated"),
        ("红利剧震", "红利20日年化波动率失控飙升", "VOL SPIKE", "Dividend 20D Volatility Spike"),
    ),
}

# Shared option PCR / Skew sub-series aliases across M2.12, M2.13, M3.22
_OPT_PCR_LABELS = _pack(
    ("避险对冲足", "期权PCR处于高位（恐慌对冲充分）", "HIGH PCR", "High Put/Call Ratio (Fear Hedge)"),
    ("PCR平稳", "期权PCR处于常规均衡区间", "NEUTRAL PCR", "Balanced Put/Call Ratio"),
    ("看涨偏拥挤", "期权PCR过低（看涨拥挤/缺乏保护）", "LOW PCR", "Low Put/Call Ratio (Call Crowding)"),
    ("看涨极端", "期权PCR极端偏低风控", "EXTREME PCR", "Extreme Call-Heavy Positioning"),
)
_OPT_SKEW_LABELS = _pack(
    ("认沽恐慌底", "25D偏度低位（尾部避险溢价充分）", "PUT SKEW", "Deep Put Skew (Fear Floor)"),
    ("偏度平稳", "期权25D偏度处于中性区间", "NEUTRAL SKEW", "Balanced 25D Option Skew"),
    ("看涨偏度热", "25D偏度偏高（认购FOMO溢价过热）", "CALL SKEW", "Elevated Call Skew (FOMO Heat)"),
    ("偏度极端", "25D认购偏度极度过热风控", "EXTREME SKEW", "Extreme Call Skew Crowding"),
)
for _opt_id in ("M2.12", "M2.13", "M3.22"):
    TRACE_SIGNAL_LABELS[(_opt_id, "oi_pcr")] = _OPT_PCR_LABELS
    TRACE_SIGNAL_LABELS[(_opt_id, "pcr")] = _OPT_PCR_LABELS
    TRACE_SIGNAL_LABELS[(_opt_id, "skew")] = _OPT_SKEW_LABELS

for _ck, _cz, _cs, _ce in (
    ("jm", "焦煤", "煤炭", "Coking Coal"),
    ("j", "焦炭", "煤炭", "Coke"),
    ("sc", "原油", "油气", "Crude Oil"),
):
    TRACE_SIGNAL_LABELS[("M4.28", _ck)] = _pack(
        ("景气稳健", f"{_cz}趋势稳健向上（支撑{_cs}分红）", "HEALTHY", f"{_ce} Trend Healthy (Payout OK)"),
        ("震荡稳定", f"{_cz}位于破位阈值上方（分红无虞）", "STABLE", f"{_ce} Above Breakdown Threshold"),
        ("破位警戒", f"{_cz}破位走弱（<20日线且20D<-6%，{_cs}分红承压）", "BREAKDOWN", f"{_ce} Breakdown (Payout Risk)"),
        ("深度破位", f"{_cz}急跌超12%深度破位（高危排雷）", "SEVERE DROP", f"{_ce} Severe Breakdown"),
    )

for _mk, _mz, _md, _me in (
    ("broad", "大盘", "模块一大盘总量", "Broad Market"),
    ("smart", "聪明钱", "模块二衍生品聪明钱", "Smart Money"),
    ("tech", "科技", "模块三泛科技进攻", "Tech Offense"),
    ("div", "红利", "模块四红利防守", "Dividend"),
):
    TRACE_SIGNAL_LABELS[("M5.34", _mk)] = _pack(
        (f"{_mz}顺风", f"{_md}评分偏强", f"{_mk.upper()} STRONG", f"{_me} Module Score Strong"),
        (f"{_mz}中性", f"{_md}评分中性", f"{_mk.upper()} NEUTRAL", f"{_me} Module Score Neutral"),
        (f"{_mz}警戒", f"{_md}评分承压", f"{_mk.upper()} WARN", f"{_me} Module Score Cautious"),
        (f"{_mz}偏弱", f"{_md}评分偏弱风控", f"{_mk.upper()} WEAK", f"{_me} Module Score Weak"),
    )


def resolve_signal_label(
    indicator_id: str,
    signal: str,
    *,
    trace_key: str | None = None,
    lang: str = "zh",
) -> tuple[str, str]:
    """Return `(short_badge, descriptive_text)` for an indicator or sub-series curve."""
    sig_k = str(signal or "neutral_hold").strip().lower()
    is_zh = str(lang or "zh").strip().lower().startswith("zh")
    if sig_k == "warmup":
        return (WARMUP_LABEL.short_zh, WARMUP_LABEL.text_zh) if is_zh else (WARMUP_LABEL.short_en, WARMUP_LABEL.text_en)

    iid = str(indicator_id or "").strip()
    pair: SignalLabelPair | None = None
    if trace_key:
        tmap = TRACE_SIGNAL_LABELS.get((iid, str(trace_key).strip().lower()))
        if tmap is not None:
            pair = tmap.get(sig_k)
    if pair is None:
        imap = INDICATOR_SIGNAL_LABELS.get(iid)
        if imap is not None:
            pair = imap.get(sig_k)
    if pair is None:
        pair = DEFAULT_SIGNAL_LABELS.get(sig_k, DEFAULT_SIGNAL_LABELS["neutral_hold"])

    return (pair.short_zh, pair.text_zh) if is_zh else (pair.short_en, pair.text_en)
