"""Bilingual indicator specifications for Module 4 (Dividend Defense & Checklist)."""

from __future__ import annotations

from stock_monitor.catalog.schema import BiText, IndicatorDocSpec, SignalPlaybook

ENTRIES_M4: tuple[IndicatorDocSpec, ...] = (
    # =========================================================================
    # MODULE 4: Dividend Low-Vol Defense & 5 Explicit Checklist Rules
    # =========================================================================
    IndicatorDocSpec(
        indicator_id="M4.24",
        module_id="dividend_defense",
        category="core_indicator",
        polarity="contrarian_value",
        unit="%",
        name=BiText(
            zh="中证红利实现股息率减 10Y / 30Y 国债双利差",
            en="CSI Dividend Realized Yield minus CN10Y & CN30Y Sovereign Spreads",
        ),
        tagline=BiText(
            zh="长期红利配置的估值锚——基于中证红利全收益与价格指数反推实现分红点数收益率（较成分股静态公布值存在约10bp调样差异）。",
            en="Valuation anchor comparing trailing 244-session realized cash dividend yield (from H00922 vs 000922) against 10Y/30Y Treasury yields.",
        ),
        data_source=BiText(
            zh="中证指数官网直连：中证红利全收益(H00922) ÷ 价格指数(000922) 精确解算近244日实现股息率(TTM) - 中债10Y/30Y国债收益率",
            en="CSIndex Exact Realized TTM Dividend Yield from Total-Return (H00922) vs Price (000922) minus CN10Y & CN30Y Yields",
        ),
        meaning=BiText(
            zh=(
                "本系统直接拉取中证指数公司官方发布的 **中证红利全收益指数(H00922)** 与 **价格指数(000922)**，利用除权缺口精确还原每日真实 12 个月现金股息率（废除粗略 PE 倒推）。"
                "同时为防止超低国债利率虚增利差，引入**「利差分位 ≥ {spread_10y_entry_percentile}% + 绝对股息率 ≥ {div_yield_abs_entry_floor}%」双门槛保护**："
                "只有当相对长债利差够厚、且中证红利自身绝对股息率不低于 {div_yield_abs_entry_floor}% 时才发出战略低吸信号。"
            ),
            en=(
                "Extracts exact daily realized trailing-12M cash dividend yield from CSIndex official Total-Return (H00922) vs Price (000922) series, "
                "paired with a Dual Gate requiring BOTH Spread ≥ {spread_10y_entry_percentile}th pct AND absolute Dividend Yield ≥ {div_yield_abs_entry_floor}%."
            ),
        ),
        formula=BiText(
            zh=(
                "Daily_Div_Pts_t = max(0, P_{t-1} × [ TR_t / TR_{t-1} - P_t / P_{t-1} ]),   DivYield_TTM_t (%) = 100 × Sum_{244D}(Daily_Div_Pts) / P_t\n"
                "Spread_10Y_t (%) = DivYield_TTM_t - Yield_CN10Y_t,   Dual_Entry = (Spread_Pct3Y ≥ {spread_10y_entry_percentile}%) AND (DivYield_TTM_t ≥ {div_yield_abs_entry_floor}%)"
            ),
            en=(
                "Daily_Div_Pts_t = max(0, P_{t-1} × [ TR_t / TR_{t-1} - P_t / P_{t-1} ]),   DivYield_TTM_t (%) = 100 × Sum_{244D}(Daily_Div_Pts) / P_t\n"
                "Spread_10Y_t (%) = DivYield_TTM_t - Yield_CN10Y_t,   Dual_Entry = (Spread_Pct3Y ≥ {spread_10y_entry_percentile}%) AND (DivYield_TTM_t ≥ {div_yield_abs_entry_floor}%)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="双门槛同时达标：股息减10Y国债利差分位 ≥ {spread_10y_entry_percentile}% **且** 中证红利绝对股息率 ≥ {div_yield_abs_entry_floor}%：险资高赔率配置区。",
                en="Dual Gate Met: 10Y Spread 3Y Pct ≥ {spread_10y_entry_percentile}% AND Absolute Dividend Yield ≥ {div_yield_abs_entry_floor}%.",
            ),
            neutral=BiText(
                zh="利差分位介于 {spread_10y_exit_percentile}% ~ {spread_10y_entry_percentile}%：底仓稳健持有收息。",
                en="3Y percentile between {spread_10y_exit_percentile}% and {spread_10y_entry_percentile}%: Fair carry; hold core defensive weight.",
            ),
            bearish=BiText(
                zh="利差分位跌至 ≤ {spread_10y_exit_percentile}%：红利估值被抱团拔得过高（把高股息炒成了伪成长），应分批止盈。",
                en="3Y percentile ≤ {spread_10y_exit_percentile}%: Dividend valuation exhausted; trim defensive overweight.",
            ),
            pitfall=BiText(
                zh="警惕“静态高股息陷阱”：煤炭、航运等强周期股去年分红高导致 TTM 股息率虚高，必须配合 M4.28 商品期货排雷防止今年盈利腰斩不派息！",
                en="Beware static TTM yield traps in peak-earnings cyclicals (coal/shipping); always pair with M4.28 commodity trend guard!",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M4.25",
        module_id="dividend_defense",
        category="core_indicator",
        polarity="sweet_spot",
        unit="%",
        name=BiText(
            zh="中证红利成交额占全A比例（拥挤逃顶/冷清低吸锚）",
            en="CSI Dividend Turnover Share % of All-A Market",
        ),
        tagline=BiText(
            zh="红利投资反人性精髓——红利只能“无人问津时低吸”，绝不能在“全市场避险扎堆放巨量（>{turnover_share_crowded_exit}%）”时追高接盘！",
            en="Contrarian crowding gauge for Dividend stocks: buy apathy (<{turnover_share_cold_entry}%), sell crowded safe-haven stampedes (≥{turnover_share_crowded_exit}%).",
        ),
        data_source=BiText(
            zh="中证红利指数(000922.CSI，100只成分股官方总成交额) ÷ 中证全指(000985.CSI)全A总成交额",
            en="Official 100-constituent CSI Dividend (000922.CSI) daily turnover divided by All-A (000985.CSI) turnover",
        ),
        meaning=BiText(
            zh=(
                "红利低波赚的是稳定分红与均值回归的钱，最怕短线趋势游资和恐慌避险盘一窝蜂涌入把股价顶出泡沫（如 2024 年 5 月末红利抱团瓦解前夕）。\n"
                "• 当科技火热抽血、中证红利成交占比萎缩至 **≤ {turnover_share_cold_entry}%** 时，抛压耗尽，恰是极佳的逆向低吸买点；\n"
                "• 当全市场恐慌扎堆红利导致成交占比飙破 **≥ {turnover_share_crowded_exit}%** 时，“避险港”变成了“拥挤危墙”，极易发生踩踏补跌！"
            ),
            en=(
                "Dividend Low-Vol thrives in quiet neglect and breaks when speculative/panic crowds pile in. "
                "When turnover share drops ≤ {turnover_share_cold_entry}% (starved by tech rallies), odds favor accumulation; "
                "when share surges ≥ {turnover_share_crowded_exit}%, the 'safe haven' has become an overcrowded trade."
            ),
        ),
        formula=BiText(
            zh="Div_Turnover_Share_t (%) = 100 × Amount(000922.CSI)_t / Amount(000985.CSI)_t",
            en="Div_Turnover_Share_t (%) = 100 × Amount(000922.CSI)_t / Amount(000985.CSI)_t",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="成交占比 ≤ {turnover_share_cold_entry}%（冷清无人问津低吸区），或 3.5% ~ 5.8% 常态稳健运行。",
                en="Turnover share ≤ {turnover_share_cold_entry}% (neglected value entry) or steady in 3.5%–5.8%.",
            ),
            neutral=BiText(
                zh="成交占比 5.8% ~ {turnover_share_crowded_exit}%：防御资金流入偏热，持有底仓不再追涨。",
                en="Turnover share 5.8%–{turnover_share_crowded_exit}%: Elevated defensive inflows; hold without chasing.",
            ),
            bearish=BiText(
                zh="成交占比 ≥ {turnover_share_crowded_exit}%（抱团极度拥挤红灯）：分批兑现红利浮盈，准备迎接高低切换！",
                en="Turnover share ≥ {turnover_share_crowded_exit}%: Overcrowded defensive huddling; take partial profits.",
            ),
            pitfall=BiText(
                zh="若大盘极端缩量（全A不足6000亿）而银行水电护盘，分母变小也会自然抬升红利成交占比，需结合 M4.26 波动率是否激增综合判断。",
                en="During extreme market volume droughts, denominator shrinkage naturally lifts Dividend share; verify with M4.26 volatility spikes.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M4.26",
        module_id="dividend_defense",
        category="core_indicator",
        polarity="inverse_risk",
        unit="%",
        name=BiText(
            zh="红利20日已实现波动率分位 & RSI(14)顶背离监测",
            en="Dividend 20D Realized Volatility Percentile & RSI(14) Overbought Monitor",
        ),
        tagline=BiText(
            zh="检验“红利低波”是否还保持“低波”本色——一旦高股息股走成大阳大阴高波动妖股，就是波段见顶信号。",
            en="Monitors whether 'Low-Vol Dividend' loses its low-volatility character via 20D annualized vol spikes and RSI(14) overbought extremes.",
        ),
        data_source=BiText(
            zh="中证红利指数(000922.CSI) {realized_vol_window}日年化已实现波动率与 {rsi_window}日相对强弱指标 RSI",
            en="CSI Dividend (000922.CSI) {realized_vol_window}D annualized realized volatility & {rsi_window}D Wilder RSI",
        ),
        meaning=BiText(
            zh=(
                "红利低波资产的核心吸引力在于年化波动率通常仅 10%~14%（远低于科技的 28%~40%）。"
                "当趋势资金后期加速赶顶时，红利指数会出现罕见的连续逼空长阳与宽幅巨震，导致 **20日已实现波动率冲破近3年 {realized_vol_spike_percentile}% 分位** 或 **RSI(14) ≥ {rsi_overbought}**——“低波变高波”意味着筹码已从长线险资交到了短线博弈盘手中。"
            ),
            en=(
                "Dividend Low-Vol relies on calm 10%–14% annualized volatility. When late-stage trend chasers push 20D realized volatility "
                "above the {realized_vol_spike_percentile}th percentile or RSI({rsi_window}) ≥ {rsi_overbought}, 'low-vol' has morphed into crowded momentum."
            ),
        ),
        formula=BiText(
            zh=(
                "Realized_Vol_20D (%) = 100 × Std_{realized_vol_window}(Ret_000922) × sqrt(252)\n"
                "RSI_{rsi_window} = 100 - 100 / (1 + EMA_Up / EMA_Down)"
            ),
            en=(
                "Realized_Vol_20D (%) = 100 × Std_{realized_vol_window}(Ret_000922) × sqrt(252)\n"
                "RSI_{rsi_window} = 100 - 100 / (1 + EMA_Up / EMA_Down)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="20日年化波动率 ≤ 13%（低分位稳态慢牛）且 RSI(14) 处于 35 ~ 62 健康区间（或回调至 RSI < 32 超卖低吸）。",
                en="20D annualized vol ≤ 13% with RSI(14) in 35–62 (or oversold dip-buy when RSI < 32).",
            ),
            neutral=BiText(
                zh="波动率分位 40% ~ 80%，RSI 62 ~ 72：稳健持有。",
                en="Vol percentile 40th–80th and RSI 62–72: Normal defensive trend.",
            ),
            bearish=BiText(
                zh="波动率突破近3年 {realized_vol_spike_percentile}% 分位，或 RSI(14) ≥ {rsi_overbought} 超买钝化：停止追涨红利，防范抱团松动回撤。",
                en="Vol ≥ {realized_vol_spike_percentile}th pct or RSI({rsi_window}) ≥ {rsi_overbought}: Overheated blow-off; trim overweight.",
            ),
            pitfall=BiText(
                zh="若大盘暴跌引发红利被动跟跌也会推高波动率，需结合 RSI 高低分辨：高 RSI + 高波动是见顶止盈，低 RSI(<30) + 高波动则是错杀黄金坑！",
                en="Market crashes can also spike Dividend vol; check RSI: High RSI + High Vol = top exit; Low RSI (<30) + High Vol = panic dip-buy!",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M4.27",
        module_id="dividend_defense",
        category="core_indicator",
        polarity="momentum_up",
        unit="%",
        name=BiText(
            zh="红利内部 MA20 缩圈度 & 稳定红利 vs 周期红利分化",
            en="Dividend Internal MA20 Shrinkage & Stable vs Cyclical Dividend Split",
        ),
        tagline=BiText(
            zh="拆解红利内部真相——看是银行水电“真稳定收息股”在涨，还是煤炭石油“资源周期股”在拖后腿（抱团缩圈预警）。",
            en="Decomposes Dividend breadth and splits Stable Utilities/Banks (长江电力/工商银行) from Cyclical Resources (中国神华/中国石油).",
        ),
        data_source=BiText(
            zh="中证红利内部 MA20 宽度 + 稳定红利桶(水电/国有大行) vs 周期资源红利桶(煤炭/石化) 20日超额差",
            en="CSI Dividend internal MA20 breadth + 20D return spread between Stable bucket (Hydro/Banks) and Cyclical bucket (Coal/Oil)",
        ),
        meaning=BiText(
            zh=(
                "很多投资者没意识到中证红利包含两类脾气完全不同的资产：\n"
                "1. **稳定红利（水电、高速、国有大行）**：现金流旱涝保收，真正锚定长债利率下行（久期属性）；\n"
                "2. **周期红利（煤炭、石油、钢铁、化工）**：分红高度依赖资源价格，一旦煤价油价下跌就会业绩变脸。\n"
                "当红利行情走到末端，往往出现周期红利率先破位、资金死抱最后几只水电大行，导致 **内部 MA20 宽度跌破 {internal_ma20_shrinkage_floor}%（极致缩圈）**——这正是红利抱团瓦解前的最后逃命信号！"
            ),
            en=(
                "CSI Dividend blends two distinct regimes: Stable bond-proxies (hydropower, state banks) vs Cyclical resources (coal, oil). "
                "Late in a defensive huddle, cyclicals roll over first while capital crowds into a handful of utilities/banks—driving internal MA20 breadth "
                "below {internal_ma20_shrinkage_floor}% ('Shrinkage'), a classic precursor to defensive unwind."
            ),
        ),
        formula=BiText(
            zh=(
                "Div_MA20_Breadth (%) = 100 × Count(Close_i > SMA_20_i) / N_Div\n"
                "Stable_vs_Cyclical_Spread_20D (%) = Ret_20D(Stable_Bucket) - Ret_20D(Cyclical_Bucket)"
            ),
            en=(
                "Div_MA20_Breadth (%) = 100 × Count(Close_i > SMA_20_i) / N_Div\n"
                "Stable_vs_Cyclical_Spread_20D (%) = Ret_20D(Stable_Bucket) - Ret_20D(Cyclical_Bucket)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="红利内部 MA20 宽度 ≥ 55%，稳定红利与周期红利协同向上：红利基本盘健康稳固。",
                en="Internal MA20 breadth ≥ 55% with both Stable and Cyclical buckets advancing smoothly.",
            ),
            neutral=BiText(
                zh="MA20 宽度在 {internal_ma20_shrinkage_floor}% ~ 55%：若稳定红利明显强于周期红利，实盘 ETF 应优选“红利低波/公用事业银行”而非纯资源红利。",
                en="Breadth {internal_ma20_shrinkage_floor}%–55%: If Stable leads Cyclical, favor Low-Vol/Bank/Utility ETFs over resource-heavy dividend funds.",
            ),
            bearish=BiText(
                zh="在高拥挤状态下内部 MA20 宽度跌破 {internal_ma20_shrinkage_floor}%：抱团严重缩圈瓦解预警！",
                en="Internal MA20 breadth < {internal_ma20_shrinkage_floor}% amidst high crowding: Severe huddling shrinkage warning!",
            ),
            pitfall=BiText(
                zh="降息牛市里“稳定红利跑赢周期红利”属正常现象，只要周期红利没触发 M4.28 商品破位崩塌就不必恐慌清仓。",
                en="During rate-cut bond rallies, Stable naturally outperforms Cyclical; only exit fully if M4.28 flags commodity breakdown.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M4.28",
        module_id="dividend_defense",
        category="core_indicator",
        polarity="momentum_up",
        unit="pts",
        name=BiText(
            zh="周期红利排雷锚（焦煤JM / 焦炭J / 原油SC 趋势）",
            en="Cyclical Dividend Commodity Trap Guard (JM / J / SC Futures Trend)",
        ),
        tagline=BiText(
            zh="用期货价格领先财报半年的优势，提前排掉煤炭、石化高股息股“赚了股息、亏掉30%股价”的价值陷阱！",
            en="Uses real-time Coking Coal (JM), Coke (J), and INE Crude Oil (SC) futures to front-run dividend cuts in cyclical resource stocks.",
        ),
        data_source=BiText(
            zh="大商所焦煤(JM)、焦炭(J)与上期能源原油(SC)主力期货收盘价相对 MA60 均线趋势与20日跌幅",
            en="DCE Coking Coal (JM), Coke (J), and INE Crude Oil (SC) front-month futures vs 60D SMA & 20D momentum",
        ),
        meaning=BiText(
            zh=(
                "中证红利与红利低波指数中煤炭、石化权重常年占 20%~30%。财报和分红方案一年才公布一两次（严重滞后），但**焦煤（JM）、焦炭（J）、原油（SC）期货每秒都在交易**！"
                "一旦煤价油价双双跌破 60 日均线且出现加速下跌，资源股下一年利润与分红必将大幅缩水，静态高股息瞬间变成“价值陷阱（Value Trap）”。"
            ),
            en=(
                "Coal and oil stocks represent 20%–30% of Chinese dividend indices. Earnings reports lag by quarters, whereas JM, J, and SC futures price "
                "cash-flow erosion daily. Simultaneous breakdowns below MA60 warn of impending dividend cuts ('Value Trap')."
            ),
        ),
        formula=BiText(
            zh=(
                "Broken(c) = (Close_c < SMA_60(Close_c)) AND (Ret_20D(Close_c) < -5.0%),  c ∈ {JM, J, SC}\n"
                "Trap_Triggered = Count(Broken) ≥ 2"
            ),
            en=(
                "Broken(c) = (Close_c < SMA_60(Close_c)) AND (Ret_20D(Close_c) < -5.0%),  c ∈ {JM, J, SC}\n"
                "Trap_Triggered = Count(Broken) ≥ 2"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="0 个品种破位（煤油期货稳居 60 日均线上方）：资源类红利股现金流充沛，分红派息确定性极高。",
                en="0 broken commodities (JM/J/SC holding above MA60): Resource cash flows intact; high dividend sustainability.",
            ),
            neutral=BiText(
                zh="仅 1 个品种短期弱势调整：局部扰动，规避单一弱势品种即可。",
                en="1 commodity mildly below trend: Isolated sector softness; monitor without broad exit.",
            ),
            bearish=BiText(
                zh="≥ 2 个核心资源期货同步破位急跌（触发周期价值陷阱警报）：坚决回避煤炭石化高股息，防守仓仅保留水电/银行/高速或长债！",
                en="≥ 2 commodities breaking down (< MA60 and 20D < -5%): Value-Trap Alert! Rotate out of resource dividends into pure utilities/banks/bonds.",
            ),
            pitfall=BiText(
                zh="即使触发煤油排雷警报，也不代表所有红利都不能买——你可以用不含煤炭的公用事业/国有大行替代宽口径红利指数。",
                en="When triggered, you don't have to abandon defense entirely—simply swap resource-heavy dividend indices for pure bank/hydropower low-vol vehicles.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M4.29",
        module_id="dividend_defense",
        category="core_indicator",
        polarity="regime_compass",
        unit="idx",
        name=BiText(
            zh="恒生沪深港通 AH 股溢价指数（HSAHP）",
            en="Hang Seng Stock Connect AH-Premium Index (HSAHP)",
        ),
        tagline=BiText(
            zh="同样一家银行/电力/运营商，决定你该买“A股红利ETF”还是买打折更狠的“港股通高股息ETF”的比价罗盘！",
            en="Cross-market execution compass deciding whether to hold onshore A-Share Dividend ETFs or discounted HK Connect High-Dividend ETFs.",
        ),
        data_source=BiText(
            zh="新浪实时恒生沪深港通AH股溢价指数(rt_hkHSAHP)",
            en="Live Hang Seng Stock Connect China AH Premium Index (HSAHP)",
        ),
        meaning=BiText(
            zh=(
                "四大行、三桶油、三大运营商、神华、电力龙头大多同时在 A 股与港股上市，同股同权同分红！"
                "**HSAHP = 135** 代表同一批公司 A 股平均比港股贵 35%。即使扣除港股通个人 20% 红利税，当 **HSAHP ≥ {ah_premium_favor_hk}** 时，港股通高股息 ETF 的税后真实股息率仍显著碾压 A 股（南向险资免税优势更大）；"
                "反之当 **HSAHP ≤ {ah_premium_favor_a}** 时，港股折价优势收敛且无汇率波动的 A 股红利更具性价比。"
            ),
            en=(
                "Major Chinese banks, telcos, utilities, and energy giants are dual-listed in Shanghai and Hong Kong with identical dividends. "
                "When HSAHP ≥ {ah_premium_favor_hk}, H-shares trade at a steep discount that beats A-shares even after Southbound dividend tax; "
                "when HSAHP ≤ {ah_premium_favor_a}, onshore A-share CSI Dividend is preferable."
            ),
        ),
        formula=BiText(
            zh="HSAHP_t = 100 × Weighted_Cap(A_Share_Price) / Weighted_Cap(H_Share_Price_in_RMB)",
            en="HSAHP_t = 100 × Weighted_Cap(A_Share_Price) / Weighted_Cap(H_Share_Price_in_RMB)",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="HSAHP ≥ {ah_premium_favor_hk}：优先将红利仓位配置于【港股通央企红利 / 恒生高股息低波 ETF】吃折价收敛 + 更高股息。",
                en="HSAHP ≥ {ah_premium_favor_hk}: Route defensive allocation to HK Connect High-Dividend ETFs for superior net yield.",
            ),
            neutral=BiText(
                zh="HSAHP 介于 {ah_premium_favor_a} ~ {ah_premium_favor_hk}：A 股红利与港股高股息税后性价比均衡，可对半配置。",
                en="HSAHP between {ah_premium_favor_a} and {ah_premium_favor_hk}: Post-tax parity; split evenly between A and HK dividend ETFs.",
            ),
            bearish=BiText(
                zh="HSAHP ≤ {ah_premium_favor_a}：港股相对 A 股折价已大幅抹平（考虑港股红利税与外围波动后），优先回归【A股中证红利低波】。",
                en="HSAHP ≤ {ah_premium_favor_a}: H-share discount compressed; favor onshore A-share CSI Dividend Low-Vol.",
            ),
            pitfall=BiText(
                zh="内地个人投资者通过港股通买 H 股需扣 20% 红利税（红利ETF基金层面同样代扣），因此均衡中枢并非 100，而是在 125~135 附近！",
                en="Because Mainland Stock Connect investors face a 20% H-share dividend withholding tax, true post-tax parity sits near HSAHP 125–135, not 100!",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M4.30",
        module_id="dividend_defense",
        category="core_indicator",
        polarity="regime_compass",
        unit="flag",
        name=BiText(
            zh="A股分红抢权/除权日历季节性窗口",
            en="A-Share Dividend Pre-Announcement & Ex-Date Seasonal Calendar Window",
        ),
        tagline=BiText(
            zh="利用 A 股独有的日历日度效应——每年11月至次年4月年报分红预期发酵抢权胜率最高，5~7月密集除权后易阶段歇脚。",
            en="Captures China's strong annual dividend calendar effect: Nov–Apr pre-announcement accumulation tailwind vs May–Jul ex-dividend digestion.",
        ),
        data_source=BiText(
            zh="沪深交易日历月份季节性映射（11月-4月抢权期 / 5月-7月除息兑现期 / 8月-10月中报过渡期）",
            en="SSE trading calendar month regime mapping (Nov–Apr / May–Jul / Aug–Oct)",
        ),
        meaning=BiText(
            zh=(
                "A 股历史统计具有极显著的红利日历效应：\n"
                "• **11月 ~ 次年4月（跨年配置与年报分红预案披露期）**：年底机构考核求稳 + 新一年险资开门红保费集中入市 + 3~4月年报高分红方案密集催化，红利超额胜率全年最高；\n"
                "• **5月 ~ 7月（股东大会后密集除权派息期）**：利好兑现后部分博弈抢权资金离场，阶段超额胜率下降。"
            ),
            en=(
                "Empirical A-share seasonality shows CSI Dividend consistently earns its strongest excess returns from November through April "
                "(year-end institutional de-risking, Q1 insurance premium inflows, and annual dividend announcements), while May–July ex-dividend months see profit-taking."
            ),
        ),
        formula=BiText(
            zh="Season_Flag = +1 (Month ∈ {11,12,1,2,3,4}),  -1 (Month ∈ {5,6,7}),  0 (Month ∈ {8,9,10})",
            en="Season_Flag = +1 (Month ∈ {11,12,1,2,3,4}),  -1 (Month ∈ {5,6,7}),  0 (Month ∈ {8,9,10})",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="11月 ~ 次年4月（读数 +1）：红利黄金季节顺风窗，回调低吸胜率显著加成。",
                en="Nov–Apr (+1): Prime seasonal tailwind window for accumulating Dividend Low-Vol.",
            ),
            neutral=BiText(
                zh="8月 ~ 10月（读数 0）：半年报中期分红过渡窗口，中性看待。",
                en="Aug–Oct (0): Neutral interim dividend window.",
            ),
            bearish=BiText(
                zh="5月 ~ 7月（读数 -1）：密集除息兑现窗口，若叠加高拥挤度宜适度止盈降低预期。",
                en="May–Jul (-1): Ex-dividend digestion window; avoid chasing if crowding is elevated.",
            ),
            pitfall=BiText(
                zh="近年来央国企大力推行“一年多次分红（中报/春节前分红）”，季节性钝化有所改善，因此日历仅作辅助加分项而非硬性开关。",
                en="Rising semi-annual payouts by SOEs are smoothing calendar swings; treat seasonality as a secondary odds booster rather than a standalone rule.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M4.31",
        module_id="dividend_defense",
        category="core_indicator",
        polarity="contrarian_value",
        unit="%",
        name=BiText(
            zh="红利250日高点回撤（黄金坑低吸锚）& 60日长债Beta",
            en="Dividend 250D Peak Drawdown ('Golden Pit' Gauge) & 60D 30Y-Bond Beta",
        ),
        tagline=BiText(
            zh="专治红利“涨起来不敢追、跌下来不敢买”——当基本面完好的红利回撤达 7%~14% 时，往往砸出一年仅一两次的黄金坑！",
            en="Pinpoints high-conviction -7% to -14% 'Golden Pit' pullbacks in CSI Dividend while measuring its 60D duration sensitivity to 30Y Treasury futures.",
        ),
        data_source=BiText(
            zh="中证红利指数(000922.CSI)距近250日最高点回撤幅度 + 对30年国债期货(TL)的60日回归 Beta",
            en="CSI Dividend 250D rolling peak drawdown (%) + 60D OLS Beta against 30Y Treasury Futures (TL)",
        ),
        meaning=BiText(
            zh=(
                "红利低波在长期慢牛中回撤极浅：复盘近五年，只要股息利差未透支且煤油未崩盘，每当中证红利因“科技牛市虹吸抽血”被动从近一年高点回撤 **-7% ~ -14%** 时，"
                "股息率会自动抬升 40~70bp，无一例外砸出极佳的**“黄金坑”右侧加仓买点**！\n"
                "附带的 **60日长债 Beta** 度量当前红利究竟更像“债券久期替代品（正 Beta）”还是更像“顺周期股票”。"
            ),
            en=(
                "Whenever tech rotations drain liquidity from Dividend stocks and pull CSI Dividend down -7% to -14% from its 250D peak—while yield spreads "
                "and commodities remain healthy—mechanical yield expansion attracts institutional dip-buyers ('Golden Pit'). 60D Bond Beta tracks its live bond-proxy duration linkage."
            ),
        ),
        formula=BiText(
            zh=(
                "Drawdown_250D_t (%) = 100 × (Close_t / Max_250D(Close) - 1)\n"
                "Bond_Beta_60D = Cov_60(Ret_000922, Ret_TL30Y) / Var_60(Ret_TL30Y)"
            ),
            en=(
                "Drawdown_250D_t (%) = 100 × (Close_t / Max_250D(Close) - 1)\n"
                "Bond_Beta_60D = Cov_60(Ret_000922, Ret_TL30Y) / Var_60(Ret_TL30Y)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="回撤落入 -14% ≤ Drawdown ≤ -7% 黄金坑区间（且股息利差分位 ≥ 50%、无商品破位）：分批大胆低吸红利仓位！",
                en="Drawdown between -7% and -14% with yield spread ≥ 50th pct and intact commodities: High-odds 'Golden Pit' dip-buy!",
            ),
            neutral=BiText(
                zh="回撤在 -6% ~ 0% 创新高附近：正常慢牛爬坡持有。",
                en="Drawdown between -6% and 0%: Steady low-vol uptrend.",
            ),
            bearish=BiText(
                zh="回撤跌破 -15% 且伴随煤油期货破位或股债双杀：说明并非普通抽血回调，而是基本面/流动性变盘，暂停左侧接刀。",
                en="Drawdown deeper than -15% accompanied by commodity breakdown or stock-bond double-kill: Structural break; pause dip-buying.",
            ),
            pitfall=BiText(
                zh="黄金坑买点成立的前提是“被科技吸血错杀”而非“分红能力恶化”，系统已自动将 M4.24 利差与 M4.28 商品排雷纳入联合校验。",
                en="A pullback is only a 'Golden Pit' if cash flows are intact—our rule engine cross-verifies M4.24 spreads and M4.28 commodities automatically.",
            ),
        ),
    ),
    # --- 5 Explicit Dividend Entry & Exit Checklist Rules ---
    IndicatorDocSpec(
        indicator_id="DIV_ENTRY_STRATEGIC",
        module_id="dividend_defense",
        category="checklist_rule",
        polarity="contrarian_value",
        unit="bool",
        name=BiText(
            zh="清单规则1【入场】左侧战略高赔率建仓信号",
            en="Checklist Rule 1 [ENTRY]: Left-Side Strategic High-Odds Value Entry",
        ),
        tagline=BiText(
            zh="当“极厚股息利差垫”遇上“交投极度冷清或跨年抢权季”——险资长钱最舒服的战略建仓窗口。",
            en="Fires when wide sovereign yield spreads coincide with neglected turnover or the Nov–Apr accumulation season.",
        ),
        data_source=BiText(
            zh="联合判定：M4.24 股息减10Y国债利差分位 + M4.25 红利成交占比 + M4.30 日历窗口",
            en="Composite rule over M4.24 Yield Spread, M4.25 Turnover Share, and M4.30 Seasonality",
        ),
        meaning=BiText(
            zh="专为中长线底仓设计的左侧买点：要求赔率端极度便宜（股息利差处于近3年前20%高位），同时交易端无人争抢（成交冷清）或处于胜率最高的跨年春季窗口。",
            en="Designed for core strategic accumulation: demands top-quintile yield compensation alongside uncrowded sentiment or seasonal tailwinds.",
        ),
        formula=BiText(
            zh="Triggered = (Spread_10Y_Pct3Y ≥ {spread_10y_entry_percentile}%) AND (DivYield_TTM ≥ {div_yield_abs_entry_floor}%) AND [ (Div_Turnover_Share ≤ {turnover_share_cold_entry}%) OR (Month ∈ {11,12,1,2,3,4}) ]",
            en="Triggered = (Spread_10Y_Pct3Y ≥ {spread_10y_entry_percentile}%) AND (DivYield_TTM ≥ {div_yield_abs_entry_floor}%) AND [ (Div_Turnover_Share ≤ {turnover_share_cold_entry}%) OR (Month ∈ {11,12,1,2,3,4}) ]",
        ),
        signals=SignalPlaybook(
            bullish=BiText(zh="【已触发】：建立或加厚红利核心底仓。", en="[TRIGGERED]: Accumulate core Dividend Low-Vol position."),
            neutral=BiText(zh="【未触发】：维持现有目标配比，无需额外左侧抢跑。", en="[INACTIVE]: Maintain standard target weight."),
            bearish=BiText(zh="不适用（本条为纯入场规则，出场请看规则 4 & 5）。", en="N/A (Entry-only rule; see Rules 4 & 5 for exits)."),
            pitfall=BiText(zh="左侧建仓后可能继续横盘磨底数周，宜分 2~3 笔定投式买入。", en="Left-side entries can consolidate before moving; scale in across 2–3 tranches."),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="DIV_ENTRY_GOLDEN_PIT_DIP",
        module_id="dividend_defense",
        category="checklist_rule",
        polarity="contrarian_value",
        unit="bool",
        name=BiText(
            zh="清单规则2【入场】红利“黄金坑”回撤低吸信号（-7% ~ -14%）",
            en="Checklist Rule 2 [ENTRY]: 'Golden Pit' Pullback Dip-Buy (-7% to -14%)",
        ),
        tagline=BiText(
            zh="科技牛市虹吸导致红利阶段回调 7%~14%、但分红基本面毫发无伤时的右侧波段抄底触发器。",
            en="Triggers when liquidity rotation pulls Dividend down 7%–14% from 250D highs while fundamentals & spreads stay solid.",
        ),
        data_source=BiText(
            zh="联合判定：M4.31 250日回撤 + M4.24 利差分位 + M4.28 煤油商品排雷",
            en="Composite rule over M4.31 250D Drawdown, M4.24 Spread Percentile, and M4.28 Commodity Guard",
        ),
        meaning=BiText(
            zh="过滤掉基本面恶化的真破位，专门捕捉因市场风格短期偏向成长而砸出的高质量红利回撤坑。",
            en="Separates healthy liquidity-driven pullbacks from fundamental breakdowns to capture high-sharpe dip entries.",
        ),
        formula=BiText(
            zh="Triggered = (-14.0% ≤ Drawdown_250D ≤ -7.0%) AND (Spread_10Y_Pct3Y ≥ 50%) AND (NOT Commodity_Trap_Triggered)",
            en="Triggered = (-14.0% ≤ Drawdown_250D ≤ -7.0%) AND (Spread_10Y_Pct3Y ≥ 50%) AND (NOT Commodity_Trap_Triggered)",
        ),
        signals=SignalPlaybook(
            bullish=BiText(zh="【已触发】：赔率与回撤空间双到位，低吸补齐红利仓位。", en="[TRIGGERED]: Ideal pullback depth with intact fundamentals; buy the dip."),
            neutral=BiText(zh="【未触发】：回撤尚浅或未满足安全垫过滤条件。", en="[INACTIVE]: Drawdown shallower than -7% or safety filter unmet."),
            bearish=BiText(zh="若回撤超过 -14% 导致规则失效，说明跌势超预期，需等企稳站回 MA20 再动。", en="If drawdown exceeds -14%, wait for MA20 stabilization before buying."),
            pitfall=BiText(zh="最适合把“刚从过热硬科技止盈出来的利润”无缝低吸进黄金坑红利里！", en="Pairs ideally with rotating profits trimmed from overcrowded Hard Tech!"),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="DIV_ENTRY_TECH_ROTATION",
        module_id="dividend_defense",
        category="checklist_rule",
        polarity="regime_compass",
        unit="bool",
        name=BiText(
            zh="清单规则3【入场】科技过热 / 长债走牛防御切换信号",
            en="Checklist Rule 3 [ENTRY]: Tech-Overheat / Bond-Bull Defensive Haven Switch",
        ),
        tagline=BiText(
            zh="哑铃跷跷板联动规则——当硬科技亮起拥挤红灯或30年国债走牛，而红利尚不拥挤时，承接高低切资金！",
            en="Barbell rotation bridge: fires when TMT hits red crowding or 30Y Treasury futures trend up while Dividend remains uncrowded.",
        ),
        data_source=BiText(
            zh="联合判定：M3.17 TMT拥挤红灯 + 30年国债期货(TL)趋势 + M4.25 红利成交占比 + M4.24 利差分位",
            en="Cross-module rule linking M3.17 TMT Crowding, 30Y TL Futures trend, M4.25 Dividend Crowding, and M4.24 Spread",
        ),
        meaning=BiText(
            zh="体现哑铃策略两端协同：当科技端出现泡沫风险或宏观利率加速下行时，提前检查红利端是否“座位还空、估值不贵”，若满足则果断切换。",
            en="Connects both ends of the Barbell: before rotating out of overheated Tech or riding a bond bull, verifies that Dividend isn't already crowded.",
        ),
        formula=BiText(
            zh="Triggered = (TMT_Share ≥ {tmt_crowding_red_pct}% OR TL30Y > SMA_20(TL30Y)) AND (Div_Turnover_Share < {turnover_share_crowded_exit}%) AND (Spread_Pct3Y ≥ 30%)",
            en="Triggered = (TMT_Share ≥ {tmt_crowding_red_pct}% OR TL30Y > SMA_20(TL30Y)) AND (Div_Turnover_Share < {turnover_share_crowded_exit}%) AND (Spread_Pct3Y ≥ 30%)",
        ),
        signals=SignalPlaybook(
            bullish=BiText(zh="【已触发】：执行哑铃“高低切”，增配红利低波作为避风港。", en="[TRIGGERED]: Execute Barbell high-to-low rotation into Dividend Defense."),
            neutral=BiText(zh="【未触发】：维持均衡哑铃配比。", en="[INACTIVE]: Keep standard Barbell balance."),
            bearish=BiText(zh="不适用（切换入场规则）。", en="N/A (Defensive switch rule)."),
            pitfall=BiText(zh="若此时触发了 M2.13 股债双杀，系统总控会自动优先切短债现金而非红利股票。", en="If M2.13 Stock-Bond Double-Kill is active, Master Barbell overrides to Cash/Short-Bonds first."),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="DIV_EXIT_CROWDED_HUDDLE",
        module_id="dividend_defense",
        category="checklist_rule",
        polarity="inverse_risk",
        unit="bool",
        name=BiText(
            zh="清单规则4【出场】红利抱团过热放量 & 内部缩圈止盈信号",
            en="Checklist Rule 4 [EXIT]: Overcrowded Huddling & Breadth Shrinkage Exit",
        ),
        tagline=BiText(
            zh="专防“红利抱团瓦解踩踏”——当红利成交占比爆表且波动率飙升或内部严重缩圈时，果断止盈减半！",
            en="Protects against defensive unwind crashes when crowded turnover meets volatility spikes or internal breadth shrinkage.",
        ),
        data_source=BiText(
            zh="联合判定：M4.25 红利成交占比 + M4.26 20日波动率分位 + M4.27 内部MA20缩圈度",
            en="Composite exit rule combining M4.25 Turnover Crowding, M4.26 Vol Percentile, and M4.27 Internal MA20 Breadth",
        ),
        meaning=BiText(
            zh="精准复刻 2024 年 5 月末与历次高股息阶段见顶特征：避险盘过度拥挤 + 低波资产波动率失控放大（或内部仅剩极少数大行水电上涨）。",
            en="Captures classic defensive blow-off tops: crowded turnover share paired with either uncharacteristic volatility spikes or severe internal breadth narrowing.",
        ),
        formula=BiText(
            zh="Triggered = (Div_Turnover_Share ≥ {turnover_share_crowded_exit}%) AND [ (Vol_20D_Pct3Y ≥ {realized_vol_spike_percentile}%) OR (Div_MA20_Breadth < {internal_ma20_shrinkage_floor}%) ]",
            en="Triggered = (Div_Turnover_Share ≥ {turnover_share_crowded_exit}%) AND [ (Vol_20D_Pct3Y ≥ {realized_vol_spike_percentile}%) OR (Div_MA20_Breadth < {internal_ma20_shrinkage_floor}%) ]",
        ),
        signals=SignalPlaybook(
            bullish=BiText(zh="【未触发】：红利未出现抱团瓦解迹象，安心持有。", en="[INACTIVE]: No huddling breakdown signs; safe to hold."),
            neutral=BiText(zh="单项接近阈值时停止新增追买。", en="Approaching threshold on one leg: stop adding new exposure."),
            bearish=BiText(zh="【已触发】：立即分批止盈红利超配仓位，将权重降回基础底仓或转入国债/低位科技！", en="[TRIGGERED]: Lock in Dividend gains immediately; trim back to baseline or rotate."),
            pitfall=BiText(zh="红利止盈不等于清零空仓，哑铃策略中一般保留 15%~20% 压舱底仓。", en="Trimming an overweight in Barbell strategy typically retains a 15%–20% core ballast."),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="DIV_EXIT_VALUE_TRAP_OR_REFLATION",
        module_id="dividend_defense",
        category="checklist_rule",
        polarity="inverse_risk",
        unit="bool",
        name=BiText(
            zh="清单规则5【出场】股息利差透支 / 煤油周期破位排雷信号",
            en="Checklist Rule 5 [EXIT]: Valuation Exhaustion / Coal-Oil Value Trap Exit",
        ),
        tagline=BiText(
            zh="基本面与估值底线风控——股息率不再便宜（利差垫消失）或煤炭原油期货崩盘时，坚决撤离周期红利！",
            en="Fundamental & valuation floor exit: triggers when dividend yield spread is exhausted or coal/oil futures break down.",
        ),
        data_source=BiText(
            zh="联合判定：M4.28 焦煤/焦炭/原油期货破位 + M4.24 股息减10Y国债利差分位 + 收益率曲线再通胀状态",
            en="Composite exit rule over M4.28 Commodity Breakdown, M4.24 Yield Spread Percentile, and Yield Curve regime",
        ),
        meaning=BiText(
            zh="守住红利投资不亏大钱的最后一道防线：要么估值贵到失去类债保护（利差分位 ≤ {spread_10y_exit_percentile}%），要么上游大宗商品价格暴跌预示来年分红腰斩。",
            en="Final fundamental guardrail preventing value-trap drawdowns from either exhausted yield cushions or collapsing resource prices.",
        ),
        formula=BiText(
            zh="Triggered = Commodity_Trap_Triggered OR [ (Spread_10Y_Pct3Y ≤ {spread_10y_exit_percentile}%) AND (Div_Crowded OR Bear_Steepening_Reflation) ]",
            en="Triggered = Commodity_Trap_Triggered OR [ (Spread_10Y_Pct3Y ≤ {spread_10y_exit_percentile}%) AND (Div_Crowded OR Bear_Steepening_Reflation) ]",
        ),
        signals=SignalPlaybook(
            bullish=BiText(zh="【未触发】：股息安全垫与商品现金流完好。", en="[INACTIVE]: Yield cushion and commodity cash flows healthy."),
            neutral=BiText(zh="利差分位降至 30% 以下时提高警惕。", en="Monitor closely if spread percentile dips below 30%."),
            bearish=BiText(zh="【已触发】：清退煤炭石化等周期红利，或大幅下调红利总仓位！", en="[TRIGGERED]: Exit cyclical resource dividends or reduce overall Dividend weight!"),
            pitfall=BiText(zh="若是因经济强劲复苏“再通胀熊陡（利率上行）”触发利差收窄，往往意味着顺周期与成长进攻端迎来大机会。", en="If triggered by reflationary rate rises, growth/offensive equities usually benefit simultaneously."),
        ),
    ),
)
