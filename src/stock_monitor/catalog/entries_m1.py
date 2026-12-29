"""Bilingual indicator specifications for Module 1 (Broad Market)."""

from __future__ import annotations

from stock_monitor.catalog.schema import BiText, IndicatorDocSpec, SignalPlaybook

ENTRIES_M1: tuple[IndicatorDocSpec, ...] = (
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
        unit="x",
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
                "针对 A 股涨跌停制度，本系统专门剔除了“一字涨停/一字跌停无量锁死”导致的成交额分母失真，并对原始比值取自然对数后做 10 日算术均值再取指数还原为精确的 10 日几何均值（消除算术平均的詹森不等式上偏）。"
                "TRIN > 1 说明资金集中在下跌股中恐慌宣泄；极高读数往往对应情绪冰点后的绝佳短线反弹买点。"
            ),
            en=(
                "The Arms Index (TRIN) compares volume-per-declining-issue against volume-per-advancing-issue. "
                "Adapted for China's price-limit rules, sealed one-word limit stocks are excluded so locked liquidity cannot distort turnover, "
                "and 10D SMA smoothing is performed in symmetric log-space (exact 10D geometric mean). Extreme high readings mark panic selling exhaustion."
            ),
        ),
        formula=BiText(
            zh=(
                "TRIN_raw = [ (Adv_Count / Dec_Count) / (Adv_Turnover_ex_limit / Dec_Turnover_ex_limit) ]\n"
                "LogTRIN_10D = SMA_10( ln(TRIN_raw) )  ⇒  GeoTRIN_10D = exp(LogTRIN_10D)"
            ),
            en=(
                "TRIN_raw = (Adv_Issues / Dec_Issues) / (Adv_Turnover_ex_limit / Dec_Turnover_ex_limit)\n"
                "LogTRIN_10D = SMA_10( ln(TRIN_raw) )  ⇒  GeoTRIN_10D = exp(LogTRIN_10D)"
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
            zh="全A总流通市值换手率 & Amihud非流动性冲击",
            en="All-A Total Float Turnover Rate & Amihud Illiquidity",
        ),
        tagline=BiText(
            zh="一手看全市场交投冷暖（地量见地价/天量见天价），一手看单位资金砸盘的价格冲击成本（微观流动性枯竭度）。",
            en="Pairs macro trading velocity (total float turnover %) with micro price-impact fragility (Amihud ILLIQ).",
        ),
        data_source=BiText(
            zh="中证全指(000985)全A日成交额 + A股总流通市值（东财 LTSZ / 腾讯 p[44]）+ 个股日收益率/成交额截面",
            en="All-A daily turnover (000985.CSI), total float market cap (EastMoney LTSZ / Tencent p[44]), and stock |return|/turnover panel",
        ),
        meaning=BiText(
            zh=(
                "用总市值算换手率会被限售股稀释，因此采用 **A股总流通市值换手率** 度量市场交投冷暖：地量对应低迷底部区域，放量天量对应筹码剧烈交换的情绪高位。"
                "说明：当前口径未剔除持股 >5% 的大股东长期锁仓股份，数值通常约为券商狭义自由流通换手率的 0.5 倍。"
                "同时搭配诺奖经典的 **Amihud 非流动性指标**（每亿元成交引发的涨跌幅绝对值）：当 Amihud 飙升时，说明盘口买盘深度消失，极少量卖单就能引发暴跌（如微盘股流动性危机）。"
            ),
            en=(
                "Total float turnover tracks broad trading velocity normalized by total float market cap (EastMoney LTSZ / Tencent p[44]): drought levels mark apathy bottoms, "
                "while extreme spikes mark speculative blow-offs. Note: this series does not exclude >5% long-term strategic/major shareholder stakes, so readings are typically ~0.5x broker narrow free-float turnover. "
                "Paired with Amihud Illiquidity (|Return| per 100M RMB volume), spikes expose order-book fragility."
            ),
        ),
        formula=BiText(
            zh=(
                "Float_Turnover_t (%) = 100 × Total_Amount_t / Total_Float_MV_t\n"
                "Amihud_ILLIQ_Idx_t = 100 × Median_i [ |Ret_i,t| / (Amount_i,t / 10^8) ]"
            ),
            en=(
                "Float_Turnover_t (%) = 100 × Total_Amount_t / Total_Float_MV_t\n"
                "Amihud_ILLIQ_Idx_t = 100 × Median_i [ |Ret_i,t| / (Amount_i,t / 10^8) ]"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="总流通市值换手率萎缩至 ≤ {turnover_ice}%（地量冰点），且 Amihud 未出现失控飙升：卖盘彻底枯竭，左侧布局良机；或温和放量至 1.4%~2.3% 健康推升。",
                en="Total float turnover ≤ {turnover_ice}% (apathy floor) with stable Amihud, or healthy expansion in the 1.4%–2.3% sweet spot.",
            ),
            neutral=BiText(
                zh="总流通市值换手率介于 {turnover_ice}% ~ {turnover_overheat}%，Amihud 处于近3年中低分位：市场流动性充裕稳健。",
                en="Total float turnover between {turnover_ice}% and {turnover_overheat}% with normal Amihud depth: Healthy market liquidity.",
            ),
            bearish=BiText(
                zh="换手率 ≥ {turnover_overheat}%（天量过热筹码派发），或缩量急跌伴随 Amihud 飙升 ≥ 92% 分位（流动性挤兑风险）。",
                en="Turnover ≥ {turnover_overheat}% (speculative blow-off) or Amihud surging ≥ 92nd pct (liquidity vacuum squeeze).",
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
            zh="全A帕累托成交分层（前5% / 前10% / 10%-50%中坚 / 后50%长尾）& 个股相关性",
            en="All-A Pareto Turnover Structure (Top 5% / Top 10% / 10%-50% Mid / Bottom 50% Tail) & Pairwise Corr",
        ),
        tagline=BiText(
            zh="以 100% 完备截面（前10% + 10%-50% + 后50% = 100%）监测头部虹吸、中坚层承接与长尾失血及全场同跌踩踏。",
            en="100%-partition cross-section (Top 10% + 10%-50% Mid + Bottom 50% = 100%) tracking siphon, mid-tier depth & lockstep panic.",
        ),
        data_source=BiText(
            zh="全A每日5,200+只活跃股票成交额排序前5%/前10%/10%-50%中坚层/后50%长尾占比 + 全市场 {corr_window} 日收益率相关系数均值",
            en="Daily sorted 5,200+ active A-share Top 5% / Top 10% / 10%-50% Mid / Bottom 50% turnover shares + {corr_window}D mean pairwise correlation",
        ),
        meaning=BiText(
            zh=(
                "**帕累托全市场 100% 成交分层**将全部活跃 A 股按日成交额精确划分为互不重叠的三段（`前10% + 10%-50%中坚 + 后50%长尾 = 100%`，并内嵌展示 `前5%核心`）："
                "当前5%（约260只）突破 48%、10%-50%中坚层（约2,080只）被压缩至 <25%、或后50%（约2,600只）萎缩至 <7.5% 时，说明少数人气票严重抽干中腰部与长尾流动性，抱团瓦解极易引发多杀多。"
                "**个股平均相关性**衡量分散化是否有效：正常结构市相关性在 0.25~0.45；若飙升至 >0.60，说明宏观恐慌主导全场无差别抛售，选股 Alpha 暂时失效。"
            ),
            en=(
                "Complete 100%-partition Pareto Concentration (`Top 10% + 10%-50% Mid-Tier + Bottom 50% Tail == 100%`, with `Top 5%` nested inside `Top 10%`) "
                "measures cross-market liquidity siphon and mid-tier hollowing-out regardless of sector or cap tier. "
                "Mean Pairwise Correlation gauges systemic lockstep behavior: spikes above 0.60 indicate macro panic where stock-picking alpha vanishes."
            ),
        ),
        formula=BiText(
            zh=(
                "TopK_Conc_t (%) = 100 × Sum_{i ∈ Top K%}(Amount_{i,t}) / Total_Amount_t  (K ∈ {5, 10})\n"
                "Mid10_50_Share_t (%) = 100 - Top10_Conc_t - Bottom50_Share_t\n"
                "Bottom50_Share_t (%) = 100 × Sum_{i ∈ Bottom 50%}(Amount_{i,t}) / Total_Amount_t\n"
                "PairwiseCorr_t = Mean_{i < j}( Corr_{corr_window}(Ret_i, Ret_j) )"
            ),
            en=(
                "TopK_Conc_t (%) = 100 × Sum_{i ∈ Top K%}(Amount_{i,t}) / Total_Amount_t  (K ∈ {5, 10})\n"
                "Mid10_50_Share_t (%) = 100 - Top10_Conc_t - Bottom50_Share_t\n"
                "Bottom50_Share_t (%) = 100 × Sum_{i ∈ Bottom 50%}(Amount_{i,t}) / Total_Amount_t\n"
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
            zh="东方财富两融数据中心(RZMRE/RZJME，T+1因果对齐) + 上交所官方宽基ETF 5年历史份额(6只沪市ETF；2026-12起含2只深市ETF实时份额) + 腾讯全A涨跌停实时截面",
            en="EastMoney SSE/SZSE Margin disclosures (T+1 causal) + SSE official 5Y broad ETF share archive (6 .SH ETFs; +2 .SZ live from Dec 2026) + Live All-A limit-up cross-section",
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
        unit="x",
        name=BiText(
            zh="华泰牛熊指标（20日波动率 / 20日换手率比值）",
            en="Huatai Bull-Bear Indicator (20D Realized Vol / 20D Turnover Ratio)",
        ),
        tagline=BiText(
            zh="经典机构牛熊分水岭——度量“单位换手率承受的波动惩罚”，低位代表放量稳步走牛，高位代表缩量剧震走熊。",
            en="Classic institutional regime gauge: ratio of 20D return volatility to 20D turnover; low = liquid bull, high = fragile bear.",
        ),
        data_source=BiText(
            zh="中证全指/沪深300日收益率 20 日标准差 ÷ 全A总流通市值换手率 20 日均值",
            en="20D standard deviation of broad index daily returns divided by 20D mean All-A total float turnover",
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
            zh="BullBear_Ratio_t = [ 100 × Std_{realized_vol_window}(Ret_Broad)_t × sqrt(252) ] / SMA_{realized_vol_window}(Float_Turnover_%)_t",
            en="BullBear_Ratio_t = [ 100 × Std_{realized_vol_window}(Ret_Broad)_t × sqrt(252) ] / SMA_{realized_vol_window}(Float_Turnover_%)_t",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="近3年分位 ≤ 25% 且趋势向下：充裕换手稳步消化分歧，典型增量资金牛市环境。",
                en="3Y Percentile ≤ 25% and trending lower: High liquidity smoothly absorbing volatility (bullish regime).",
            ),
            neutral=BiText(
                zh="近3年分位 25% ~ 85%：存量震荡平衡态。",
                en="3Y Percentile 25%–85%: Balanced stock-market liquidity regime.",
            ),
            bearish=BiText(
                zh="近3年分位 ≥ 85% 急剧抬头：缩量暴跌、承接力衰竭，进入防御减仓模式。",
                en="3Y Percentile ≥ 85% spiking upward: Thin-volume whipsaws and deteriorating market depth; shift defensive.",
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
                "Thrust_Triggered = (ZBT_t ≥ 61.5%) AND (Min_10D(ZBT) ≤ 40.0%)\n"
                "McClellan_Sum_250D_t = 1000 + Sum_250D( McClellan ) / 10   [以 1000 为多空中轴]"
            ),
            en=(
                "ZBT_t (%) = 100 × EMA_10[ Adv_t / (Adv_t + Dec_t) ]\n"
                "Thrust_Triggered = (ZBT_t ≥ 61.5%) AND (Min_10D(ZBT) ≤ 40.0%)\n"
                "McClellan_Sum_250D_t = 1000 + Sum_250D( McClellan ) / 10   [1000 = neutral baseline]"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="触发 ZBT 冲量（10日内从 ≤40% 跃升突破 61.5%），或 ZBT ≤ 38% 极度超卖蓄势反弹，或 250日累积指数稳居 1000 中轴上方扩张。",
                en="ZBT Thrust triggered (≤40% to ≥61.5% within 10D), oversold washout ≤38%, or 250D Summation expanding above 1000.",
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
                "M1.06 总流通市值换手率消除了多年扩容漂移，适合跨周期统计分位；但在日常盯盘中，**名义全A总成交额（如 1.0 万亿枯水线、1.5 万亿活跃线、2.0~2.5 万亿沸腾线）与较昨日放缩量（±千亿元）**仍是判断增量资金进出最直接的标尺。\n"
                "• **盘中防失真折算**：若在交易时段（09:30–14:59）查看，直接拿半天已成交额对比昨日全天会误判为「暴缩数千亿」；系统内置沪深经验 U 型分时累积权重（如早盘 11:30 午休约占全天 **60%**），实时折算**预计全天成交额**参与均量比计算，15:00 收盘后自动切换为精确终值。\n"
                "• **不重复计权原则**：模块一综合评分已计入剔除扩容漂移的 M1.06 换手率，故 M1.12 专注提供名义规模与 5D/20D 均量比参考，避免在总分中对同一成交额分子重复加权。"
            ),
            en=(
                "While M1.06 Total Float Turnover normalizes multi-year market-cap expansion for statistical scoring, A-share practitioners rely heavily on nominal Trillion-RMB thresholds (e.g., 1.0T dry line, 1.5T active line, >2.0T climax) and 20D Volume Ratios. "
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
)
