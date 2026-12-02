"""Bilingual catalog specifications for Module 1 (Broad Market) and Module 2 (Smart Money)."""

from __future__ import annotations

from stock_monitor.catalog.schema import BiText, IndicatorDocSpec, SignalPlaybook

ENTRIES_M1_M2: tuple[IndicatorDocSpec, ...] = (
    # =========================================================================
    # MODULE 1: Broad Market Internals & Valuation Anchor (M1.01 - M1.10)
    # =========================================================================
    IndicatorDocSpec(
        indicator_id="M1.01",
        module_id="broad_market",
        category="core_indicator",
        polarity="contrarian_value",
        unit="%",
        name=BiText(
            zh="全A盈利收益率减10Y国债利差 ERP（100/PE - 10Y国债）",
            en="All-A Earnings-Yield Spread / ERP (100/PE - CN10Y)",
        ),
        tagline=BiText(
            zh="衡量股票盈利收益率相对国债收益率的中长期估值背景锚——用于评估中长期条件赔率而非短线择时。",
            en="Medium-to-long-horizon valuation backdrop comparing All-A earnings yield against 10Y sovereign yields.",
        ),
        data_source=BiText(
            zh="中证指数官网直连：中证全指(000985.CSI，5,100+成分股)逐日官方 PE_TTM + 中债10年期国债到期收益率(CN10Y，850日长周期)",
            en="CSIndex Official Daily PE_TTM for CSI All-Share (000985.CSI, 5,100+ stocks) + China 10Y Treasury Yield (CN10Y, 850D history)",
        ),
        meaning=BiText(
            zh=(
                "股债风险溢价（ERP）刻画了全A官方滚动盈利收益率（100/PE_TTM）高出无风险利率（10Y国债）的补偿幅度。"
                "特别注意：在国债利率降至 1.5%~1.6% 的超低利率环境下，债牛会自然推高 ERP 读数（“相对债券便宜 ≠ 股票绝对估值处于大底”）。"
                "因此本系统采用**「股债相对利差 + 全A绝对PE分位」双门槛验证**，确保只有当股指自身估值也处于历史中低位时才发出战略抄底信号。"
            ),
            en=(
                "Equity Risk Premium (ERP) measures excess earnings yield (100/PE_TTM) over 10Y sovereign yields. "
                "Crucially, ultra-low bond yields (~1.55%) can mechanically lift ERP even when equity multiples are mid-to-high; "
                "our engine enforces a Dual-Valuation Gate requiring BOTH wide ERP AND low absolute All-A PE_TTM percentile before signaling strategic entry."
            ),
        ),
        formula=BiText(
            zh=(
                "ERP_t (%) = 100 / Official_PE_TTM(000985.CSI)_t - Yield_CN10Y_t\n"
                "Dual_Entry_Gate = (Pct_{percentile_lookback}(ERP)_t ≥ {erp_bullish_pct}%) AND (Pct_{percentile_lookback}(PE_TTM)_t ≤ {pe_bullish_max_pct}%)\n"
                "• 模块计分：0.60 × Score(ERP) + 0.40 × InverseScore(PE_TTM)，基于完整 850+ 日样本覆盖 2023–2024 熊市大底。"
            ),
            en=(
                "ERP_t (%) = 100 / Official_PE_TTM(000985.CSI)_t - Yield_CN10Y_t\n"
                "Dual_Entry_Gate = (Pct_{percentile_lookback}(ERP)_t ≥ {erp_bullish_pct}%) AND (Pct_{percentile_lookback}(PE_TTM)_t ≤ {pe_bullish_max_pct}%)\n"
                "• Module Valuation Score = 0.60 × Score(ERP) + 0.40 × InverseScore(PE_TTM) over 850+ sessions spanning 2023–2024 bear bottoms."
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="双门槛同时达标：ERP 近3年分位 ≥ {erp_bullish_pct}% **且** 中证全指官方 PE_TTM 近3年分位 ≤ {pe_bullish_max_pct}%（真历史大底高赔率区）。",
                en="Dual Gate Met: ERP 3Y Pct ≥ {erp_bullish_pct}% AND Official All-A PE_TTM 3Y Pct ≤ {pe_bullish_max_pct}% (true cycle-bottom valuation).",
            ),
            neutral=BiText(
                zh="ERP 分位处于 {erp_bearish_pct}% ~ {erp_bullish_pct}%，或 ERP ≥ {erp_bullish_pct}% 但全A自身 PE 分位 > {pe_bullish_max_pct}%（债牛低利率驱动型宽利差，宜顺势持有而非盲目抄底）。",
                en="ERP Pct between {erp_bearish_pct}%–{erp_bullish_pct}%, OR ERP ≥ {erp_bullish_pct}% while PE_TTM > {pe_bullish_max_pct}% (bond-driven spread; hold rather than bottom-fish).",
            ),
            bearish=BiText(
                zh="近3年分位 ≤ {erp_bearish_pct}%：股票相对债券昂贵、安全垫薄，警惕估值均值回归。",
                en="3Y Percentile ≤ {erp_bearish_pct}%: Equity valuation stretched vs bonds; trim beta exposure.",
            ),
            pitfall=BiText(
                zh="ERP 是慢变量“赔率指标”而非短线“择时指标”，高赔率区仍需配合 MA20 宽度或 Zweig 冲量确认右侧拐点。",
                en="ERP is a slow valuation-odds anchor, not a short-term timing trigger; pair with MA20 breadth or ZBT to confirm turnarounds.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M1.02",
        module_id="broad_market",
        category="core_indicator",
        polarity="contrarian_value",
        unit="ratio",
        name=BiText(
            zh="A股成交额修正版 TRIN（10日几何均值 & 对数TRIN）",
            en="Adjusted A-Share Arms Index / TRIN (10D Geometric Mean & Log-TRIN)",
        ),
        tagline=BiText(
            zh="剔除一字涨跌停失真后的资金流向强弱比——数值飙升代表恐慌抛售枯竭（短线见底信号）。",
            en="Limit-adjusted Arms Index comparing advancing vs declining turnover per stock; spikes mark panic capitulation.",
        ),
        data_source=BiText(
            zh="腾讯全A 5,200+只实时截面（剔除一字涨跌停与停牌股后的上涨/下跌家数与成交额）",
            en="Tencent 5,200+ All-A cross-section (advancing/declining counts & turnover excluding sealed one-word limits/halts)",
        ),
        meaning=BiText(
            zh=(
                "经典阿姆斯指数（TRIN）衡量下跌股平均成交额与上涨股平均成交额的相对强度。"
                "针对 A 股涨跌停制度，本系统专门剔除了“一字涨停/一字跌停无量锁死”导致的成交额分母失真，并对原始比值取对数后做 10 日指数平滑再还原为几何均值。"
                "TRIN > 1 说明资金集中在下跌股中恐慌宣泄；极高读数往往对应情绪冰点后的绝佳短线反弹买点。"
            ),
            en=(
                "The Arms Index (TRIN) compares volume-per-declining-issue against volume-per-advancing-issue. "
                "Adapted for China's price-limit rules, sealed one-word limit stocks are excluded so locked liquidity cannot distort turnover, "
                "and 10D EMA smoothing is performed in symmetric log-space (geometric mean). Extreme high readings mark panic selling exhaustion."
            ),
        ),
        formula=BiText(
            zh=(
                "TRIN_raw = [ (Adv_Count / Dec_Count) / (Adv_Turnover_ex_limit / Dec_Turnover_ex_limit) ]\n"
                "LogTRIN_10D = EMA_10( ln(TRIN_raw) )  ⇒  GeoTRIN_10D = exp(LogTRIN_10D)"
            ),
            en=(
                "TRIN_raw = (Adv_Issues / Dec_Issues) / (Adv_Turnover_ex_limit / Dec_Turnover_ex_limit)\n"
                "LogTRIN_10D = EMA_10( ln(TRIN_raw) )  ⇒  GeoTRIN_10D = exp(LogTRIN_10D)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="10日几何 TRIN ≥ {trin_ma10_oversold}：空头恐慌抛盘集中宣泄完毕，短线左侧超跌反弹一触即发。",
                en="10D Geo-TRIN ≥ {trin_ma10_oversold}: Panic capitulation washout; high-probability short-term oversold bounce.",
            ),
            neutral=BiText(
                zh="介于 {trin_ma10_overbought} ~ {trin_ma10_oversold}：多空资金吞吐均衡，市场处于常态博弈。",
                en="Between {trin_ma10_overbought} and {trin_ma10_oversold}: Balanced advancing/declining liquidity flow.",
            ),
            bearish=BiText(
                zh="10日几何 TRIN ≤ {trin_ma10_overbought}：追涨资金短期过度亢奋透支，警惕情绪过热回吐。",
                en="10D Geo-TRIN ≤ {trin_ma10_overbought}: Buying frenzy temporarily exhausted; watch for short-term pullback.",
            ),
            pitfall=BiText(
                zh="TRIN 方向与直觉相反：数值越大代表抛压越极端（逆向看多），数值过小反而代表短线买盘过热。",
                en="TRIN is inverted: higher values mean heavier selling pressure (contrarian bullish at extremes); very low values warn of overbought froth.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M1.03",
        module_id="broad_market",
        category="core_indicator",
        polarity="sweet_spot",
        unit="%",
        name=BiText(
            zh="全A多周期均线宽度矩阵（MA20 / MA60 / MA200占比）",
            en="All-A Moving Average Breadth Matrix (% Above MA20 / MA60 / MA200)",
        ),
        tagline=BiText(
            zh="全市场多少比例的股票真正处于短、中、长期上升趋势——戳穿“赚了指数不赚钱”的照妖镜。",
            en="Percentage of active A-shares trading above their 20D, 60D, and 200D moving averages.",
        ),
        data_source=BiText(
            zh="全A后复权日K线截面校准统计（窗口：{ma_short}日 / {ma_mid}日 / {ma_long}日）",
            en="All-A backward-adjusted daily close panel ({ma_short}D / {ma_mid}D / {ma_long}D SMA)",
        ),
        meaning=BiText(
            zh=(
                "指数容易被少数权重股护盘掩盖真实赚钱效应，而均线宽度给每只股票赋予相等的一票。"
                "MA{ma_short} 反映短期赚钱效应与情绪冰沸点，MA{ma_mid} 反映中期波段健康度，MA{ma_long}（年线宽度）界定牛熊大底色。"
                "当指数创新高但 MA20 宽度大幅回落时，即为典型的“头部缩圈顶背离”。"
            ),
            en=(
                "Cap-weighted indices can mask broad weakness when mega-caps are supported. Equal-weighted MA breadth tracks true participation: "
                "MA{ma_short} gauges short-term sentiment extremes, MA{ma_mid} tracks intermediate trend health, and MA{ma_long} defines structural bull/bear regimes."
            ),
        ),
        formula=BiText(
            zh="Breadth_MA(N)_t (%) = 100 × Count( Close_{i,t} > SMA_N(Close_i)_t ) / Active_Stocks_t  (N ∈ {{ {ma_short}, {ma_mid}, {ma_long} }})".replace("{{ ", "{").replace(" }}", "}"),
            en="Breadth_MA(N)_t (%) = 100 × Count( Close_{i,t} > SMA_N(Close_i)_t ) / Active_Stocks_t  (N ∈ {{ {ma_short}, {ma_mid}, {ma_long} }})".replace("{{ ", "{").replace(" }}", "}"),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="MA20 宽度跌破 {ma20_breadth_ice}%（全场冰点逆向抄底区），或从低位放量站回 50% 且 MA200 > 50%（主升共振）。",
                en="MA20 breadth < {ma20_breadth_ice}% (contrarian ice-bottom washout) or thrusting above 50% with MA200 > 50%.",
            ),
            neutral=BiText(
                zh="MA20 宽度处于 35% ~ 75%：市场结构良性轮动，适合精选领涨板块。",
                en="MA20 breadth between 35% and 75%: Healthy structural rotation without systemic overheating.",
            ),
            bearish=BiText(
                zh="MA20 宽度 ≥ {ma20_breadth_overheat}%：全市场普涨高潮、短期获利盘拥挤，不宜追高，宜分批兑现。",
                en="MA20 breadth ≥ {ma20_breadth_overheat}%: Universal euphoria & short-term exhaustion; avoid chasing highs.",
            ),
            pitfall=BiText(
                zh="单边熊市阴跌中 MA20 跌破 15% 后可能钝化数日，建议等宽度拐头回升站上 18%~20% 时右侧进场。",
                en="In waterfall selloffs MA20 breadth can stay <15% for several days; wait for an uptick hook back above 18-20% to enter.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M1.04",
        module_id="broad_market",
        category="core_indicator",
        polarity="momentum_up",
        unit="pts",
        name=BiText(
            zh="扩容归一化麦克连摆动指标（McClellan Oscillator）",
            en="Size-Normalized McClellan Breadth Oscillator",
        ),
        tagline=BiText(
            zh="消除 A 股历年 IPO 扩容偏差后的涨跌家数净动量——捕捉市场广度的加速与背离。",
            en="IPO-expansion-invariant net breadth momentum comparing 19D fast vs 39D slow EMA of net advances.",
        ),
        data_source=BiText(
            zh="全A每日上涨家数、下跌家数与在交易总家数（剔除停牌股）",
            en="Daily All-A advancing count, declining count, and total active issues",
        ),
        meaning=BiText(
            zh=(
                "传统麦克连指标直接用（上涨家数 - 下跌家数），但 A 股从早年两千只扩容到五千多只，绝对差值无法跨年比较。"
                "本系统先除以当日在交易总家数转化为“净涨跌比例（千分比基点）”，再取 19 日快线 EMA（10%衰减）减 39 日慢线 EMA（5%衰减）。"
                "正值且上行代表资金向全场扩散（广度加速），零轴下方顶背离则是见底先兆。"
            ),
            en=(
                "Raw Advance-Decline differences drift as listed A-share counts expand from 2,000 to 5,200+. "
                "Dividing daily net advances by active issue count before taking EMA_19 minus EMA_39 makes historical breadth momentum comparable across years."
            ),
        ),
        formula=BiText(
            zh=(
                "RANA_t = 1000 × (Adv_t - Dec_t) / Active_Total_t\n"
                "McClellan_t = EMA_19(RANA)_t - EMA_39(RANA)_t"
            ),
            en=(
                "RANA_t = 1000 × (Adv_t - Dec_t) / Active_Total_t\n"
                "McClellan_t = EMA_19(RANA)_t - EMA_39(RANA)_t"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="从深负值区（<-60）向上金叉零轴，或指数新低而指标底背离抬升：广度动量正式转多。",
                en="Upward zero-line crossover from deep negative (< -60) or bullish divergence against index lows.",
            ),
            neutral=BiText(
                zh="在 -30 ~ +30 零轴附近窄幅摆动：存量结构分化行情，指数缺乏单边合力。",
                en="Oscillating between -30 and +30 around zero: Range-bound rotational tape.",
            ),
            bearish=BiText(
                zh="指数仍在拉升但麦克连指标连续下穿零轴（广度顶背离）：少数权重掩护多数个股派发。",
                en="Bearish divergence (index rising while McClellan rolls below zero): Narrowing leadership distribution.",
            ),
            pitfall=BiText(
                zh="震荡市零轴反复穿越信号较碎，重在观察极值拐点与“指数 vs 广度”的顶底背离。",
                en="Zero-crossings whipsaw in choppy sideways markets; focus on extreme reversals and index divergences.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M1.05",
        module_id="broad_market",
        category="core_indicator",
        polarity="momentum_up",
        unit="%",
        name=BiText(
            zh="全A创60日/250日新高减新低净占比（NH-NL%）",
            en="Net New Highs minus New Lows % (60D & 250D)",
        ),
        tagline=BiText(
            zh="统计突破季度/年度高点的真强势股净比例——验证主升浪突破含金量与熊市阴跌尾声。",
            en="Net share of stocks hitting 60D/250D highs minus lows; confirms breakout conviction vs breakdown cascades.",
        ),
        data_source=BiText(
            zh="全A个股后复权收盘价滚动 60 日（季度）与 250 日（年度）极值对比",
            en="All-A backward-adjusted daily closes compared against trailing 60D & 250D highs/lows",
        ),
        meaning=BiText(
            zh=(
                "创 60 日/250 日新高意味着该股解放了过去一个季度乃至一整年的全部套牢盘，是最硬核的多头趋势证明；"
                "反之创新低代表破位寻底。NH-NL% 持续为正且扩张，说明领涨阵营不断壮大；持续深度为负则说明破位股蔓延，需严守防守仓位。"
            ),
            en=(
                "Stocks making 60D/250D highs have cleared all overhead supply from the past quarter/year. "
                "Positive expanding NH-NL% confirms genuine bull-market leadership expansion; persistent negative readings warn of broad breakdown cascades."
            ),
        ),
        formula=BiText(
            zh="NH_NL(W)_t (%) = 100 × [ Count(Close_{i,t} ≥ Max_W(Close_i)) - Count(Close_{i,t} ≤ Min_W(Close_i)) ] / Active_Stocks_t  (W ∈ {60, 250})",
            en="NH_NL(W)_t (%) = 100 × [ Count(Close_{i,t} ≥ Max_W(Close_i)) - Count(Close_{i,t} ≤ Min_W(Close_i)) ] / Active_Stocks_t  (W ∈ {60, 250})",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="60日与250日 NH-NL% 同步转正并稳步走扩（> +3%）：多头突破具备扎实基本盘支撑。",
                en="Both 60D and 250D NH-NL% turn positive and expand (> +3%): Broad breakout confirmation.",
            ),
            neutral=BiText(
                zh="在 -2% ~ +2% 之间徘徊：市场处于箱体震荡，突破股与破位股数量大体抵消。",
                en="Hovering between -2% and +2%: Box-range equilibrium with limited follow-through.",
            ),
            bearish=BiText(
                zh="深度负值（< -8%）说明破位下跌潮蔓延；但若跌至 <-20% 后迅速收窄，常为恐慌出清尖底。",
                en="Deeply negative (< -8%) signals breakdown cascade; sharp contraction from <-20% often marks a capitulation spike low.",
            ),
            pitfall=BiText(
                zh="刚走出熊市底部初期，250日新高天然滞后，应优先观察更灵敏的 60 日 NH-NL% 是否率先转正。",
                en="Early in a bear-to-bull reversal, 250D highs lag naturally; watch the faster 60D NH-NL% first.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M1.06",
        module_id="broad_market",
        category="core_indicator",
        polarity="sweet_spot",
        unit="%",
        name=BiText(
            zh="全A自由流通换手率 & Amihud非流动性冲击",
            en="All-A Free-Float Turnover Rate & Amihud Illiquidity",
        ),
        tagline=BiText(
            zh="一手看全市场交投冷暖（地量见地价/天量见天价），一手看单位资金砸盘的价格冲击成本（微观流动性枯竭度）。",
            en="Pairs macro trading velocity (free-float turnover %) with micro price-impact fragility (Amihud ILLIQ).",
        ),
        data_source=BiText(
            zh="中证全指(000985)全A日成交额 + 腾讯全A自由流通市值汇总 + 个股日收益率/成交额截面",
            en="All-A daily turnover (000985.CSI), aggregated free-float market cap, and stock |return|/turnover panel",
        ),
        meaning=BiText(
            zh=(
                "用总市值算换手率会被大股东限售股与央国企长期沉淀股严重稀释，因此必须使用**自由流通市值换手率**度量真实交投温度：地量对应无人问津的底部区域，天量对应筹码剧烈交换的情绪顶部。"
                "同时搭配诺奖经典的 **Amihud 非流动性指标**（每亿元成交引发的涨跌幅绝对值）：当 Amihud 飙升时，说明盘口买盘深度消失，极少量卖单就能引发暴跌（如微盘股流动性危机）。"
            ),
            en=(
                "Free-float turnover accurately measures active trading velocity without state-owned locked-share dilution: drought levels mark apathy bottoms, "
                "while extreme spikes mark speculative blow-offs. Paired with Amihud Illiquidity (|Return| per 100M RMB volume), spikes expose order-book fragility."
            ),
        ),
        formula=BiText(
            zh=(
                "FreeFloat_Turnover_t (%) = 100 × Total_Amount_t / Total_FreeFloat_MV_t\n"
                "Amihud_ILLIQ_t = Median_i [ SMA_20( |Ret_{i,t}| / (Amount_{i,t} / 10^8) ) ]"
            ),
            en=(
                "FreeFloat_Turnover_t (%) = 100 × Total_Amount_t / Total_FreeFloat_MV_t\n"
                "Amihud_ILLIQ_t = Median_i [ SMA_20( |Ret_{i,t}| / (Amount_{i,t} / 10^8) ) ]"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="自由流通换手率萎缩至 ≤ {turnover_ice}%（地量冰点），且 Amihud 未出现失控飙升：卖盘彻底枯竭，左侧布局良机；或温和放量至 2.2%~3.8% 健康推升。",
                en="Free-float turnover ≤ {turnover_ice}% (apathy floor) with stable Amihud, or healthy expansion in the 2.2%–3.8% sweet spot.",
            ),
            neutral=BiText(
                zh="自由流通换手率介于 2.0% ~ 4.2%，Amihud 处于近3年中低分位：市场流动性充裕稳健。",
                en="Turnover between 2.0% and 4.2% with normal Amihud depth: Healthy market liquidity.",
            ),
            bearish=BiText(
                zh="换手率 ≥ {turnover_overheat}%（天量过热筹码派发），或缩量急跌伴随 Amihud 飙升 >85% 分位（流动性挤兑风险）。",
                en="Turnover ≥ {turnover_overheat}% (speculative blow-off) or Amihud surging >85th pct (liquidity vacuum squeeze).",
            ),
            pitfall=BiText(
                zh="区分“缩量磨底”与“无量阴跌挤兑”的关键就在 Amihud：磨底时波动小、Amihud 低；挤兑时小单砸跌停、Amihud 暴增。",
                en="Separate quiet bottoming from liquidity crises via Amihud: quiet bottoms have low volatility & low ILLIQ; crises spike ILLIQ.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M1.07",
        module_id="broad_market",
        category="core_indicator",
        polarity="inverse_risk",
        unit="%",
        name=BiText(
            zh="全A前5%成交额集中度 & 个股平均相关性",
            en="Top 5% Turnover Concentration & Mean Pairwise Correlation",
        ),
        tagline=BiText(
            zh="监测市场是否陷入“极致抱团虹吸”或“全场同涨同跌的系统性踩踏”。",
            en="Detects extreme liquidity crowding in top 5% stocks and macro-driven lockstep correlation spikes.",
        ),
        data_source=BiText(
            zh="全A实时成交额排序前5%股票合计占比 + 核心跨市值样本股 {corr_window} 日收益率相关系数矩阵均值",
            en="Top 5% A-shares share of total daily turnover + {corr_window}D rolling mean pairwise return correlation",
        ),
        meaning=BiText(
            zh=(
                "**前5%成交集中度**衡量全市场资金是否过度拥挤在极少数人气龙头里：当全A不到 5%（约260只）的股票吸走了近一半成交额时，其余 95% 股票必然失血阴跌，且抱团股一旦瓦解极易引发多杀多。"
                "**个股平均相关性**衡量分散化是否有效：正常结构市相关性在 0.25~0.45；若飙升至 >0.60，说明宏观恐慌主导全场无差别抛售，选股 Alpha 暂时失效。"
            ),
            en=(
                "Top 5% Turnover Concentration tracks whether ~260popular names are starving the remaining 95% of liquidity. "
                "Mean Pairwise Correlation gauges systemic lockstep behavior: spikes above 0.60 indicate macro panic where stock-picking alpha vanishes."
            ),
        ),
        formula=BiText(
            zh=(
                "Top5Pct_Conc_t (%) = 100 × Sum_{i ∈ Top 5%}(Amount_{i,t}) / Total_Amount_t\n"
                "PairwiseCorr_t = Mean_{i < j}( Corr_{corr_window}(Ret_i, Ret_j) )"
            ),
            en=(
                "Top5Pct_Conc_t (%) = 100 × Sum_{i ∈ Top 5%}(Amount_{i,t}) / Total_Amount_t\n"
                "PairwiseCorr_t = Mean_{i < j}( Corr_{corr_window}(Ret_i, Ret_j) )"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="前5%集中度处于 34%~42% 温和区，且个股相关性在 0.25~0.40：资金分布均匀，个股选股与哑铃轮动环境极佳。",
                en="Top-5% concentration in 34%–42% and pairwise correlation in 0.25–0.40: Fertile stock-selection & rotation environment.",
            ),
            neutral=BiText(
                zh="集中度 42% ~ {top5_conc_crowded}%：主线龙头适度聚集但尚未造成全场失血。",
                en="Concentration between 42% and {top5_conc_crowded}%: Active thematic leadership without systemic crowding.",
            ),
            bearish=BiText(
                zh="前5%集中度 ≥ {top5_conc_crowded}%（极致抱团虹吸预警），或个股平均相关性突破 0.60（系统性同跌踩踏）。",
                en="Top-5% concentration ≥ {top5_conc_crowded}% (crowded huddling warning) or pairwise correlation > 0.60 (systemic lockstep selloff).",
            ),
            pitfall=BiText(
                zh="大盘蓝筹放量护盘日也可能推高前5%集中度，需结合模块三 TMT 拥挤度分辨是“题材抱团过热”还是“国家队托底”。",
                en="Mega-cap stabilization days can also lift Top-5% share; cross-check M3.17 TMT crowding to distinguish theme mania from state support.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M1.08",
        module_id="broad_market",
        category="core_indicator",
        polarity="sweet_spot",
        unit="%",
        name=BiText(
            zh="融资买入占比、融资净买额、宽基ETF份额流向 & 炸板率",
            en="Margin Buy Ratio, Margin Net Buy, Broad ETF Share Flow & Broken-Board Rate",
        ),
        tagline=BiText(
            zh="分列两融杠杆交易热度、宽基ETF真实份额申赎金额（亿元）与当日涨停炸板率。",
            en="Separately tracks margin purchase ratio/net buy (100M RMB), broad ETF share net creation (100M RMB), and broken limit-up rate.",
        ),
        data_source=BiText(
            zh="东方财富两融数据中心(RZMRE/RZJME，T+1因果对齐) + 腾讯核心宽基ETF流通份额变动 + 腾讯全A涨跌停实时截面",
            en="EastMoney SSE/SZSE Margin disclosures (T+1 causal) + Tencent Broad ETF share changes + Live All-A limit-up cross-section",
        ),
        meaning=BiText(
            zh=(
                "**融资买入额占全A成交比例**是 A 股最具代表性的高风险偏好杠杆温度计：低于 {margin_buy_cold}% 说明杠杆资金彻底躺平（底部特征），高于 {margin_buy_hot}% 说明散户加速追高加杠杆（阶段过热）。"
                "同时结合**涨停炸板率**（曾触及涨停但收盘未封死的比例）：炸板率飙升代表高标接力资金被闷杀、短线情绪退潮。"
            ),
            en=(
                "Margin purchases as a % of All-A turnover directly measure retail leveraged risk appetite (<{margin_buy_cold}% = washed-out apathy; >{margin_buy_hot}% = leveraged euphoria). "
                "Paired with the Broken Limit-Up Rate, spikes reveal failed breakout chasing and speculative bull traps."
            ),
        ),
        formula=BiText(
            zh=(
                "Margin_Buy_Ratio_t (%) = 100 × Margin_Purchase_Amount_t / Total_All_A_Amount_t\n"
                "Broken_Limit_Rate_t (%) = 100 × Broken_LimitUp_Count_t / Touched_LimitUp_Count_t"
            ),
            en=(
                "Margin_Buy_Ratio_t (%) = 100 × Margin_Purchase_Amount_t / Total_All_A_Amount_t\n"
                "Broken_Limit_Rate_t (%) = 100 × Broken_LimitUp_Count_t / Touched_LimitUp_Count_t"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="融资买入占比 ≤ {margin_buy_cold}% 后企稳回升（杠杆出清见底），或温和处于 7.5%~9.5% 且炸板率 < 30%（良性接力）。",
                en="Margin buy ratio ≤ {margin_buy_cold}% stabilizing (de-leveraging complete) or healthy 7.5%–9.5% with broken-limit rate < 30%.",
            ),
            neutral=BiText(
                zh="融资买入占比 7.0% ~ 10.2%，炸板率 25% ~ 40%：情绪中性常态。",
                en="Margin buy ratio 7.0%–10.2% and broken-limit rate 25%–40%: Normal risk appetite.",
            ),
            bearish=BiText(
                zh="融资买入占比 ≥ {margin_buy_hot}% **且** 炸板率 ≥ {broken_limit_warn}%：杠杆情绪见顶叠加高位派发炸板，短线高危减仓信号！",
                en="Margin buy ratio ≥ {margin_buy_hot}% AND broken-limit rate ≥ {broken_limit_warn}%: Leveraged blow-off with heavy distribution.",
            ),
            pitfall=BiText(
                zh="两融官方数据通常 T+1 披露（盘中沿用前一交易日因果对齐值，绝不伪造当日未公布值），炸板率则为盘中实时截面。",
                en="Official margin totals publish T+1 (causally forward-filled intraday), whereas limit-up & broken-board counts update live intraday.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M1.09",
        module_id="broad_market",
        category="core_indicator",
        polarity="inverse_risk",
        unit="ratio",
        name=BiText(
            zh="华泰牛熊指标（20日波动率 / 20日换手率比值）",
            en="Huatai Bull-Bear Indicator (20D Realized Vol / 20D Turnover Ratio)",
        ),
        tagline=BiText(
            zh="经典机构牛熊分水岭——度量“单位换手率承受的波动惩罚”，低位代表放量稳步走牛，高位代表缩量剧震走熊。",
            en="Classic institutional regime gauge: ratio of 20D return volatility to 20D turnover; low = liquid bull, high = fragile bear.",
        ),
        data_source=BiText(
            zh="中证全指/沪深300日收益率 20 日标准差 ÷ 全A自由流通换手率 20 日均值",
            en="20D standard deviation of broad index daily returns divided by 20D mean All-A free-float turnover",
        ),
        meaning=BiText(
            zh=(
                "源于华泰金工经典牛熊周期模型，本质是宏观版的微观结构摩擦指标：**分子是波动率（分歧与恐慌），分母是换手率（承接力与资金充裕度）**。"
                "牛市中增量资金踊跃承接（分母大）、指数稳步推升（分子适中），比值持续走低；"
                "熊市或流动性枯竭期成交低迷（分母萎缩）、一点利空就暴跌急弹（分子放大），比值大幅飙升。"
            ),
            en=(
                "Derived from Huatai Quant's classic bull-bear model, it divides 20D return volatility (friction/fear) by 20D turnover (liquidity absorption). "
                "In liquid bull trends, strong turnover absorbs volatility (low ratio); in illiquid bear drops, thin volume suffers violent swings (high ratio)."
            ),
        ),
        formula=BiText(
            zh="BullBear_Ratio_t = Std_{realized_vol_window}(Ret_Broad)_t / Mean_{realized_vol_window}(Turnover_Rate)_t",
            en="BullBear_Ratio_t = Std_{realized_vol_window}(Ret_Broad)_t / Mean_{realized_vol_window}(Turnover_Rate)_t",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="近3年分位 ≤ 30% 且趋势向下：充裕换手稳步消化分歧，典型增量资金牛市环境。",
                en="3Y Percentile ≤ 30% and trending lower: High liquidity smoothly absorbing volatility (bullish regime).",
            ),
            neutral=BiText(
                zh="近3年分位 30% ~ 75%：存量震荡平衡态。",
                en="3Y Percentile 30%–75%: Balanced存量/stock-market liquidity regime.",
            ),
            bearish=BiText(
                zh="近3年分位 ≥ 80% 急剧抬头：缩量暴跌、承接力衰竭，进入防御减仓模式。",
                en="3Y Percentile ≥ 80% spiking upward: Thin-volume whipsaws and deteriorating market depth; shift defensive.",
            ),
            pitfall=BiText(
                zh="疯牛最高潮若出现“天量暴涨暴跌”（分子波动率增速反超分母换手率），该指标也会提前拐头向上发出见顶预警！",
                en="At blow-off tops when wild intraday swings outpace even record volume, this ratio hooks up early to warn of distribution.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M1.10",
        module_id="broad_market",
        category="core_indicator",
        polarity="momentum_up",
        unit="%",
        name=BiText(
            zh="Zweig宽度冲量（ZBT）& 250日麦克连累积指数",
            en="Zweig Breadth Thrust (ZBT) & 250D McClellan Summation Index",
        ),
        tagline=BiText(
            zh="捕捉熊转牛初期罕见的“十日暴力普涨冲量”点火信号，以及年度级别广度累积水位。",
            en="Detects rare institutional bull-kickoff breadth thrusts (ZBT > 61.5%) alongside cumulative 250D breadth trend.",
        ),
        data_source=BiText(
            zh="全A每日上涨/下跌家数 10日指数均值（ZBT）与归一化麦克连摆动值 250日滚动累加",
            en="10D EMA of advancing/(advancing+declining) ratio + 250D rolling sum of normalized McClellan oscillator",
        ),
        meaning=BiText(
            zh=(
                "马丁·茨威格（Martin Zweig）提出的 **ZBT 宽度冲量** 是全球量化界公认胜率最高的大级别底部点火信号之一："
                "当上涨家数占比的 10 日 EMA 在短短 10 个交易日内从极度超卖（<40%）暴力拉升冲破 **61.5%** 时，证明场外踏空大资金正不计成本扫货建仓，往往预示一轮中级以上牛市开启。"
                "附带的 **250日麦克连累积指数** 则反映过去一年全市场广度净积累是正和还是负和。"
            ),
            en=(
                "Martin Zweig's Breadth Thrust (ZBT) tracks the 10D EMA of Advancing / (Advancing + Declining) issues. "
                "A rapid surge from oversold (<40%) to ≥61.5% within 10 sessions signals overwhelming institutional buying urgency that historically initiates major bull legs."
            ),
        ),
        formula=BiText(
            zh=(
                "ZBT_t (%) = 100 × EMA_10[ Adv_t / (Adv_t + Dec_t) ]\n"
                "Thrust_Triggered = (ZBT_t ≥ 61.5%) AND (Min_{k=1..10}(ZBT_{t-k}) ≤ 40.0%)\n"
                "McClellan_Sum_250D_t = Sum_{k=0..249}( McClellan_{t-k} )"
            ),
            en=(
                "ZBT_t (%) = 100 × EMA_10[ Adv_t / (Adv_t + Dec_t) ]\n"
                "Thrust_Triggered = (ZBT_t ≥ 61.5%) AND (Min_{k=1..10}(ZBT_{t-k}) ≤ 40.0%)\n"
                "McClellan_Sum_250D_t = Sum_{k=0..249}( McClellan_{t-k} )"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="触发 ZBT 冲量（10日内从 <40% 跃升突破 61.5%），或 ZBT > 55% 且 250日累积指数在零轴上方扩张：果断右侧重仓进攻。",
                en="ZBT Thrust triggered (<40% to ≥61.5% within 10D) or ZBT > 55% with positive rising 250D Summation.",
            ),
            neutral=BiText(
                zh="ZBT 处于 43% ~ 57%：常态震荡，无极端冲量信号。",
                en="ZBT between 43% and 57%: Normal market cadence.",
            ),
            bearish=BiText(
                zh="ZBT 跌破 38% 且 250日麦克连累积指数持续下探：空头宣泄主导（但也正在为下一次冲量蓄势）。",
                en="ZBT < 38% with falling 250D Summation: Bearish breadth dominance (setting up oversold conditions).",
            ),
            pitfall=BiText(
                zh="真正的 ZBT 冲量一年可能只出现 0~2 次，不触发属于常态；一旦在熊市末期触发，切忌因恐高而过早卖飞。",
                en="True ZBT thrusts are rare (0–2 times per year); when one fires out of a major low, avoid selling prematurely.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M1.11",
        module_id="broad_market",
        category="core_indicator",
        polarity="sweet_spot",
        unit="%",
        name=BiText(
            zh="全A融资存量占流通市值比（RZYEZB）& 5日净流入冲量",
            en="All-A Margin Balance / Circulating Cap Ratio & 5D Net Flow",
        ),
        tagline=BiText(
            zh="补齐 M1.08 仅看当日流量的盲区——用流通市值归一化刻画全市场存量杠杆水位与连环去杠杆脆弱度（严格 T+1 早盘因果对齐）。",
            en="Measures stock-level leverage fragility normalized by circulating market cap, strictly aligned to T+1 morning exchange disclosures.",
        ),
        data_source=BiText(
            zh="东方财富沪深京两融汇总表（RPTA_RZRQ_LSHJ：RZYE / LTSZ / RZJME，严格按 T+1 早盘披露时点滞后对齐）",
            en="Official SSE/SZSE/BSE margin summary via EastMoney (RZYE, RZYEZB, RZJME), strictly lagged to T+1 morning publication",
        ),
        meaning=BiText(
            zh=(
                "与反映当日追涨冲动的“融资买入占比（M1.08）”不同，**融资余额占A股流通市值比（RZYEZB）**衡量的是留在场内的**存量杠杆总水位**，且分母使用流通市值自动消除了A股长期扩容漂移。\n"
                "• **高位踩踏机理**：历史上最剧烈的多杀多往往发生在存量杠杆处于近3年 **≥ {margin_cap_crowded_pct}%** 高分位、同时5日融资净买入转负或指数跌破20日均线的拐点；\n"
                "• **底部出清机理**：当存量占比回落至近3年 **≤ {margin_cap_cold_pct}%** 低位时，代表场内浮筹杠杆已被迫割肉还钱出清，下行强平盘枯竭。"
            ),
            en=(
                "Unlike daily margin purchase turnover share (M1.08 flow), Margin Balance / Circulating Cap (RZYEZB) captures cumulative leveraged overhang normalized for market-cap expansion. "
                "3Y percentiles ≥ {margin_cap_crowded_pct}% paired with stalling prices or negative 5D net flows warn of forced de-leveraging cascades; ≤ {margin_cap_cold_pct}% signals washed-out leverage."
            ),
        ),
        formula=BiText(
            zh=(
                "Margin_Cap_Ratio_T (%) = RZYEZB_{t < T} = 100 × Margin_Balance_{t < T} / Circulating_Market_Cap_{t < T}\n"
                "Margin_Net_5D_T (亿元) = Sum_{k=0..4}( RZJME_{t-k} )   [t 为 T 日 15:00 前已披露的最新交易日 T-1]"
            ),
            en=(
                "Margin_Cap_Ratio_T (%) = RZYEZB_{t < T} = 100 × Margin_Balance_{t < T} / Circulating_Market_Cap_{t < T}\n"
                "Margin_Net_5D_T (100M RMB) = Sum_{k=0..4}( RZJME_{t-k} )   [strictly obs_date < T]"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="近3年分位 ≤ {margin_cap_cold_pct}%：存量杠杆深度出清，强平踩踏风险极低，具备中线左侧赔率。",
                en="3Y percentile ≤ {margin_cap_cold_pct}%: Leveraged overhang washed out; low forced-liquidation risk.",
            ),
            neutral=BiText(
                zh="近3年分位介于 {margin_cap_cold_pct}% ~ {margin_cap_crowded_pct}%：存量杠杆温和匹配市场容量。",
                en="3Y percentile between {margin_cap_cold_pct}% and {margin_cap_crowded_pct}%: Balanced stock leverage.",
            ),
            bearish=BiText(
                zh="近3年分位 ≥ {margin_cap_crowded_pct}%（若叠加指数跌破MA20或5日净买入转负则升级为去杠杆风控警报）：严防高杠杆连环负反馈。",
                en="3Y percentile ≥ {margin_cap_crowded_pct}% (escalated to Exit Alert if index < MA20 or 5D net flow < 0): High de-leveraging risk.",
            ),
            pitfall=BiText(
                zh="两融终值在次一交易日（T+1）08:45 左右披露，系统严格执行 obs_date < T 对齐防未来函数；同时刻意剔除 2024 年暂停转融券后断崖失真的“融券余额”指标。",
                en="Disclosed at T+1 ~08:45 CST (strictly aligned obs_date < T). Short-selling balance (RQYE) is intentionally excluded due to 2024 regulatory lending suspension.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M1.12",
        module_id="broad_market",
        category="core_indicator",
        polarity="sweet_spot",
        unit="Tn",
        name=BiText(
            zh="全A日总成交额（万亿元）& 5D/20D 均量比",
            en="All-A Daily Turnover (Trillion RMB) & 5D/20D Volume Ratio",
        ),
        tagline=BiText(
            zh="还原 A 股交易员最直观的盘感锚点——「今天成交了多少万亿、比昨天放缩量多少亿、站没站上 20 日均量」，盘中自动按 U 型分时曲线折算全天预计量。",
            en="Restores the primary nominal liquidity anchor (Trillion RMB + DoD delta + 5D/20D volume ratios), with empirical U-curve full-day projection during live sessions.",
        ),
        data_source=BiText(
            zh="中证全指（000985.CSI）全A真实日成交额（index_bars.amount，零额外接口请求）+ 沪深240分钟经验U型成交进度曲线",
            en="CSI All-Share (000985.CSI) total RMB turnover series (zero extra API calls) + empirical 240-minute A-share U-curve intraday schedule",
        ),
        meaning=BiText(
            zh=(
                "M1.06 自由流通换手率消除了多年扩容漂移，适合跨周期统计分位；但在日常盯盘中，**名义全A总成交额（如 1.0 万亿枯水线、1.5 万亿活跃线、2.0~2.5 万亿沸腾线）与较昨日放缩量（±千亿元）**仍是判断增量资金进出最直接的标尺。\n"
                "• **盘中防失真折算**：若在交易时段（09:30–14:59）查看，直接拿半天已成交额对比昨日全天会误判为「暴缩数千亿」；系统内置沪深经验 U 型分时累积权重（如早盘 11:30 午休约占全天 **60%**），实时折算**预计全天成交额**参与均量比计算，15:00 收盘后自动切换为精确终值。\n"
                "• **不重复计权原则**：模块一综合评分已计入剔除扩容漂移的 M1.06 换手率，故 M1.12 专注提供名义规模与 5D/20D 均量比参考，避免在总分中对同一成交额分子重复加权。"
            ),
            en=(
                "While M1.06 Free-Float Turnover normalizes multi-year market-cap expansion for statistical scoring, A-share practitioners rely heavily on nominal Trillion-RMB thresholds (e.g., 1.0T dry line, 1.5T active line, >2.0T climax) and 20D Volume Ratios. "
                "During live trading hours (09:30–14:59 CST), an empirical 240-minute U-curve schedule (e.g., 11:30 lunch ≈ 60% cumulative volume) projects full-day turnover so midday snapshots never trigger false shrinkage alerts. Post-close (≥15:00 CST), exact final turnover is used."
            ),
        ),
        formula=BiText(
            zh=(
                "Eff_Turnover_T (万亿) = Actual_Amt_T / (10^12 × CumFrac_CST)  [盘中 09:30–14:59] ; 否则 Actual_Amt_T / 10^12\n"
                "Delta_Prev (亿元) = (Eff_Turnover_T - Actual_Turnover_{T-1}) × 10000\n"
                "Vol_Ratio_20D = Eff_Turnover_T / Mean_{k=0..19}( Eff_Turnover_{T-k} )"
            ),
            en=(
                "Eff_Turnover_T (Tn RMB) = Actual_Amt_T / (10^12 × CumFrac_CST)  [intraday 09:30–14:59 CST] ; else Actual_Amt_T / 10^12\n"
                "Delta_Prev (100M RMB) = (Eff_Turnover_T - Actual_Turnover_{T-1}) × 10000\n"
                "Vol_Ratio_20D = Eff_Turnover_T / Mean_{k=0..19}( Eff_Turnover_{T-k} )"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="两种积极情形：① 地量惜售衰竭（20日均量比 ≤ 0.68x 且近3年分位 ≤ 30%）；② 指数站稳 MA20 上方且温和放量（20日均量比 1.15x ~ 1.65x）。",
                en="Two constructive regimes: (1) Dry-volume seller exhaustion (20D Vol Ratio ≤ 0.68x & 3Y pct ≤ 30%); (2) Healthy breakout expansion above MA20 (20D Vol Ratio 1.15x–1.65x).",
            ),
            neutral=BiText(
                zh="20日均量比介于 0.70x ~ 1.15x：存量资金正常轮动，重点关注哑铃内部结构高低切。",
                en="20D Vol Ratio between 0.70x and 1.15x: Steady stock-liquidity rotation.",
            ),
            bearish=BiText(
                zh="天量剧烈换手预警（20日均量比 ≥ 1.65x 且近3年分位 ≥ 88%）：短期筹码博弈白热化，警惕巨震分歧。",
                en="Climax churn warning (20D Vol Ratio ≥ 1.65x & 3Y pct ≥ 88%): Crowded turnover exhaustion risk.",
            ),
            pitfall=BiText(
                zh="重大政策突发利好下午开盘脉冲放量时，经验 U 型分时曲线可能略低估或高估尾盘斜率，一切收盘定案信号以 15:00 终值为准。",
                en="Sudden midday policy shocks can skew intraday U-curve pacing; treat intraday projections as live pacing estimates and rely on 15:00 CST final prints for EOD execution.",
            ),
        ),
    ),
    # =========================================================================
    # MODULE 2: Futures & Options Smart Money Radar (M2.09 - M2.17)
    # =========================================================================
    IndicatorDocSpec(
        indicator_id="M2.09",
        module_id="smart_money",
        category="core_indicator",
        polarity="sweet_spot",
        unit="%",
        name=BiText(
            zh="中金所 IH/IF/IC/IM 分红修正年化基差率",
            en="CFFEX IH/IF/IC/IM Dividend-Adjusted Annualized Basis (%)",
        ),
        tagline=BiText(
            zh="剥离成分股分红自然贴水后，透视量化私募中性对冲盘与期货多空的真实预期。",
            en="True futures premium/discount across mega-cap (IH/IF) to small-cap (IC/IM) after stripping seasonal dividend drag.",
        ),
        data_source=BiText(
            zh="中金所 IH(上证50)/IF(沪深300)/IC(中证500)/IM(中证1000) 当月合约新浪行情 + 现货指数与分红率修正",
            en="Sina CFFEX front-month futures (IH/IF/IC/IM) vs spot indices adjusted for expected dividend yield & DTE",
        ),
        meaning=BiText(
            zh=(
                "股指期货到期前若遇到 5~7 月成分股密集分红除息，期货价格天然低于现货，直接算（期货-现货）会把正常分红当成“空头砸盘”。"
                "本系统扣除剩余期限内的预期分红率后计算**真实年化基差率**，尤其重点监测代表中小盘弹性的 **IM（中证1000）基差**："
                "当 IM 出现极端深贴水（如 <-12%）时，空头套保成本极高，一旦企稳极易引发暴力逼空修复；反之大幅升水代表期货多头过热抢跑。"
            ),
            en=(
                "Raw futures basis is distorted during May–July dividend ex-dates because futures price in post-dividend index levels. "
                "Adjusting for expected remaining dividend yield reveals true hedging pressure—especially on small-cap IM (CSI 1000), "
                "where extreme discounts (< {im_deep_discount_ann_pct}%) create coiled short-covering springs while premiums signal speculative froth."
            ),
        ),
        formula=BiText(
            zh=(
                "Expected_Spot_ExDiv = Spot_t × [ 1 - DivYield_Ann × (DTE / 365) ]\n"
                "Ann_Basis_t (%) = 100 × [ (Futures_t - Expected_Spot_ExDiv) / Spot_t ] × (365 / max(DTE, 3))"
            ),
            en=(
                "Expected_Spot_ExDiv = Spot_t × [ 1 - DivYield_Ann × (DTE / 365) ]\n"
                "Ann_Basis_t (%) = 100 × [ (Futures_t - Expected_Spot_ExDiv) / Spot_t ] × (365 / max(DTE, 3))"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="IH/IF 维持温和正基差（0% ~ +3% 机构顺势做多）或 IM 跌至 ≤ {im_deep_discount_ann_pct}% 极端深贴水后收敛拐头（贴水修复弹性极大）。",
                en="Mild positive basis on IH/IF (0% to +3%) or IM rebounding from extreme discount ≤ {im_deep_discount_ann_pct}%.",
            ),
            neutral=BiText(
                zh="IM 年化基差在 -8% ~ 0%（国内雪球与量化中性产品常态对冲贴水区间）。",
                en="IM annualized basis between -8% and 0% (normal market-neutral hedging carry range in China).",
            ),
            bearish=BiText(
                zh="IM 罕见冲至 ≥ +{im_squeeze_premium_ann_pct}% 大幅升水（投机多头逼空过热易回吐），或破位初期贴水急速走阔。",
                en="IM surging ≥ +{im_squeeze_premium_ann_pct}% into speculative premium (exhaustion risk) or basis widening sharply on breakdowns.",
            ),
            pitfall=BiText(
                zh="临近交割日（倒数2天内）剩余天数 DTE 极小会放大年化乘数噪音，系统已自动切换至下月主力合约并对 DTE 设 3 日下限保护。",
                en="Near expiration (DTE ≤ 2), tiny denominators inflate annualized math; our engine auto-rolls to next-month contracts and floors DTE at 3.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M2.10",
        module_id="smart_money",
        category="core_indicator",
        polarity="momentum_up",
        unit="%",
        name=BiText(
            zh="股指期货跨期期限结构斜率（远季 - 当月）",
            en="Index Futures Term Structure Slope (Far Quarter minus Front Month)",
        ),
        tagline=BiText(
            zh="对比远季合约与当月合约价差——看聪明钱对未来一个季度中长期走势比眼下更乐观还是更悲观。",
            en="Annualized spread between far-quarter and front-month index futures; gauges medium-term institutional conviction.",
        ),
        data_source=BiText(
            zh="中金所 IF / IM 远季合约与当月主力合约收盘价及到期日跨度",
            en="CFFEX IF & IM far-quarter vs front-month contract prices and calendar DTE span",
        ),
        meaning=BiText(
            zh=(
                "当月合约反映眼下短线资金交锋，远季合约则反映机构对未来 3~6 个月的中期定价。"
                "若跨期斜率走陡（远季贴水明显浅于当月，甚至远季升水），说明机构认为短期下跌只是暂时的、中期看涨；"
                "若远季贴水反而比当月更深（深度 Backwardation 下沉），说明长线对冲盘在持续锁定远期下行风险。"
            ),
            en=(
                "Comparing far-quarter against front-month contracts isolates medium-term institutional expectations from near-term noise. "
                "A flattening/steepening upward slope indicates confidence in medium-term recovery, whereas deepening far-quarter discounts warn of structural hedging."
            ),
        ),
        formula=BiText(
            zh="Term_Slope_Ann_t (%) = 100 × [ (Futures_Far_t - Futures_Front_t) / Spot_t ] × [ 365 / max(DTE_Far - DTE_Front, 15) ]",
            en="Term_Slope_Ann_t (%) = 100 × [ (Futures_Far_t - Futures_Front_t) / Spot_t ] × [ 365 / max(DTE_Far - DTE_Front, 15) ]",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="期限斜率由深度负值快速抬升转正（Contango 修复）：中长线资金率先在远月合约建多单锁仓。",
                en="Slope inflecting upward toward zero/positive (Contango repair): Medium-term bulls accumulating far-dated exposure.",
            ),
            neutral=BiText(
                zh="斜率维持在 -6% ~ -1% 温和贴水常态。",
                en="Slope steady in the normal -6% to -1% structural carry band.",
            ),
            bearish=BiText(
                zh="斜率快速下沉跌破 -10%（远季大幅深贴水）：机构密集加挂远期空单对冲系统性风险。",
                en="Slope plunging below -10%: Heavy institutional far-month short hedging.",
            ),
            pitfall=BiText(
                zh="每年 5~7 月分红季若远季横跨除息月而当月未跨，原始跨期价差会自然下移，建议结合 M2.09 分红修正基差同看。",
                en="In May–July, if far-quarter spans dividend ex-dates while front-month does not, raw spreads dip seasonally; cross-check M2.09.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M2.11",
        module_id="smart_money",
        category="core_indicator",
        polarity="regime_compass",
        unit="score",
        name=BiText(
            zh="期指 持仓量(OI) × 价格 × 基差 三维共振状态",
            en="Futures Open Interest (OI) × Price × Basis 3D Resonance",
        ),
        tagline=BiText(
            zh="分辨行情是“真金白银增仓主升”、“空头回补假反弹”还是“恐慌增仓杀跌”。",
            en="Classifies futures microstructure into Long Buildup, Short Covering, Long Liquidation, or Panic Shorting.",
        ),
        data_source=BiText(
            zh="中金所 IF / IM 连续合约总持仓量(OI)5日变化、价格5日变化与基差变化",
            en="5D changes in CFFEX IF/IM aggregate Open Interest (OI), price, and annualized basis",
        ),
        meaning=BiText(
            zh=(
                "单看涨跌不知真假，加入**持仓量（Open Interest，场内真金白银未平仓合约总数）**与**基差变化**才能看清主力底牌：\n"
                "1. **增仓上行 + 基差走强** = 多头主动进攻建仓（最健康主升浪）；\n"
                "2. **减仓上行 + 贴水急收** = 空头止损平仓推升（逼空修复，持续性取决于后续有无新多接力）；\n"
                "3. **增仓下跌 + 贴水恶化** = 空头主动砸盘建仓（最危险主跌浪，严禁盲目接飞刀）；\n"
                "4. **减仓下跌** = 多头止损离场尾声（离见底不远）。"
            ),
            en=(
                "Combining 5D price direction, Open Interest (OI) expansion/contraction, and basis shifts decodes institutional intent:\n"
                "• OI↑ + Price↑ + Basis↑ = Genuine Long Buildup (strongest trend);\n"
                "• OI↓ + Price↑ = Short-Covering Rally;\n"
                "• OI↑ + Price↓ + Basis↓ = Aggressive Short Attack (dangerous); \n"
                "• OI↓ + Price↓ = Long Liquidation washout (nearing exhaustion)."
            ),
        ),
        formula=BiText(
            zh="State_t = f( sign(Δ_5D Price), sign(Δ_5D OI), sign(Δ_5D Basis) )  → 映射为三维共振得分 [0, 100]",
            en="State_t = f( sign(Δ_5D Price), sign(Δ_5D OI), sign(Δ_5D Basis) )  → Mapped to 3D Resonance Score [0, 100]",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="多头增仓主升（OI↑ 价↑ 基差走强），或急跌末期出现大幅减仓止跌（空头获利了结/多头出清完毕）。",
                en="Bullish Long Buildup (OI↑ Price↑ Basis↑) or capitulation OI flush stabilizing at lows.",
            ),
            neutral=BiText(
                zh="减仓小幅反弹或窄幅缩仓整理：存量平仓博弈。",
                en="Mild short-covering bounce or flat OI consolidation.",
            ),
            bearish=BiText(
                zh="增仓破位杀跌（OI↑ 价↓ 基差走弱）：空头主力持续加码，下跌动能尚未释放完毕。",
                en="Bearish Short Buildup (OI↑ Price↓ Basis↓): Active institutional shorting/hedging wave underway.",
            ),
            pitfall=BiText(
                zh="季月交割周移仓换月会导致单合约持仓骤降，本系统汇总品种多合约/主力连续口径以降低换月扰动。",
                en="Expiration-week contract rolls cause single-contract OI drops; watch aggregate/continuous OI across roll weeks.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M2.12",
        module_id="smart_money",
        category="core_indicator",
        polarity="inverse_risk",
        unit="%",
        name=BiText(
            zh="中金所前20会员净空单占比 & 日内投机度（Vol/OI）",
            en="CFFEX Top-20 Member Net Short Ratio & Intraday Speculation (Vol/OI)",
        ),
        tagline=BiText(
            zh="直接透视中信、国泰君安、海通等头部机构席位的净空头水位与日内高频投机过热度。",
            en="Tracks CFFEX official Top-20 institutional seat net short positioning alongside Volume/OI turnover heat.",
        ),
        data_source=BiText(
            zh="中金所官网每日盘后 XML 龙虎榜前20席位多空持仓数据 + 期指总成交量/持仓量(Vol/OI)",
            en="CFFEX official daily Top-20 member long/short XML disclosures + daily Volume / Open Interest ratio",
        ),
        meaning=BiText(
            zh=(
                "中金所每日公布前 20 大期货席位多空持仓。由于机构天然用股指期货做套期保值，前20席位常年处于**净空单**状态（绝对数为负是常态，关键看**边际分位变化**！）。"
                "当净空单占比飙升至近3年极值时，说明机构套保防空情绪紧绷到极点；"
                "附带的 **日内投机度（成交量/持仓量 Vol/OI）** 若超过 {speculation_vol_oi_warn}，说明日内高频短炒资金压倒了隔夜配置资金，盘面波动将显著放大。"
            ),
            en=(
                "CFFEX discloses Top-20 institutional member positions daily. Because institutions hedge physical equity books via index futures, "
                "a structural net short is normal—what matters is its 3Y percentile! Alongside it, Volume/OI > {speculation_vol_oi_warn} warns of excessive intraday churning."
            ),
        ),
        formula=BiText(
            zh=(
                "Net_Short_Ratio_t (%) = 100 × (Top20_Short_OI_t - Top20_Long_OI_t) / Total_OI_t\n"
                "Speculation_Degree_t = Futures_Daily_Volume_t / Futures_Open_Interest_t"
            ),
            en=(
                "Net_Short_Ratio_t (%) = 100 × (Top20_Short_OI_t - Top20_Long_OI_t) / Total_OI_t\n"
                "Speculation_Degree_t = Futures_Daily_Volume_t / Futures_Open_Interest_t"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="前20席位净空单占比持续回落（多席位加多/空席位减空），且日内投机度温和（0.5 ~ 1.0）。",
                en="Top-20 net short ratio declining (institutional short covering / long additions) with calm Vol/OI (0.5–1.0).",
            ),
            neutral=BiText(
                zh="净空单占比处于近3年 25% ~ 80% 常态套保区间。",
                en="Net short ratio within 25th–80th 3Y percentile normal hedging corridor.",
            ),
            bearish=BiText(
                zh="净空单占比突破近3年 {net_short_extreme_pct}% 极值，或日内投机度 ≥ {speculation_vol_oi_warn}：对冲空压沉重或日内博弈过热。",
                en="Net short ratio ≥ {net_short_extreme_pct}th pct or Vol/OI ≥ {speculation_vol_oi_warn}: Heavy institutional hedging or overheated churning.",
            ),
            pitfall=BiText(
                zh="切勿把“前20席位净空单>0”直接当成机构看空砸盘——私募中性与ETF做市商天然持空单对冲现货多头，必须看近3年分位变化！",
                en="Never interpret raw Net Short > 0 as naked bearishness; market-makers & market-neutral funds hold structural short hedges—always read the 3Y percentile.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M2.13",
        module_id="smart_money",
        category="core_indicator",
        polarity="inverse_risk",
        unit="corr",
        name=BiText(
            zh="股债40日滚动相关性（沪深300 vs 30年国债TL）& 曲线形态",
            en="40D Stock-Bond Correlation (CSI 300 vs 30Y Treasury Futures TL) & Yield Curve",
        ),
        tagline=BiText(
            zh="哑铃策略与股债对冲的“生命线”——一旦股债正相关且同步下跌，立即拉响最高级别流动性危机警报！",
            en="Lifeline of Barbell diversification: detects dangerous 'Stock-Bond Double-Kill' liquidity squeezes when correlation turns positive during selloffs.",
        ),
        data_source=BiText(
            zh="沪深300指数 + 中金所30年期国债期货(TL)/10年期(T) + 中债10Y与30Y期限利差",
            en="CSI 300 daily returns + CFFEX 30Y Treasury Futures (TL) + CN30Y-CN10Y yield curve slope",
        ),
        meaning=BiText(
            zh=(
                "正常宏观环境下，增长预期驱动市场时**股债呈负相关（跷跷板效应）**：股市跌时国债涨，哑铃里的国债与红利能完美对冲回撤。"
                "但当爆发**系统性流动性危机、赎回负反馈或资金面剧烈收紧**时，机构被迫“卖股又卖债换现金”，股债相关性跳升为显著正相关且同步下跌（**股债双杀 Double-Kill**）——这是看板唯一会一票否决权益仓位、建议退守 75% 短债/货币现金垫的极端风控指标！"
            ),
            en=(
                "Under normal growth shocks, stocks and 30Y bonds are negatively correlated (natural hedge). "
                "When systemic liquidity squeezes or redemption cascades hit, institutions liquidate BOTH equities and long bonds for cash—turning correlation positive while both fall ('Double-Kill'), triggering our top-priority Cash Defense override."
            ),
        ),
        formula=BiText(
            zh=(
                "Corr_SB_t = Corr_{corr_window}( Ret_CSI300, Ret_TL30Y )_t\n"
                "Double_Kill_Alert = (Corr_SB_t ≥ {stock_bond_pos_corr}) AND (Ret_20D(CSI300) < -3%) AND (Ret_20D(TL) < -0.8%)"
            ),
            en=(
                "Corr_SB_t = Corr_{corr_window}( Ret_CSI300, Ret_TL30Y )_t\n"
                "Double_Kill_Alert = (Corr_SB_t ≥ {stock_bond_pos_corr}) AND (Ret_20D(CSI300) < -3%) AND (Ret_20D(TL) < -0.8%)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="股债相关性 ≤ {stock_bond_neg_corr}（健康负相关跷跷板）：股债对冲与科技-红利哑铃轮动效率最高。",
                en="Correlation ≤ {stock_bond_neg_corr} (healthy negative seesaw): Optimal Barbell diversification & risk-parity environment.",
            ),
            neutral=BiText(
                zh="相关性在 {stock_bond_neg_corr} ~ +{stock_bond_pos_corr} 之间，且未触发双杀：温和流动性充裕环境（偶尔股债双牛）。",
                en="Correlation between {stock_bond_neg_corr} and +{stock_bond_pos_corr} without joint drawdown: Benign liquidity (occasional stock-bond twin rally).",
            ),
            bearish=BiText(
                zh="相关性 ≥ +{stock_bond_pos_corr} 且股债 20 日同步下跌（触发股债双杀警报）：立即降权益仓位，退守短久期货币/短融避险！",
                en="Correlation ≥ +{stock_bond_pos_corr} WITH simultaneous 20D equity & bond drops (Double-Kill!): Cut equity beta and shelter in short-duration cash.",
            ),
            pitfall=BiText(
                zh="央行大幅降准降息初期也可能出现“股债同涨”带来的正相关，这是良性流动性泛滥，因此公式严格区分了“双牛正相关”与“双杀正相关”。",
                en="Monetary easing can cause benign 'twin-bull' positive correlation; our engine strictly checks joint negative returns before firing Double-Kill.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M2.14",
        module_id="smart_money",
        category="core_indicator",
        polarity="momentum_up",
        unit="%",
        name=BiText(
            zh="工业品/沪金比、商品近月升水占比 & 热卷/螺纹比",
            en="Industrial/Gold Ratio, Commodity Backwardation % & HC/RB Manufacturing Ratio",
        ),
        tagline=BiText(
            zh="从大宗商品真金白银的现货供需定价里，验证实体经济复苏成色（制造业 vs 地产基建 vs 避险黄金）。",
            en="Real-economy macro pulse from Chinese commodity futures: Copper-Industrial/Gold appetite, spot tightness, and manufacturing (HC) vs property (RB).",
        ),
        data_source=BiText(
            zh="上期所/大商所/郑商所/广期所 13 大主力商品期货（沪铜CU、沪金AU、热卷HC、螺纹RB、焦煤JM、原油SC、工业硅SI等）",
            en="13 domestic SHFE/DCE/CZCE/GFEX commodity futures (CU, AU, HC, RB, JM, J, SC, SI, AL, FG, SA, MA, TA)",
        ),
        meaning=BiText(
            zh=(
                "股票容易讲故事，但大宗商品现货商不会撒谎：\n"
                "1. **工业品指数 / 沪金（NHCI/AU）**：走强代表全球与国内实体需求改善压倒避险情绪，利好顺周期与权益总水位；\n"
                "2. **商品近月升水占比（Backwardation %）**：近月比远月贵说明当下现货库存紧缺、下游真实抢货；\n"
                "3. **热卷 / 螺纹比（HC/RB）**：热卷用于汽车家电出口高端制造，螺纹用于传统地产基建，比值上行印证新质制造业强于旧地产链。"
            ),
            en=(
                "Commodity markets reflect physical inventory truth:\n"
                "1. Industrial Index / Gold (NHCI/AU) rising confirms growth optimism over safe-haven hoarding;\n"
                "2. Backwardation % (front > far) proves physical spot tightness;\n"
                "3. Hot-Rolled Coil / Rebar (HC/RB) tracks manufacturing/export strength relative to traditional real estate."
            ),
        ),
        formula=BiText(
            zh=(
                "Ind_Gold_Ratio_t = Synthetic_NHCI_t / SHFE_Gold(AU)_t\n"
                "Backwardation_Pct_t (%) = 100 × Count(Front_Price_c > Far_Price_c) / N_Commodities\n"
                "Mfg_Prop_Ratio_t = HotRolledCoil(HC)_t / Rebar(RB)_t"
            ),
            en=(
                "Ind_Gold_Ratio_t = Synthetic_NHCI_t / SHFE_Gold(AU)_t\n"
                "Backwardation_Pct_t (%) = 100 × Count(Front_Price_c > Far_Price_c) / N_Commodities\n"
                "Mfg_Prop_Ratio_t = HotRolledCoil(HC)_t / Rebar(RB)_t"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="工业品/沪金比走强 + 近月升水品种占比 ≥ {commodity_back_bullish_pct}%：实体补库景气度高，盈利分子端对股市形成强支撑。",
                en="Rising Industrial/Gold ratio + Backwardation share ≥ {commodity_back_bullish_pct}%: Strong physical restocking supporting corporate earnings.",
            ),
            neutral=BiText(
                zh="升水品种占比 35% ~ {commodity_back_bullish_pct}%，热卷/螺纹比平稳：宏观弱复苏结构市（更利好科技-红利哑铃两端而非顺周期中间层）。",
                en="Backwardation 35%–{commodity_back_bullish_pct}%: Tepid macro growth (historically ideal for Tech+Dividend Barbell over mid-cap cyclicals!).",
            ),
            bearish=BiText(
                zh="工业品/沪金比破位大跌且商品全面远月升水（现货滞销累库）：通缩与盈利下修压力加大，红利端需避开煤炭石油周期股。",
                en="Collapsing Industrial/Gold ratio with broad Contango inventory glut: Deflationary pressure; avoid cyclical resource traps.",
            ),
            pitfall=BiText(
                zh="注意哑铃策略的妙处：宏观弱复苏时顺周期白马难涨，恰恰是“硬科技看产业趋势 + 红利看低利率高股息”哑铃策略跑赢全场的最佳温床！",
                en="Key Barbell insight: Weak commodity macro hurts traditional cyclicals, which is precisely when Tech (secular growth) + Dividend (bond proxy) outperform!",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M2.15",
        module_id="smart_money",
        category="core_indicator",
        polarity="sweet_spot",
        unit="%",
        name=BiText(
            zh="沪深300期权隐波（iVIX）、认沽认购比（PCR）& 25D偏度",
            en="CSI 300 ETF Option (510300) ATM iVIX, Volume PCR & 25-Delta Skew",
        ),
        tagline=BiText(
            zh="期权真金白银买保险的价格——看恐慌指数 iVIX 是否见顶、期权大户是在抢买虚值看涨还是抢买暴跌保护伞。",
            en="Option market fear & greed gauge from real-time 510300 ETF Greeks: ATM implied volatility, Put/Call ratio, and 25-Delta risk-reversal skew.",
        ),
        data_source=BiText(
            zh="上交所华泰柏瑞沪深300ETF期权(510300)全行权价实时隐含波动率(IV)、Delta 与成交量持仓量",
            en="SSE 510300 ETF Options live T-quote chain (exact exchange/Sina Greeks: Delta, IV, Volume, OI)",
        ),
        meaning=BiText(
            zh=(
                "期权市场聚集了最敏锐的机构与波动率交易员：\n"
                "1. **平值隐含波动率（ATM iVIX）**：市场对未来30天波动的定价。暴跌末期 iVIX 冲天回落往往是恐慌出清的铁底；牛市逼空时“指数涨+隐波涨（量价波齐升）”则是主升浪特征；\n"
                "2. **认沽/认购成交比（PCR）**：极高值（>1.25）代表过度买沽恐慌（逆向看多），极低值（<0.65）代表狂热抢购看涨期权；\n"
                "3. **25-Delta 偏度（Call_25D_IV - Put_25D_IV）**：正偏度飙升说明资金疯狂抢购虚值看涨彩票（FOMO情绪）。"
            ),
            en=(
                "Options price forward tail risks directly:\n"
                "1. ATM iVIX: Panic spikes followed by crush mark major bottoms; low iVIX complacency precedes breakouts;\n"
                "2. Put/Call Ratio (PCR): High (>1.25) = contrarian fear floor; very low (<0.65) = call-chasing euphoria;\n"
                "3. 25-Delta Skew (IV_25D_Call - IV_25D_Put): Positive skew shows aggressive upside lottery call bidding."
            ),
        ),
        formula=BiText(
            zh=(
                "iVIX_ATM = Mean_IV( |Delta| ≈ 0.50 Call & Put )\n"
                "Volume_PCR = Sum(Put_Volume) / Sum(Call_Volume)\n"
                "Skew_25D = IV(Call, Delta ≈ +0.25) - IV(Put, Delta ≈ -0.25)"
            ),
            en=(
                "iVIX_ATM = Mean_IV( |Delta| ≈ 0.50 Call & Put )\n"
                "Volume_PCR = Sum(Put_Volume) / Sum(Call_Volume)\n"
                "Skew_25D = IV(Call, Delta ≈ +0.25) - IV(Put, Delta ≈ -0.25)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="急跌后 iVIX 冲高至 >85% 分位拐头回落 + PCR > 1.15（恐慌买沽见底）；或底部突破初期 Skew_25D 由负转正温和走高。",
                en="Post-selloff iVIX peaking >85th pct and rolling down with PCR > 1.15 (fear climax), or Skew_25D turning positive on early breakouts.",
            ),
            neutral=BiText(
                zh="iVIX 处于 14% ~ 21%，PCR 在 0.75 ~ 1.05，偏度接近 0：期权定价平稳中性。",
                en="iVIX in 14%–21%, PCR in 0.75–1.05, Skew near 0: Balanced option pricing.",
            ),
            bearish=BiText(
                zh="高位大涨后 iVIX 突破 30% + PCR < 0.60 + 25D 正偏度极度飙升（全员抢购末日看涨彩票，短期见顶回落概率极大）。",
                en="After sharp rallies: iVIX > 30% + PCR < 0.60 + extreme positive 25D Call Skew (retail call-buying mania exhaustion).",
            ),
            pitfall=BiText(
                zh="A 股牛市急涨时也会出现“隐波与指数同涨”（不同于美股 VIX 跌才涨），因此必须结合偏度方向判断是“暴涨逼空波”还是“暴跌恐慌波”。",
                en="Unlike US VIX, China iVIX spikes during BOTH panic crashes and parabolic call-buying squeezes; always check 25D Skew sign to distinguish them.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M2.16",
        module_id="smart_money",
        category="core_indicator",
        polarity="momentum_up",
        unit="%",
        name=BiText(
            zh="跨时段离岸先行锚（富时A50、恒生科技 & 离岸人民币USD/CNH）",
            en="Offshore Lead Composite (SGX FTSE A50, Hang Seng Tech & USD/CNH)",
        ),
        tagline=BiText(
            zh="外资对中国资产的24小时定价体温计——汇率升值 + 恒科与A50领涨是北向与海外长钱回流的先行军。",
            en="Offshore foreign-capital thermometer combining SGX A50 futures, HK Hang Seng Tech, and inverse USD/CNH汇率 momentum.",
        ),
        data_source=BiText(
            zh="新交所富时中国A50指数期货(CHA50CFD) + 港股恒生科技指数(HSTECH) + 离岸人民币汇率(USDCNH)，严格UTC因果对齐",
            en="SGX FTSE China A50 (CHA50CFD), HK Hang Seng Tech (HSTECH), and offshore USD/CNH (UTC-causally aligned)",
        ),
        meaning=BiText(
            zh=(
                "港股与离岸市场没有涨跌停限制且直接反映全球宏观基金对中国资产的态度：\n"
                "• **离岸人民币（USD/CNH 下降 = 人民币升值）**：人民币升值往往伴随外资回流大盘核心资产与港股科技；\n"
                "• **恒生科技（HSTECH）与 A50 期货**：按港交所 16:00 与新交所 17:00 收盘时间戳严格因果对齐（15:00 决策截面绝不前视），主卡展示与模块计分统一采用 5 日离岸合成收益率。"
            ),
            en=(
                "Offshore China assets enforce HKEX 16:00 and SGX 17:00 UTC causal cutoffs (no 15:00 lookahead), scoring and displaying the unified 5D offshore return composite."
            ),
        ),
        formula=BiText(
            zh="Offshore_Composite_5D (%) = 0.60 × Ret_5D(HSTECH) + 0.40 × Ret_5D(A50)   (辅助监控 USD/CNH 汇率水平)",
            en="Offshore_Composite_5D (%) = 0.60 × Ret_5D(HSTECH) + 0.40 × Ret_5D(A50)   (paired with USD/CNH level)",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="离岸合成动量 > +1.5%（人民币升值即 USD/CNH 走低，同时恒科与 A50 放量上攻）：外资做多共振，利好核心资产与科技。",
                en="Composite 5D momentum > +1.5% (RMB appreciating with rising A50 & HSTECH): Strong foreign risk-on tailwind.",
            ),
            neutral=BiText(
                zh="合成动量在 -1.5% ~ +1.5% 之间：外围情绪中性，以内资结构博弈为主。",
                en="Composite between -1.5% and +1.5%: Neutral offshore backdrop; domestic flows dominate.",
            ),
            bearish=BiText(
                zh="合成动量 < -2.0%（离岸人民币快速贬值突破关键关口 + 恒科领跌）：外资阶段性避险流出，压制大盘指数高度。",
                en="Composite < -2.0% (rapid RMB depreciation + HSTECH selloff): Offshore risk-off headwind capping index upside.",
            ),
            pitfall=BiText(
                zh="系统严格遵守跨时区 UTC 收盘时间戳因果对齐，历史回溯时绝不偷看当日 A 股 15:00 收盘后才发生的欧美夜盘涨跌。",
                en="All cross-market series enforce strict UTC close-timestamp causal alignment so historical backtests never peek into post-15:00 CST overnight moves.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M2.17",
        module_id="smart_money",
        category="core_indicator",
        polarity="momentum_up",
        unit="%",
        name=BiText(
            zh="中美10年期国债利差（CN10Y - 因果对齐US10Y）",
            en="China-US 10Y Sovereign Yield Spread (CN10Y minus Causal US10Y)",
        ),
        tagline=BiText(
            zh="决定全球跨境资本流向与成长股折现率（DCF分母）的宏观总阀门——倒挂收窄利好科技估值扩张。",
            en="Macro cross-border capital & DCF discount-rate anchor; narrowing inversion relieves FX pressure and boosts growth multiples.",
        ),
        data_source=BiText(
            zh="东方财富数据中心中债10年期国债收益率(CN10Y) + 美国10年期国债收益率(US10Y，T-1因果对齐至A股交易日)",
            en="China 10Y Treasury Yield (CN10Y) minus T-1 UTC-aligned US 10Y Treasury Yield (US10Y)",
        ),
        meaning=BiText(
            zh=(
                "中美 10Y 利差是跨境套息资金与汇率压力的底层锚，同时美债 10Y 收益率是全球科技成长股的估值分母。\n"
                "• 当美债利率见顶回落、**中美利差倒挂收窄（读数向上回升）**时，国内降息空间打开、外资流出压力骤减，A/H 股硬科技估值弹性最大；\n"
                "• 当美债利率飙升导致**倒挂急剧加深**时，全球成长股杀估值，此时哑铃策略应向低波高股息防守端倾斜。"
            ),
            en=(
                "The CN10Y - US10Y spread governs cross-border carry pressure while US10Y sets the global tech valuation discount rate. "
                "Narrowing inversion (rising spread) eases FX headwinds and expands domestic tech multiples; widening inversion favors Dividend Defense."
            ),
        ),
        formula=BiText(
            zh="CN_US_Spread_t (%) = Yield_CN10Y_t - Yield_US10Y_{t_causal}   (其中 t_causal 为 A股收盘前已确定的最新美债收盘值)",
            en="CN_US_Spread_t (%) = Yield_CN10Y_t - Yield_US10Y_{t_causal}   (where t_causal is the latest closed US session prior to 15:00 CST)",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="20日利差变化 Δ_20D > +0.15%（美债收益率快速回落、倒挂收窄）：全球流动性宽松窗口，利好硬科技估值修复。",
                en="20D spread change > +0.15% (US10Y retreating, inversion narrowing): Global liquidity tailwind for Hard Tech.",
            ),
            neutral=BiText(
                zh="利差窄幅横盘波动（20日变化在 -0.15% ~ +0.15%）：海外利率锚处于稳态。",
                en="20D spread change within ±0.15%: Stable external rate environment.",
            ),
            bearish=BiText(
                zh="20日利差急跌 < -0.20%（美债收益率急升抽水）：警惕外资重仓股与高估值成长股承受分母端杀估值压力。",
                en="20D spread change < -0.20% (US10Y spike): Global duration headwind; tilt toward Dividend Low-Vol defense.",
            ),
            pitfall=BiText(
                zh="若利差走低是因为“国内利率大幅下行而美债不动”（国内宽货币资产荒），虽然利差读数变负，但对国内红利低波与30Y国债反而是巨大利好！",
                en="If spread drops because CN10Y falls domestically while US10Y is flat, domestic 'asset famine' actually strongly benefits CSI Dividend & 30Y Bonds!",
            ),
        ),
    ),
)
