"""Domain-accurate per-indicator and per-trace bilingual signal labels.

Single source of truth mapping `(indicator_id, trace_key, signal_state)` to
concise card-header badges (`short_zh` / `short_en`) and descriptive curve/card
readout labels (`text_zh` / `text_en`). Eliminates global one-size-fits-all
mislabeling such as rendering commodity breakdowns, liquidity drains, or bond
bulls as "overheat".
"""

from __future__ import annotations

from stock_monitor.domain.signal_label_traces import (
    TRACE_SIGNAL_LABELS,
    SignalLabelPair,
    _lbl,
    _pack,
)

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
        ("微小盘踩踏", "微小盘流动性踩踏风控", "SC STRESS", "Severe Small-Cap Liquidation"),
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
