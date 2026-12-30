"""Per-trace bilingual semantic signal label overrides for multi-curve indicators.

Separated from `domain/signal_labels.py` to keep both modules concise (`<= 710L`)
while ensuring every divergent sub-series curve displays its own financially exact
short badge and descriptive readout instead of inheriting another curve's phrasing.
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


TRACE_SIGNAL_LABELS: dict[tuple[str, str], dict[str, SignalLabelPair]] = {
    # --- Module 1: Broad Market ---
    ("M1.01", "pe"): _pack(
        ("估值低位", "全A市盈率处于历史低估区", "LOW PE", "All-A PE in Historical Low Zone"),
        ("估值适中", "全A市盈率处于中性区间", "FAIR PE", "All-A PE Neutral"),
        ("估值偏贵", "全A市盈率偏高预警", "RICH PE", "All-A PE Elevated"),
        ("估值泡沫", "全A市盈率处于高估风险区", "HIGH PE", "All-A PE Overvalued"),
    ),
    ("M1.01", "sse_pe"): _pack(
        ("上证低估", "上证综指市盈率处于低估区间", "LOW SSE PE", "SSE Composite PE Low"),
        ("上证适中", "上证综指市盈率处于中性区间", "FAIR SSE PE", "SSE Composite PE Neutral"),
        ("上证偏贵", "上证综指市盈率偏高预警", "RICH SSE PE", "SSE Composite PE Elevated"),
        ("上证高估", "上证综指市盈率处于高估风险区", "HIGH SSE PE", "SSE Composite PE Overvalued"),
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
    ("M1.06", "turnover"): _pack(
        ("地量见底", "总流通换手进入地量区（卖盘枯竭）", "DRY FLOOR", "Total Float Turnover at Dry Floor"),
        ("换手健康", "全A总流通市值换手率健康", "HEALTHY", "Healthy Total Float Turnover"),
        ("放量偏热", "总流通换手偏高（高换手派发风险）", "HIGH CHURN", "Elevated Float Turnover Churn"),
        ("天量换手", "全A换手率极端过热", "EXTREME TURN", "Extreme Float Turnover Churn"),
    ),
    ("M1.06", "illiq"): _pack(
        ("盘口充裕", "Amihud非流动性低位（承接顺畅）", "DEEP BOOK", "Low Amihud Illiquidity (Deep Book)"),
        ("流动性正常", "Amihud非流动性处于正常区间", "NORMAL", "Normal Order-Book Depth"),
        ("流动性趋紧", "Amihud冲击成本抬升（流动性偏紧）", "THIN BOOK", "Amihud Illiquidity Rising (Thin Book)"),
        ("流动性枯竭", "Amihud冲击飙升（盘口脆弱高危）", "ILLIQUID", "Severe Order-Book Illiquidity Shock"),
    ),
    ("M1.07", "top5"): _pack(
        ("头部不拥挤", "前5%核心个股成交占比温和分散", "DISPERSED", "Top-5% Core Turnover Dispersed"),
        ("核心占比稳", "前5%核心成交占比处于均衡区间", "BALANCED", "Top-5% Core Turnover Balanced"),
        ("头部拥挤警", "前5%核心成交占比偏高（抱团拥挤）", "TOP5 CROWD", "Top-5% Turnover Concentration High"),
        ("核心极拥挤", "前5%核心个股极致抱团风险", "EXTREME TOP5", "Extreme Top-5% Concentration"),
    ),
    ("M1.07", "top10"): _pack(
        ("头部较分散", "前10%头部成交占比温和分散", "DISPERSED", "Top-10% Head Turnover Dispersed"),
        ("头部占比稳", "前10%头部成交占比处于均衡区间", "BALANCED", "Top-10% Head Turnover Balanced"),
        ("头部抱团警", "前10%头部成交占比偏高（虹吸效应）", "TOP10 CROWD", "Top-10% Turnover Concentration High"),
        ("头部极拥挤", "前10%头部抱团极致拥挤", "EXTREME TOP10", "Extreme Top-10% Concentration"),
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
    ("M1.08", "margin_buy"): _pack(
        ("杠杆冰点", "融资买入占比低迷（两融杠杆出清）", "MARGIN ICE", "Margin Buy Ratio Washed Out"),
        ("融资常态", "融资买入占全A成交比例处于常态", "NORMAL", "Margin Buy Ratio Normal"),
        ("融资偏热", "融资买入占比偏高（短线杠杆升温）", "MARGIN HOT", "Margin Buy Ratio Elevated"),
        ("融资狂热", "融资买入占比极端过热风控", "MARGIN FOMO", "Margin Buy Ratio Overheated"),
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
    ("M1.12", "ma5_tn"): _pack(
        ("短均地量", "5日均量处于低位地量区", "LOW 5D VOL", "5D Avg Turnover at Dry Floor"),
        ("短均温和", "5日均量处于温和常态区", "NORMAL 5D", "5D Avg Turnover Normal"),
        ("短均偏热", "5日均量冲至高位（短线过热警戒）", "HOT 5D VOL", "5D Avg Turnover Elevated"),
        ("短均天量", "5日均量极端放量风控", "CLIMAX 5D", "5D Avg Turnover Climax"),
    ),
    ("M1.12", "ma20_tn"): _pack(
        ("月均地量", "20日均量处于低位缩量区", "LOW 20D VOL", "20D Avg Turnover at Dry Floor"),
        ("月均温和", "20日均量处于温和常态区", "NORMAL 20D", "20D Avg Turnover Normal"),
        ("月均偏热", "20日均量维持高位（趋势放量偏热）", "HOT 20D VOL", "20D Avg Turnover Elevated"),
        ("月均天量", "20日均量极端过热风控", "CLIMAX 20D", "20D Avg Turnover Climax"),
    ),
    ("M1.14", "policy_rate"): _pack(
        ("政策宽松", "央行7天逆回购政策利率处于低位", "LOW POLICY", "PBOC Policy Rate Accommodative"),
        ("政策锚稳", "央行政策利率锚运行平稳", "ANCHOR", "PBOC Policy Rate Anchor Stable"),
        ("政策趋紧", "央行政策利率处于偏高区间", "TIGHT POLICY", "PBOC Policy Rate Elevated"),
        ("政策收紧", "央行政策利率显著上行", "HAWKISH", "PBOC Policy Rate Restrictive"),
    ),
    ("M1.14", "ncd_1y"): _pack(
        ("存单宽松", "1Y AAA同业存单利率低位（银行负债松）", "LOW NCD", "1Y AAA NCD Yield Accommodative"),
        ("存单平稳", "1Y AAA同业存单利率运行平稳", "STABLE NCD", "1Y AAA NCD Yield Stable"),
        ("存单偏紧", "1Y AAA同业存单利率抬升（负债趋紧）", "TIGHT NCD", "1Y AAA NCD Yield Tightening"),
        ("存单紧张", "同业存单利率显著飙升", "NCD STRESS", "1Y AAA NCD Funding Stress"),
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
    # --- Module 2: Options & Futures Smart Money ---
    ("M2.10", "front_basis"): _pack(
        ("近月升水", "当月期指年化升水（短线看多情绪强）", "FRONT PREM", "Front-Month Basis in Premium"),
        ("近月温和", "当月期指年化基差处于常规区间", "FRONT NORM", "Front-Month Basis Normal"),
        ("近月深贴水", "当月期指年化深度贴水（短线对冲重）", "FRONT DISC", "Front-Month Basis Deep Discount"),
        ("近月崩塌", "当月期指基差极端贴水", "FRONT STRESS", "Front-Month Basis Extreme Discount"),
    ),
    ("M2.10", "far_basis"): _pack(
        ("远季升水", "远季期指年化升水（中线预期乐观）", "FAR PREM", "Far-Quarter Basis in Premium"),
        ("远季温和", "远季期指年化基差处于常规区间", "FAR NORM", "Far-Quarter Basis Normal"),
        ("远季深贴水", "远季期指年化深度贴水（中线套保重）", "FAR DISC", "Far-Quarter Basis Deep Discount"),
        ("远季崩塌", "远季期指基差极端贴水", "FAR STRESS", "Far-Quarter Basis Extreme Discount"),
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
    ("M2.14", "vrp_1000"): _pack(
        ("小盘高溢价", "中证1000期权VRP正溢价丰厚", "MO RICH VRP", "CSI 1000 Positive VRP Cushion"),
        ("小盘溢价稳", "中证1000期权VRP处于常态", "MO NEUTRAL", "CSI 1000 VRP Neutral"),
        ("小盘负VRP", "中证1000实际波动反超隐波（剧震冲击）", "MO NEG VRP", "CSI 1000 Negative VRP Shock"),
        ("小盘波动失控", "中证1000实现波动极端失控", "MO VOL SHOCK", "CSI 1000 Realized Vol Breakout"),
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
    ("M2.15", "skew_diff"): _pack(
        ("偏度差健康", "大小盘25D期权偏度差温和均衡", "SKEW OK", "Cross-Size 25D Skew Diff Healthy"),
        ("偏度差常态", "大小盘25D期权偏度差处于常态", "SKEW NORM", "Cross-Size 25D Skew Diff Normal"),
        ("偏度撕裂警", "大小盘25D偏度显著撕裂（尾部定价失衡）", "SKEW TEAR", "Cross-Size 25D Skew Tear Alert"),
        ("偏度极撕裂", "大小盘尾部偏度极端撕裂", "EXTREME SKEW", "Extreme Cross-Size Skew Tear"),
    ),
    ("M2.15", "oipcr_ratio"): _pack(
        ("对冲比均衡", "大小盘持仓PCR比值处于健康区间", "RATIO OK", "Cross-Size OI-PCR Ratio Healthy"),
        ("对冲比常态", "大小盘持仓PCR比值处于常态", "RATIO NORM", "Cross-Size OI-PCR Ratio Normal"),
        ("对冲失衡警", "大小盘持仓PCR比值偏离极端（对冲失衡）", "HEDGE SKEW", "Cross-Size OI-PCR Imbalance Alert"),
        ("对冲极失衡", "大小盘持仓对冲比例极端失衡", "EXTREME RATIO", "Extreme Cross-Size OI-PCR Skew"),
    ),
    ("M2.16", "curve_bp"): _pack(
        ("曲线陡峭", "30Y-10Y期限利差走阔（复苏宽信用）", "STEEP CURVE", "Steep 30Y-10Y Curve (Reflation)"),
        ("曲线常态", "国债期限利差处于常态区间", "NORMAL", "Normal Bond Yield Curve Slope"),
        ("曲线扁平", "国债期限利差扁平（增长偏弱/资产荒）", "FLAT CURVE", "Flat Bond Curve (Weak Growth)"),
        ("曲线倒挂", "国债期限利差极度扁平倒挂", "INVERTED", "Severely Flattened Bond Curve"),
    ),
    ("M2.17", "hstech5d"): _pack(
        ("恒科5日强", "恒生科技5日强势上涨（离岸顺风）", "HSTECH UP", "HSTECH 5D Rally (Offshore Tailwind)"),
        ("恒科5日稳", "恒生科技5日走势平稳", "HSTECH FLAT", "HSTECH 5D Move Neutral"),
        ("恒科5日弱", "恒生科技5日明显下跌（外盘承压）", "HSTECH WEAK", "HSTECH 5D Drop (Offshore Drag)"),
        ("恒科急跌", "恒生科技短期急跌风控", "HSTECH DROP", "HSTECH Sharp 5D Selloff"),
    ),
    ("M2.17", "a50_5d"): _pack(
        ("A50 5日强", "富时A50 5日强势领涨（外资顺风）", "A50 UP", "FTSE A50 5D Rally (Tailwind)"),
        ("A50 5日稳", "富时A50 5日走势平稳", "A50 FLAT", "FTSE A50 5D Move Neutral"),
        ("A50 5日弱", "富时A50 5日明显走弱（外资承压）", "A50 WEAK", "FTSE A50 5D Drop (Headwind)"),
        ("A50急跌", "富时A50短期急跌风控", "A50 DROP", "FTSE A50 Sharp 5D Selloff"),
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
    ("M2.19", "cu_au"): _pack(
        ("站上20D均线", "铜金比站上20日均线（顺周期走强）", "ABOVE MA20", "Copper/Gold Above 20D MA (Growth Up)"),
        ("贴近20D均线", "铜金比贴近20日均线震荡", "AT MA20", "Copper/Gold Near 20D MA"),
        ("跌破20D均线", "铜金比跌破20日均线（避险/增长偏弱）", "BELOW MA20", "Copper/Gold Below 20D MA (Risk-Off)"),
        ("深度破位", "铜金比大幅跌破20日均线", "DEEP DROP", "Copper/Gold Deeply Below 20D MA"),
    ),
    ("M2.19", "cu_au_ma20"): _pack(
        ("20D均线锚", "铜金比20日均线参考（多空分水岭）", "MA20 ANCHOR", "Copper/Gold 20D MA Trend Anchor"),
        ("20D均线锚", "铜金比20日均线基准（判别多空分水岭）", "MA20 ANCHOR", "Copper/Gold 20D MA Reference Line"),
        ("20D均线锚", "铜金比20日均线参考（多空分水岭）", "MA20 ANCHOR", "Copper/Gold 20D MA Trend Anchor"),
        ("20D均线锚", "铜金比20日均线参考（多空分水岭）", "MA20 ANCHOR", "Copper/Gold 20D MA Trend Anchor"),
    ),
    ("M2.19", "nhci_ret20"): _pack(
        ("工业品回暖", "南华工业品20日动量转正（顺周期）", "NHCI UP", "Industrial Commodities Momentum Up"),
        ("工业品震荡", "南华工业品20日走势平稳", "NEUTRAL", "Industrial Commodities Flat"),
        ("工业品走弱", "南华工业品20日跌超2%（需求走弱）", "NHCI WEAK", "Industrial Commodities Weakening"),
        ("工业品重挫", "南华工业品深度下跌（通缩压力）", "NHCI DROP", "Industrial Commodities Breakdown"),
    ),
    ("M2.19", "m1_m2_spread"): _pack(
        ("货币活化", "M1-M2剪刀差回升（企业活期资金活化）", "M1-M2 UP", "M1-M2 Spread Improving (Cash Active)"),
        ("货币剪刀稳", "M1-M2货币剪刀差平稳（月度参考）", "M1-M2 FLAT", "M1-M2 Monetary Spread Reference"),
        ("货币定期化", "M1-M2剪刀差偏弱（资金活化不足）", "M1-M2 WEAK", "M1-M2 Spread Weak (Deposit Lock)"),
        ("信用收缩", "M1-M2剪刀差深度承压", "M1-M2 LOW", "Deep M1-M2 Monetary Contraction"),
    ),
    ("M2.20", "hibor_1w"): _pack(
        ("1周拆息松", "CNH HIBOR 1周处于低位（流动性充裕）", "1W AMPLE", "CNH HIBOR 1W Benign"),
        ("1周拆息稳", "CNH HIBOR 1周利率平稳", "1W NORMAL", "CNH HIBOR 1W Normal"),
        ("1周拆息紧", "CNH HIBOR 1周≥4.5%（离岸资金抽紧）", "1W SQUEEZE", "CNH HIBOR 1W Squeeze Alert"),
        ("1周极紧", "CNH HIBOR 1周极端飙升", "1W CRUNCH", "CNH HIBOR 1W Extreme Squeeze"),
    ),
    ("M2.20", "hibor_on"): _pack(
        ("隔夜拆息松", "CNH HIBOR 隔夜低位（短端充裕）", "O/N AMPLE", "CNH HIBOR O/N Benign"),
        ("隔夜拆息稳", "CNH HIBOR 隔夜利率平稳", "O/N NORMAL", "CNH HIBOR O/N Normal"),
        ("隔夜挤空警", "CNH HIBOR 隔夜≥5.0%（离岸空头挤仓）", "O/N SQUEEZE", "CNH HIBOR O/N Squeeze Alert"),
        ("隔夜极紧", "CNH HIBOR 隔夜极端抽紧", "O/N CRUNCH", "CNH HIBOR O/N Extreme Crunch"),
    ),
    ("M2.20", "hibor_3m"): _pack(
        ("3月拆息松", "CNH HIBOR 3个月利率低位温和", "3M AMPLE", "CNH HIBOR 3M Benign"),
        ("3月拆息稳", "CNH HIBOR 3个月利率运行平稳", "3M NORMAL", "CNH HIBOR 3M Normal"),
        ("3月拆息高", "CNH HIBOR 3个月利率偏高（中端趋紧）", "3M TIGHT", "CNH HIBOR 3M Elevated"),
        ("3月极紧", "CNH HIBOR 3个月显著收紧", "3M STRESS", "CNH HIBOR 3M Stress"),
    ),
    # --- Module 3: Tech Offense ---
    ("M3.17", "tmt_ma20"): _pack(
        ("20日冰点", "TMT成交占比20日均值处于冷清区", "MA20 ICE", "TMT 20D Avg Turnover Cold"),
        ("20日健康", "TMT成交占比20日均值健康", "MA20 OK", "TMT 20D Avg Turnover Healthy"),
        ("20日偏热", "TMT成交占比20日均值偏高（拥挤升温）", "MA20 HOT", "TMT 20D Avg Turnover Heating"),
        ("20日拥挤", "TMT成交占比20日均值触发拥挤红线", "MA20 CROWD", "TMT 20D Avg Overcrowded"),
    ),
    ("M3.17", "tmt_ma60"): _pack(
        ("60日冰点", "TMT成交占比60日均值处于冷清区", "MA60 ICE", "TMT 60D Avg Turnover Cold"),
        ("60日健康", "TMT成交占比60日均值健康", "MA60 OK", "TMT 60D Avg Turnover Healthy"),
        ("60日偏热", "TMT成交占比60日均值偏高（中期偏热）", "MA60 HOT", "TMT 60D Avg Turnover Heating"),
        ("60日拥挤", "TMT成交占比60日均值触发拥挤红线", "MA60 CROWD", "TMT 60D Avg Overcrowded"),
    ),
    ("M3.18", "ma60"): _pack(
        ("MA60冰点", "科技站上MA60宽度跌入超跌冰点区", "MA60 ICE", "Tech MA60 Breadth Oversold"),
        ("MA60健康", "科技站上MA60中期宽度健康", "MA60 OK", "Tech MA60 Breadth Healthy"),
        ("MA60偏热", "科技站上MA60宽度≥82%（中期普涨偏热）", "MA60 HOT", "Tech MA60 Breadth Overextended"),
        ("MA60破位", "科技中期均线宽度全面破位", "MA60 BREAK", "Tech MA60 Breadth Breakdown"),
    ),
    ("M3.18", "tracks_ma20"): _pack(
        ("赛道冰点", "七大科技赛道宽度冰点（超跌机会）", "TRACKS ICE", "7-Track Breadth Washed Out"),
        ("赛道健康", "七大科技赛道内部宽度健康", "HEALTHY", "7-Track Breadth Healthy"),
        ("赛道宽度警", "科技赛道内部宽度走弱或过热分化", "BREADTH WARN", "7-Track Breadth Weak or Overextended"),
        ("赛道普跌", "七大科技赛道全面跌破20日线", "TRACKS DOWN", "Broad 7-Track Breakdown"),
    ),
    ("M3.19", "rs_ashare"): _pack(
        ("A股科技强", "A股科技相对沪深300处于强势区", "A-TECH UP", "A-Share Tech Outperforming"),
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
        ("乖离健康", "泛科技20日乖离处于超跌或健康主升区", "BIAS OK", "Broad Tech 20D BIAS Healthy / Oversold"),
        ("乖离常态", "泛科技20日乖离率处于常态震荡区", "BIAS NORM", "Broad Tech 20D BIAS Normal"),
        ("乖离过热", "泛科技20日乖离过大（短期追高过热）", "BIAS HOT", "Broad Tech 20D BIAS Overextended"),
        ("乖离极端", "泛科技20日乖离极度偏离均线风控", "EXTREME BIAS", "Broad Tech 20D BIAS Extreme Extension"),
    ),
    ("M3.20", "llt_slope"): _pack(
        ("斜率向上", "泛科技LLT低延迟趋势斜率强势向上", "SLOPE UP", "Broad Tech LLT Trend Slope Rising"),
        ("斜率走平", "泛科技LLT低延迟趋势斜率走平震荡", "FLAT", "Broad Tech LLT Trend Slope Flat"),
        ("斜率转弱", "泛科技LLT趋势斜率走弱预警", "SLOPE FADE", "Broad Tech LLT Trend Slope Weakening"),
        ("趋势转跌", "泛科技LLT低延迟趋势拐头向下（动量破位）", "SLOPE DOWN", "Broad Tech LLT Trend Turned Downward"),
    ),
    ("M3.21", "leader_sharpe"): _pack(
        ("领涨夏普强", "领涨赛道20日夏普比率强劲（≥1.5）", "SHARPE UP", "Leader Track 20D Sharpe Strong"),
        ("领涨夏普稳", "领涨赛道20日夏普动量处于常态", "SHARPE NORM", "Leader Track 20D Sharpe Neutral"),
        ("领涨夏普弱", "领涨赛道20日夏普比率减弱", "SHARPE FADE", "Leader Track 20D Sharpe Fading"),
        ("领涨负夏普", "领涨赛道20日夏普转负破位（≤-1.0）", "SHARPE NEG", "Leader Track 20D Sharpe Negative"),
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
    # --- Module 4: Dividend Defense ---
    ("M4.24", "spread30"): _pack(
        ("30Y利差厚", "股息率减30Y国债利差厚实（久期赔率佳）", "WIDE 30Y", "Wide Dividend vs CN30Y Spread"),
        ("30Y利差稳", "股息率减30Y国债利差处于中性区", "FAIR 30Y", "Balanced Dividend vs CN30Y Spread"),
        ("30Y利差窄", "股息率减30Y国债利差收窄预警", "THIN 30Y", "Dividend vs CN30Y Spread Narrowing"),
        ("30Y性价比低", "股息率减30Y国债利差压缩至低位", "LOW 30Y", "Dividend vs CN30Y Spread Compressed"),
    ),
    ("M4.24", "dy"): _pack(
        ("高股息安全垫", "中证红利实现股息率处于历史高位", "HIGH YIELD", "High Realized Dividend Yield"),
        ("股息率适中", "中证红利股息率处于常规区间", "FAIR YIELD", "Fair Realized Dividend Yield"),
        ("股息率走低", "中证红利股息率回落（估值抬升）", "LOWER YIELD", "Dividend Yield Declining"),
        ("股息率偏低", "中证红利股息率偏低（估值偏贵）", "LOW YIELD", "Low Dividend Yield (Rich Valuation)"),
    ),
    ("M4.26", "rvol"): _pack(
        ("低波护城河", "红利20日已实现波动率低位稳健", "LOW RVOL", "Dividend 20D Realized Vol Low"),
        ("波动平稳", "红利20日已实现波动率运行平稳", "CALM RVOL", "Dividend 20D Realized Vol Calm"),
        ("波动率飙升", "红利20日波动率显著放大（低波松动）", "HIGH RVOL", "Dividend 20D Realized Vol Spike"),
        ("低波失效", "红利波动率失控（防御属性受损）", "RVOL BREAK", "Dividend Low-Vol Profile Broken"),
    ),
    ("M4.26", "rsi"): _pack(
        ("短线超卖", "红利RSI(14)进入短线超卖低吸区", "RSI OVERSOLD", "Dividend RSI(14) Oversold"),
        ("RSI中性", "红利RSI(14)处于中性震荡区", "RSI NEUTRAL", "Dividend RSI(14) Neutral"),
        ("短线超买/背离", "红利RSI(14)超买或顶背离（短线偏热）", "RSI WARN", "Dividend RSI(14) Overbought/Divergence"),
        ("极度超买", "红利RSI(14)极度超买见顶风险", "EXTREME RSI", "Dividend RSI(14) Extreme Overbought"),
    ),
    ("M4.27", "ma60"): _pack(
        ("MA60超跌", "红利站上MA60中期宽度跌入低位区", "MA60 LOW", "Dividend MA60 Breadth Oversold"),
        ("MA60健康", "红利站上MA60中期宽度健康", "MA60 OK", "Dividend MA60 Breadth Healthy"),
        ("MA60偏热", "红利站上MA60宽度≥82%（中期普涨偏热）", "MA60 HOT", "Dividend MA60 Breadth Overextended"),
        ("MA60破位", "红利中期均线宽度深度破位", "MA60 BREAK", "Dividend MA60 Breadth Breakdown"),
    ),
    ("M4.27", "stable_cyclical_spread"): _pack(
        ("周期红利修复", "周期红利跑赢稳定红利（广度修复）", "CYCLICAL UP", "Cyclical Dividend Catching Up"),
        ("内部均衡", "稳定红利与周期红利强弱均衡", "BALANCED", "Stable vs Cyclical Dividend Balanced"),
        ("防御抱团缩圈", "稳定红利大幅跑赢周期（抱团缩圈）", "DEF HUDDLE", "Stable Outpacing Cyclical (Shrinkage)"),
        ("极致缩圈", "红利极端缩圈防御风控", "EXTREME HUDDLE", "Extreme Defensive Huddling"),
    ),
    ("M4.30", "realized_div_60d"): _pack(
        ("分红兑现密", "近60日全收益减价格收益显著（分红兑现厚）", "PAYOUT RICH", "60D Realized Cash Dividend Payout High"),
        ("分红兑现稳", "近60日实现分红兑现率处于常规区间", "PAYOUT NORM", "60D Realized Dividend Payout Normal"),
        ("分红兑现淡", "近60日分红兑现幅度偏小", "PAYOUT LOW", "60D Realized Dividend Payout Light"),
        ("无分红缓冲", "近60日缺乏分红派息缓冲", "NO PAYOUT", "Minimal 60D Dividend Buffer"),
    ),
    ("M4.31", "bond_beta"): _pack(
        ("类债护城河", "红利60日对30Y长债Beta≥0.25（利率下行增益）", "BOND HEDGE", "Positive 60D Bond Beta (Duration Hedge)"),
        ("债性中性", "红利对长债Beta处于中性区间", "BETA NEUTRAL", "60D Treasury Bond Beta Neutral"),
        ("债性减弱", "红利类债久期属性减弱", "BETA WEAK", "Dividend Bond-Proxy Beta Weakening"),
        ("类债失效", "红利与长债护城河背离失效", "BETA BREAK", "Dividend Bond-Proxy Hedge Broken"),
    ),
    # --- Module 5: Barbell & Master Cockpit ---
    ("M5.31", "scissors_60d"): _pack(
        ("60日偏科技", "科技60日显著落后红利（中期逆向切科技）", "60D TECH", "60D Tech Deeply Lagged (Tilt Tech)"),
        ("60日均衡", "科技与红利60日收益剪刀差均衡", "60D NEUTRAL", "60D Tech-Dividend Spread Balanced"),
        ("60日偏红利", "科技60日大幅领先红利（防中期回归）", "60D DIV", "60D Tech Extended (Tilt Dividend)"),
        ("60日极致", "科技60日超额收益极端见顶", "60D EXTREME", "60D Tech-vs-Div Spread Extreme"),
    ),
    ("M5.31", "ashare_scissors_20d"): _pack(
        ("A股科技落后", "A股科技20日显著落后红利（逆向切科技）", "A-TECH LAG", "A-Share Tech 20D Lagged (Tilt Tech)"),
        ("A股剪刀稳", "A股科技与红利20日剪刀差均衡", "A-SH NEUTRAL", "A-Share Tech-Dividend 20D Balanced"),
        ("A股科技领先", "A股科技20日大幅领先红利（防回吐）", "A-TECH LEAD", "A-Share Tech 20D Extended (Tilt Div)"),
        ("A股超额顶", "A股科技相对红利超额极致", "A-SH EXTREME", "A-Share Tech-vs-Div Spread Extreme"),
    ),
    ("M5.32", "broad_tech_div"): _pack(
        ("泛科技冷清", "泛科技/红利成交比低位（偏切科技）", "TECH COLD", "Broad Tech/Div Turnover Low (Tilt Tech)"),
        ("泛科技均衡", "泛科技/红利成交拥挤度比值均衡", "BALANCED", "Broad Tech/Div Turnover Balanced"),
        ("泛科技偏热", "泛科技/红利成交比偏高（偏切红利）", "TECH HOT", "Broad Tech/Div Turnover High (Tilt Div)"),
        ("泛科技极拥挤", "泛科技相对红利成交极致拥挤", "EXTREME", "Broad Tech/Div Turnover Extreme"),
    ),
    ("M5.33", "im_ih"): _pack(
        ("小盘趋势强", "IM/IH现货比价站上MA20（偏科技）", "SMALL-CAP UP", "IM/IH Spot Above MA20 (Tech Tilt)"),
        ("大盘偏强", "IM/IH现货比价弱于MA20（偏红利）", "LARGE-CAP", "IM/IH Spot Below MA20 (Div Tilt)"),
        ("小盘承压", "IM/IH现货比价走弱承压", "SMALL-CAP WEAK", "IM/IH Spot Ratio Weakening"),
        ("小盘破位", "IM/IH现货比价深度走弱", "SC BREAK", "IM/IH Spot Ratio Breakdown"),
    ),
    ("M5.33", "im_ih_far_basis"): _pack(
        ("远季基差改善", "IM-IH远季基差5D上穿20D（偏科技）", "REL BASIS UP", "IM-IH Far Basis Improving (Tech)"),
        ("远季基差稳", "IM-IH远季相对基差震荡中性", "NEUTRAL", "IM-IH Far Basis Neutral"),
        ("贴水门控拦截", "全线贴水压力门控触发（拦截进攻）", "STRESS VETO", "Hedge Stress Gate Veto Active"),
        ("相对贴水恶化", "小盘相对远季基差显著恶化", "REL DROP", "IM-IH Far Basis Deteriorating"),
    ),
    ("M5.33", "mkt_far_basis"): _pack(
        ("市场基差健康", "全市场远季基差处于1年高位健康区", "HEALTHY BASIS", "Market Far Basis Healthy (1Y High)"),
        ("市场基差常态", "全市场远季基差处于常态区间", "NEUTRAL", "Market Far Basis Neutral"),
        ("全线贴水承压", "全市场远季基差跌入1年底部分位（门控触发）", "HEDGE STRESS", "Market-Wide Deep Discount Stress"),
        ("系统性深贴水", "全市场期指远季极端深贴水", "SEVERE STRESS", "Extreme Systemic Futures Discount"),
    ),
    ("M5.33", "tl30"): _pack(
        ("债弱利好科技", "长债走弱/利率回升（类债红利久期承压）", "BOND WEAK", "Long Bond Weak (Favors Tech vs Div)"),
        ("债市震荡", "长债期货趋势震荡中性", "BOND NEUTRAL", "Long Bond Trend Neutral"),
        ("债牛偏防守", "长债站稳MA20/MA60（趋势债牛偏红利防守）", "BOND BULL", "Long Bond Bull (Favors Dividend Defense)"),
        ("极致避险债牛", "长债避险急涨（权益全面防守）", "BOND HAVEN", "Extreme Safe-Haven Bond Rally"),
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

for _ik, _iz, _ie in (
    ("sse50", "上证50", "SSE 50"),
    ("csi300", "沪深300", "CSI 300"),
    ("csi500", "中证500", "CSI 500"),
    ("chinext", "创业板指", "ChiNext"),
    ("csi1000", "中证1000", "CSI 1000"),
):
    TRACE_SIGNAL_LABELS[("M1.13", _ik)] = _pack(
        (f"{_iz}走强", f"{_iz} 20日动量强势领涨", f"{_ie} UP", f"{_ie} 20D Momentum Strong"),
        (f"{_iz}参考", f"{_iz} 20日涨跌参考曲线", f"{_ie} REF", f"{_ie} 20D Return Reference"),
        (f"{_iz}走弱", f"{_iz} 20日动量偏弱承压", f"{_ie} WEAK", f"{_ie} 20D Momentum Weak"),
        (f"{_iz}破位", f"{_iz} 20日深度下挫", f"{_ie} DROP", f"{_ie} 20D Breakdown"),
    )

for _ok, _oz, _oe in (
    ("omo_net", "逆回购", "Pledged OMO"),
    ("outright_net", "买断式逆回购", "Outright Repo"),
    ("mlf_net", "MLF", "MLF"),
):
    TRACE_SIGNAL_LABELS[("M1.15", _ok)] = _pack(
        (f"{_oz}净投放", f"{_oz}当日大幅净投放", f"{_oe} INJECT", f"{_oe} Net Injection"),
        (f"{_oz}分项", f"{_oz}当日净额分项参考", f"{_oe} REF", f"{_oe} Daily Component Reference"),
        (f"{_oz}净回笼", f"{_oz}当日净回笼抽水", f"{_oe} DRAIN", f"{_oe} Net Withdrawal"),
        (f"{_oz}大回笼", f"{_oz}当日大幅净回笼", f"{_oe} TIGHT", f"{_oe} Heavy Net Withdrawal"),
    )

for _fk, _fz, _fe in (
    ("ic", "中证500 IC", "IC"),
    ("if", "沪深300 IF", "IF"),
    ("ih", "上证50 IH", "IH"),
):
    TRACE_SIGNAL_LABELS[("M2.09", _fk)] = _pack(
        (f"{_fe}升水", f"{_fz}年化基差升水（机构看多）", f"{_fe} PREM", f"{_fe} Annualized Basis Premium"),
        (f"{_fe}温和", f"{_fz}年化基差处于常规区间", f"{_fe} NORM", f"{_fe} Annualized Basis Normal"),
        (f"{_fe}深贴水", f"{_fz}年化基差深度贴水（套保承压）", f"{_fe} DISC", f"{_fe} Deep Annualized Discount"),
        (f"{_fe}极贴水", f"{_fz}年化基差极端贴水", f"{_fe} STRESS", f"{_fe} Extreme Annualized Discount"),
    )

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
