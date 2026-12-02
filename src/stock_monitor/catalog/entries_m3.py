"""Bilingual indicator specifications for Module 3 (Hard Tech Offense)."""

from __future__ import annotations

from stock_monitor.catalog.schema import BiText, IndicatorDocSpec, SignalPlaybook

ENTRIES_M3: tuple[IndicatorDocSpec, ...] = (
    # MODULE 3: Hard Tech Offense Radar (M3.17 - M3.24)
    # =========================================================================
    IndicatorDocSpec(
        indicator_id="M3.17",
        module_id="tech_offense",
        category="core_indicator",
        polarity="sweet_spot",
        unit="%",
        name=BiText(
            zh="TMT四行业总成交额占比 & 细分拥挤度红绿灯",
            en="TMT 4-Sector Total Turnover Share & Sub-Sector Crowding Traffic Light",
        ),
        tagline=BiText(
            zh="A股硬科技交易的“第一逃顶铁律”——当电子+通信+计算机+传媒吸走全市场近四成资金时，防踩踏红灯亮起！",
            en="Primary A-share Tech crowding guardrail: when TMT absorbs >{tmt_crowding_red_pct}% of All-A liquidity, reversal risk spikes.",
        ),
        data_source=BiText(
            zh="中证/申万电子(399811)、通信(000994)、计算机(信息减电子互斥口径)、传媒(399971)成交额 ÷ 中证全指(000985)成交额",
            en="Mutually-exclusive Electronics, Communications, Computers & Media daily turnover divided by All-A (000985.CSI) turnover",
        ),
        meaning=BiText(
            zh=(
                "A股历史反复验证（2015互联网+、2019半导体、2023上半年ChatGPT、2024-2026算力与芯片行情）："
                "当 **TMT 四大行业合计成交额占全 A 比例突破 {tmt_crowding_red_pct}%~42%** 时，意味着场内潜在跟风买盘已悉数进场（筹码边际买方枯竭），稍有风吹草动就会引发剧烈踩踏回调并切换至红利防守。"
                "反之当占比跌破 **{tmt_crowding_ice_pct}%** 时，科技板块无人问津，是极高赔率的左侧潜伏区。"
            ),
            en=(
                "Across every major A-share tech cycle, whenever combined TMT turnover exceeds {tmt_crowding_red_pct}%–42% of the entire market, "
                "marginal buyers are exhausted and sharp mean-reverting drawdowns follow. Conversely, readings below {tmt_crowding_ice_pct}% mark washed-out accumulation zones."
            ),
        ),
        formula=BiText(
            zh=(
                "TMT_Share_t (%) = 100 × (Amt_Elec + Amt_Comm + Amt_Comp + Amt_Media)_t / Amt_AllA_t\n"
                "• 非线性打分算子 score_crowding_regime_0_100：冰点区(<15%分位)给逆向高分，主升舒适区(30%~82%分位)顺势给高分，>={sector_crowding_red_percentile}%分位强制红灯扣分！"
            ),
            en=(
                "TMT_Share_t (%) = 100 × (Amt_Elec + Amt_Comm + Amt_Comp + Amt_Media)_t / Amt_AllA_t\n"
                "• Non-linear regime scorer rewards both contrarian ice bottoms (<15th pct) and healthy trends (30th–82nd pct), while penalizing >={sector_crowding_red_percentile}th pct euphoria."
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="TMT 占比 ≤ {tmt_crowding_ice_pct}%（极致冷清潜伏买点），或处于 22% ~ 34% 温和放量主升舒适区（趋势未过热）。",
                en="TMT share ≤ {tmt_crowding_ice_pct}% (contrarian ice floor) or rising smoothly within the 22%–34% trend sweet spot.",
            ),
            neutral=BiText(
                zh="占比处于 34% ~ {tmt_crowding_red_pct}%：交投活跃但已接近拥挤边缘，去弱留强、聚焦前排核心龙头。",
                en="TMT share 34%–{tmt_crowding_red_pct}%: Heated participation; concentrate in leading names and tighten stops.",
            ),
            bearish=BiText(
                zh="TMT 占比 ≥ {tmt_crowding_red_pct}%（或单一赛道拥挤度 ≥ {sector_crowding_red_percentile}% 分位）：亮红灯！停止追高硬科技，分批止盈切向红利低波。",
                en="TMT share ≥ {tmt_crowding_red_pct}% (or sub-basket crowding ≥ {sector_crowding_red_percentile}th pct): RED ALERT—lock in tech gains and rotate to Dividend.",
            ),
            pitfall=BiText(
                zh="拥挤度不是一触碰 {tmt_crowding_red_pct}% 就立刻当天崩盘，而是“赔率恶化警报”——一旦同时出现 M3.18 内部缩圈或 M3.20 RSRS 转负即确认见顶。",
                en="Crowding is a fragility condition rather than an instant pin-prick; combine with M3.18 breadth divergence or M3.20 RSRS rollover for exact exit timing.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M3.18",
        module_id="tech_offense",
        category="core_indicator",
        polarity="momentum_up",
        unit="%",
        name=BiText(
            zh="硬科技子赛道内部 MA20/MA60 宽度 & 缩圈背离",
            en="Hard Tech Sub-Sector Internal MA20/MA60 Breadth & Narrow-Leadership Divergence",
        ),
        tagline=BiText(
            zh="监测「算力基建 / 国产替代 / 半导体」内部是百花齐放，还是只剩一两只大票硬撑指数的“缩圈末期”。",
            en="Checks whether Computing, Domestic Sub, and Semiconductor rallies have broad constituent participation or narrow mega-cap divergence.",
        ),
        data_source=BiText(
            zh="三大零重叠硬科技篮子（算力基础设施、国产替代、半导体景气周期）各成分股后复权 MA20 / MA60 站上比例",
            en="Constituent % above MA20 and MA60 across SECTOR:COMPUTING, SECTOR:CN_SUB, and SECTOR:SEMICONDUCTOR",
        ),
        meaning=BiText(
            zh=(
                "一轮健康的硬科技主升浪中，算力、国产替代、半导体内部应有 60%~100% 的成分股同步站上 20 日均线。"
                "如果在行情高位，板块合成指数仍在 20 日高点附近（距离高点不足 3%），但内部站上 MA20 的成分股比例却跌破 **{internal_breadth_divergence_floor}%**，"
                "说明二三线成分股已提前掉队破位，仅靠个别千亿龙头强撑门面——这是典型的**“内部缩圈顶背离”**，补跌风险极高。"
            ),
            en=(
                "Healthy sector advances lift 60%–100% of basket members above MA20. When a basket index sits within 3% of its 20D high "
                "yet internal MA20 breadth drops below {internal_breadth_divergence_floor}%, narrow mega-cap masking is underway—warning of imminent catch-down."
            ),
        ),
        formula=BiText(
            zh=(
                "Sector_MA20_Breadth (%) = Mean_{b ∈ OffenseBaskets}[ 100 × Count(Close_{i ∈ b} > SMA_20) / |b| ]\n"
                "Narrow_Divergence = (Basket_Close ≥ 0.97 × Max_20D(Basket_Close)) AND (Basket_MA20_Breadth < {internal_breadth_divergence_floor}%)"
            ),
            en=(
                "Sector_MA20_Breadth (%) = Mean_{b ∈ OffenseBaskets}[ 100 × Count(Close_{i ∈ b} > SMA_20) / |b| ]\n"
                "Narrow_Divergence = (Basket_Close ≥ 0.97 × Max_20D(Basket_Close)) AND (Basket_MA20_Breadth < {internal_breadth_divergence_floor}%)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="子赛道内部 MA20 宽度 ≥ 65% 且未触发缩圈背离：梯队共振完整，主线趋势扎实。",
                en="Internal MA20 breadth ≥ 65% with zero narrow-leadership divergence: Broad, healthy sector participation.",
            ),
            neutral=BiText(
                zh="内部 MA20 宽度 40% ~ 65%：板块内部正常分化轮动。",
                en="Internal MA20 breadth 40%–65%: Selective intra-sector rotation.",
            ),
            bearish=BiText(
                zh="触发缩圈背离（指数高位而内部 MA20 < {internal_breadth_divergence_floor}%），或全面跌破 25%：赚钱效应瓦解，防范强势股补跌。",
                en="Narrow divergence triggered (index near highs while MA20 < {internal_breadth_divergence_floor}%) or breadth < 25%: Leadership breakdown.",
            ),
            pitfall=BiText(
                zh="若底部刚启动第 1~2 天，前排龙头先站上 MA20 而后排尚未跟上属正常点火现象，缩圈预警仅在“20日高位区”判定。",
                en="Early Day 1–2 rebounds naturally start with a few leaders; our formula only flags divergence when the basket is near a 20D high.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M3.19",
        module_id="tech_offense",
        category="core_indicator",
        polarity="momentum_up",
        unit="idx",
        name=BiText(
            zh="硬科技超额相对强弱（RS vs 沪深300）& 20日乖离率",
            en="Hard Tech Excess Relative Strength (RS vs CSI 300) & 20D BIAS (%)",
        ),
        tagline=BiText(
            zh="衡量硬科技合成指数是否真正跑赢大盘基准（超额 Alpha），并用 20日乖离率防止短线追高被挂山顶。",
            en="Measures Hard Tech excess alpha vs CSI 300 while guarding against overextended 20D moving-average stretches (BIAS).",
        ),
        data_source=BiText(
            zh="三大硬科技进攻篮子等权合成指数 ÷ 沪深300指数(000300.SH)",
            en="Equal-weighted Hard Tech Composite Index (Computing + Domestic Sub + Semi) vs CSI 300 (000300.SH)",
        ),
        meaning=BiText(
            zh=(
                "买硬科技的核心目的是获取超越宽基指数的 **超额收益（Alpha）**。如果硬科技涨了 1% 而沪深300涨了 2%，相对强弱曲线（RS）其实在下跌，不如直接拿宽基。"
                "同时硬科技弹性大，短线急涨后 **20日乖离率（BIAS_20，现价偏离20日均线的百分比）** 一旦超过 **+{bias_20d_overheat}%**，极易触发获利盘技术性回踩均线。"
            ),
            en=(
                "Hard Tech must generate excess return over CSI 300 to justify its higher volatility. Rising RS confirms genuine outperformance, "
                "while 20D BIAS caps chase risk when prices stretch more than +{bias_20d_overheat}% above their 20-day moving average."
            ),
        ),
        formula=BiText(
            zh=(
                "RS_t = 100 × (Tech_Composite_t / CSI300_t) / Base_Ratio_0\n"
                "RS_Mom_20D (%) = 100 × (RS_t / RS_{t-20} - 1)\n"
                "BIAS_20D_t (%) = 100 × (Tech_Composite_t - SMA_20_t) / SMA_20_t"
            ),
            en=(
                "RS_t = 100 × (Tech_Composite_t / CSI300_t) / Base_Ratio_0\n"
                "RS_Mom_20D (%) = 100 × (RS_t / RS_{t-20} - 1)\n"
                "BIAS_20D_t (%) = 100 × (Tech_Composite_t - SMA_20_t) / SMA_20_t"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="20日超额 RS > 0% 持续向上突破，且 20日乖离率处于 +1% ~ +{bias_20d_overheat}% 温和区间：顺势持有科技进攻仓位。",
                en="20D RS change > 0% trending up with 20D BIAS in a controlled +1% to +{bias_20d_overheat}% range.",
            ),
            neutral=BiText(
                zh="超额 RS 横盘走平，乖离率在 -4% ~ +4%：科技与大盘同步震荡。",
                en="Flat RS curve with BIAS within ±4%: Performing in-line with the broad benchmark.",
            ),
            bearish=BiText(
                zh="20日乖离率 ≥ +{bias_20d_overheat}%（短线暴涨透支，切忌追高，等回踩10/20日线），或 RS 跌破 20 日均线持续跑输大盘。",
                en="20D BIAS ≥ +{bias_20d_overheat}% (short-term overbought stretch; wait for pullback) or RS breaking down below trend.",
            ),
            pitfall=BiText(
                zh="乖离率过高（>{bias_20d_overheat}%）属于“短线止盈/不追高”信号而非空头反转信号；若回踩 MA20 缩量企稳仍是二次买点。",
                en="High BIAS (>+{bias_20d_overheat}%) warns against chasing rather than calling a bear market; pullbacks to rising MA20 often offer re-entry.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M3.20",
        module_id="tech_offense",
        category="core_indicator",
        polarity="momentum_up",
        unit="z",
        name=BiText(
            zh="符号安全版右偏 RSRS 标准分 & LLT 低延迟趋势斜率",
            en="Sign-Safe Right-Skewed RSRS Z-Score & LLT Low-Lag Trend Slope",
        ),
        tagline=BiText(
            zh="光大/广发金工经典择时双璧——用最高价对最低价回归斜率测算阻力支撑强弱，搭配二阶滤波器消除均线滞后。",
            en="Flagship A-share quant timing pair: High-on-Low OLS support/resistance elasticity (Right-Skewed RSRS) + Low-Lag Trend (LLT) filter.",
        ),
        data_source=BiText(
            zh="硬科技合成指数与各子篮子日内最高价(High)、最低价(Low)、收盘价(Close)序列",
            en="Daily High, Low, and Close series of Hard Tech Composite & sub-sector baskets",
        ),
        meaning=BiText(
            zh=(
                "1. **右偏修正标准分 RSRS**：用过去 {rsrs_ols_window} 日的最高价对最低价做线性回归（High = α + β·Low），斜率 β 代表“最低价每抬升1单位时，最高价能向上打开多少空间（买盘向上突破阻力的弹性）”。"
                "标准化为近 {rsrs_zscore_window} 日 Z-Score 后，乘以拟合优度 R²（过滤杂乱无章的噪音回归），再乘以 |Z| 保留符号得到**右偏 RSRS**（重点需注意：本系统采用 `z * R² * (1 + |z|/3)` 保留正负符号，修复了传统平方公式把负值变正值的致命缺陷！）。\n"
                "2. **LLT（Low-Lag Trend 低延迟趋势线）**：二阶递归数字滤波器，在保持与 MA{llt_period} 平滑度相当的同时，大幅消除了传统均线的拐点滞后。"
            ),
            en=(
                "1. Right-Skewed RSRS regresses {rsrs_ols_window}D High on Low: slope β measures upside breakout elasticity relative to downside support. "
                "Standardized over {rsrs_zscore_window}D (Z), weighted by OLS R² (signal quality), and sign-preserving right-skewed so negative breakdowns stay negative.\n"
                "2. LLT ({llt_period}D) is a 2nd-order recursive low-pass filter delivering smooth trend direction with minimal turning-point lag."
            ),
        ),
        formula=BiText(
            zh=(
                "High_t = α + β_t · Low_t  (OLS 窗口 N={rsrs_ols_window}，记录斜率 β_t 与决定系数 R²_t)\n"
                "Z_t = (β_t - Mean_{rsrs_zscore_window}(β)) / Std_{rsrs_zscore_window}(β)\n"
                "RSRS_RightSkew_t = Z_t × R²_t × |β_t / Median(β)|\n"
                "LLT_t = (α - α²/4)P_t + (α²/2)P_{t-1} - (α - 3α²/4)P_{t-2} + 2(1-α)LLT_{t-1} - (1-α)²LLT_{t-2},  α=2/({llt_period}+1)"
            ),
            en=(
                "High_t = α + β_t · Low_t  ({rsrs_ols_window}D OLS slope β_t & goodness-of-fit R²_t)\n"
                "Z_t = Rolling_ZScore_{rsrs_zscore_window}(β_t)\n"
                "RSRS_RightSkew_t = Z_t × R²_t × |β_t / Median(β)|\n"
                "LLT_t: 2nd-order low-pass filter with α = 2 / ({llt_period} + 1), Slope = 5D % change of LLT"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="右偏 RSRS ≥ +{rsrs_bullish_z} **且** LLT 斜率 > 0：上方阻力轻、下方承接强，右侧趋势确认开仓！",
                en="Right-Skewed RSRS ≥ +{rsrs_bullish_z} AND LLT slope > 0: Strong breakout elasticity confirmed; bullish trend entry.",
            ),
            neutral=BiText(
                zh="RSRS 介于 {rsrs_bearish_z} ~ +{rsrs_bullish_z}（或拟合 R² 较低）：多空阻力与支撑均衡，区间震荡。",
                en="RSRS between {rsrs_bearish_z} and +{rsrs_bullish_z}: Support/resistance equilibrium.",
            ),
            bearish=BiText(
                zh="右偏 RSRS ≤ {rsrs_bearish_z} 且 LLT 斜率拐头向下：下方支撑坍塌、反弹无力，严格执行右侧止损或降仓。",
                en="Right-Skewed RSRS ≤ {rsrs_bearish_z} with negative LLT slope: Support breaking down; exit trend positions.",
            ),
            pitfall=BiText(
                zh="一字板或极端窄幅横盘会导致 Low 方差极小，系统算子已内置方差保护阈值防止斜率爆炸。",
                en="Flat-range days shrink Low variance; our regression operator guards variance denominators to prevent slope spikes.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M3.21",
        module_id="tech_offense",
        category="core_indicator",
        polarity="momentum_up",
        unit="sharpe",
        name=BiText(
            zh="科技内部 JdK RRG 四象限排名 & 20日夏普动量",
            en="Intra-Tech JdK RRG Quadrant & 20D Risk-Adjusted Sharpe Momentum Leader",
        ),
        tagline=BiText(
            zh="在「算力基建 / 国产替代 / 半导体周期」三条线里自动选出风险收益比最高、所处旋转象限最优的领头羊。",
            en="Ranks Computing, Domestic Sub, and Semiconductor baskets by JdK RRG quadrant + 20D Sharpe ratio to pick the #1 offensive horse.",
        ),
        data_source=BiText(
            zh="三大硬科技进攻篮子对标沪深300的 JdK RRG 坐标（窗口 {rrg_window}日）与 {sharpe_window}日夏普动量",
            en="JdK RRG coordinates ({rrg_window}D) vs CSI 300 + {sharpe_window}D annualized Sharpe momentum across offense baskets",
        ),
        meaning=BiText(
            zh=(
                "同样是涨 15%，一路稳步推升涨 15% 与上蹿下跳剧震涨 15% 的持仓体验天差地别。"
                "本指标结合 **JdK RRG 相对旋转象限**（定位板块处于底部改善还是主升领涨）与 **20日风险调整夏普动量（收益率均值 / 波动率）**，"
                "帮你在硬科技三大分支中精准锁定“既有超额强度、波动又相对受控”的头号进攻方向。"
            ),
            en=(
                "Raw return ignores path volatility. Combining JdK RRG quadrant positioning (Improving/Leading) with {sharpe_window}D Sharpe Momentum "
                "(mean return divided by volatility) identifies which Hard Tech sub-sector delivers the cleanest risk-adjusted alpha."
            ),
        ),
        formula=BiText(
            zh=(
                "Sharpe_{sharpe_window}D = (Mean_{sharpe_window}(Ret) / Std_{sharpe_window}(Ret)) × sqrt(252)\n"
                "RRG: RS_Ratio = 100 + 10 × ZScore(EMA(Close/Bench)),  RS_Momentum = 100 + 10 × ZScore(ROC(RS_Ratio))"
            ),
            en=(
                "Sharpe_{sharpe_window}D = (Mean_{sharpe_window}(Ret) / Std_{sharpe_window}(Ret)) × sqrt(252)\n"
                "RRG: RS_Ratio = 100 + 10 × ZScore(EMA(Close/Bench)),  RS_Momentum = 100 + 10 × ZScore(ROC(RS_Ratio))"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="榜首子赛道处于【↖ 改善象限】加速冲向【↗ 领涨象限】，且 20日夏普 > 1.5、拥挤度 < {sector_crowding_red_percentile}%：头号重仓进攻标的！",
                en="Top basket in Improving (↖) rotating into Leading (↗) with 20D Sharpe > 1.5 and crowding < {sector_crowding_red_percentile}th pct.",
            ),
            neutral=BiText(
                zh="各赛道分布在改善/落后过渡区，夏普在 -0.5 ~ +1.2：结构分化，仅轻仓试错前排。",
                en="Baskets mixed across transition zones with Sharpe -0.5 to +1.2: Selective light positioning.",
            ),
            bearish=BiText(
                zh="全部硬科技赛道滑入【↘ 走弱象限】或【↙ 落后象限】且夏普全面转负：硬科技整体退潮，切勿强行做多。",
                en="All tech baskets in Weakening (↘) or Lagging (↙) with negative Sharpe: Broad tech rotation out; stand aside.",
            ),
            pitfall=BiText(
                zh="处于【↗ 领涨象限】最右上角极远端时，一旦纵轴超额加速度拐头向下（跌向100），往往是主升浪降速信号，反而不如刚从【↖ 改善】跨入【↗ 领涨】的新主线性价比高。",
                en="Extreme far-top-right Leading readings hooking downward toward Y=100 signal decelerating momentum; fresh crossovers from Improving to Leading offer better odds.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M3.22",
        module_id="tech_offense",
        category="core_indicator",
        polarity="sweet_spot",
        unit="%",
        name=BiText(
            zh="科创50ETF期权（588000）隐波、PCR & 看涨偏度",
            en="STAR 50 ETF Option (588000) ATM iVIX, PCR & 25D Call Skew",
        ),
        tagline=BiText(
            zh="硬科技专属衍生品情绪显微镜——直接观测科创板芯片与算力资金是否在期权端出现“末日看涨逼空狂热”。",
            en="Dedicated Hard Tech options sentiment gauge tracking STAR 50 (588000) implied volatility and upside call-chasing frenzy.",
        ),
        data_source=BiText(
            zh="上交所华夏科创50ETF期权(588000)实时全行权价隐含波动率(IV)、Delta 与成交量",
            en="SSE STAR 50 ETF (588000) live option chain Greeks (ATM IV, Volume PCR, 25-Delta Skew)",
        ),
        meaning=BiText(
            zh=(
                "科创50指数超过 60% 权重集中在半导体芯片（中芯、海光、寒武纪、澜起、中微等），因此 **588000 期权** 是观测硬科技投机热度最纯粹的衍生品窗口："
                "当科创板连续逼空大涨时，散户与游资会疯狂抢购虚值看涨期权，推升 **25D 看涨偏度（Call Skew）与隐波（iVIX）双双爆表**——这往往精准对应硬科技波段情绪最高潮。"
            ),
            en=(
                "Because semiconductors exceed 60% of STAR 50 weight, 588000 options provide a pure sentiment lens on Hard Tech: "
                "parabolic surges in both ATM iVIX and positive 25-Delta Call Skew expose retail upside call mania near wave peaks."
            ),
        ),
        formula=BiText(
            zh=(
                "STAR_iVIX = Mean_IV(588000 Option |Delta| ≈ 0.50)\n"
                "STAR_Call_Skew_25D = IV(Call, Delta ≈ +0.25) - IV(Put, Delta ≈ -0.25)"
            ),
            en=(
                "STAR_iVIX = Mean_IV(588000 Option |Delta| ≈ 0.50)\n"
                "STAR_Call_Skew_25D = IV(Call, Delta ≈ +0.25) - IV(Put, Delta ≈ -0.25)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="科创隐波回落至 22%~32% 常态低波区后开始温和抬头，且 Call Skew 由负转正（+1% ~ +5%）：期权聪明钱温和建仓看涨。",
                en="STAR iVIX lifting off calm 22%–32% levels with moderate positive Call Skew (+1% to +5%): Healthy institutional upside positioning.",
            ),
            neutral=BiText(
                zh="科创隐波在 25% ~ 38%，偏度在 -2% ~ +5%：正常科技高弹性定价（科创板20%涨跌幅天然比沪深300隐波高约10个百分点）。",
                en="STAR iVIX 25%–38% and Skew -2% to +5%: Normal baseline (STAR's ±20% daily limit naturally carries higher IV than CSI 300).",
            ),
            bearish=BiText(
                zh="科创隐波飙升 > 50% **且** 25D Call Skew 极度正偏（> +8%）：虚值看涨期权投机彻底疯狂，警惕硬科技短线剧烈震荡洗盘！",
                en="STAR iVIX > 50% AND 25D Call Skew > +8%: Extreme upside lottery mania; brace for sharp volatility mean-reversion.",
            ),
            pitfall=BiText(
                zh="千万别用沪深300的隐波标准（20%）去套科创50！科创板 ±20% 涨跌幅决定了其常态隐波中枢就在 28%~35% 左右。",
                en="Never judge STAR 50 iVIX by CSI 300 standards: ±20% price limits make 28%–35% IV completely normal for 588000.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M3.23",
        module_id="tech_offense",
        category="core_indicator",
        polarity="momentum_up",
        unit="pts",
        name=BiText(
            zh="全球硬科技映射（因果对齐美股半导体SOXX & 广期所工业硅）",
            en="Global Semiconductor Mapping (UTC-Causal US SOXX ETF & GFEX Silicon Futures)",
        ),
        tagline=BiText(
            zh="给「算力基础设施」与「半导体周期」提供全球产业景气外部锚——看隔夜英伟达/台积电/博通链与国内硅料上游温度。",
            en="External global tech anchor pairing UTC-aligned US Semiconductor ETF (SOXX) with domestic GFEX Industrial Silicon (SI).",
        ),
        data_source=BiText(
            zh="美股 iShares 半导体 ETF (usSOXX.OQ，跟踪费城半导体指数，T-1 严格 UTC 因果对齐) + 广期所工业硅主力期货(SI)",
            en="US iShares Semiconductor ETF (usSOXX.OQ proxy for SOX, T-1 UTC-aligned prior to CST session) + GFEX Industrial Silicon Futures (SI)",
        ),
        meaning=BiText(
            zh=(
                "A 股硬科技中，**算力基础设施（光模块/PCB/服务器）**与**半导体存储周期**高度受全球 AI 资本开支与海外晶圆景气驱动——系统通过高流动性美股 **SOXX ETF**（与费城半导体指数日频收益相关性 >0.995）进行严格 T-1 UTC 因果对齐跟踪。"
                "同时辅以广期所 **工业硅期货（SI）** 观测国内泛硅能源/晶硅材料上游供需价格底部是否企稳。"
            ),
            en=(
                "Optical modules, AI PCBs, and memory cycles track global AI capex priced nightly in US semiconductors (tracked via liquid iShares SOXX ETF, T-1 UTC-causal), "
                "complemented by domestic GFEX Industrial Silicon (SI) futures to monitor upstream silicon material pricing."
            ),
        ),
        formula=BiText(
            zh=(
                "Primary_Series = Price(SOXX_{t_causal})  [USD/pts]\n"
                "SOX_5D_Ret (%) = 100 × (SOXX_{t_causal} / SOXX_{t_causal-5} - 1),  Corr_40D = Corr(Ret_Tech, Ret_SOXX),  SI_20D (%)"
            ),
            en=(
                "Primary_Series = Price(SOXX_{t_causal})  [USD/pts]\n"
                "SOX_5D_Ret (%) = 100 × (SOXX_{t_causal} / SOXX_{t_causal-5} - 1),  Corr_40D = Corr(Ret_Tech, Ret_SOXX),  SI_20D (%)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="SOX 稳居 20 日均线上方且合成 20日动量 > +4%：全球 AI 硬件景气上行，尤其利好「算力基础设施」与「半导体周期」。",
                en="SOX above MA20 with composite 20D return > +4%: Global AI hardware tailwind favoring Computing Infra & Semi Cycle.",
            ),
            neutral=BiText(
                zh="合成动量在 -4% ~ +4% 之间：外围半导体映射中性。",
                en="Composite 20D pulse within ±4%: Neutral global semiconductor backdrop.",
            ),
            bearish=BiText(
                zh="SOX 大幅破位下跌（20D < -7%）：警惕海外云厂砍单预期拖累 A 股海外光模块与算力基建链（但注意：若因外部制裁引发 SOX 大跌，反而可能催化「国产替代」独立走强！）。",
                en="SOX plunging (20D < -7%): Headwind for overseas optical/server supply chains (note: export-control drops can inversely catalyze Domestic Substitution!).",
            ),
            pitfall=BiText(
                zh="这正是我们拆分「算力基础设施」与「国产替代」的精髓：SOX 暴涨利好算力基建，而外部摩擦致 SOX 下跌时国产替代常走独立逆袭行情！",
                en="Key advantage of splitting Computing Infra from Domestic Sub: SOX rallies lift optical/PCB infra, whereas tariff/sanction shocks often rotate capital INTO Domestic Sub!",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M3.24",
        module_id="tech_offense",
        category="core_indicator",
        polarity="sweet_spot",
        unit="corr",
        name=BiText(
            zh="硬科技20日量价相关性（VPC）& 子赛道收益离散度",
            en="Hard Tech 20D Volume-Price Correlation (VPC) & Sub-Sector Return Dispersion",
        ),
        tagline=BiText(
            zh="检验上涨是否“涨时放量、跌时缩量”的健康筹码结构，还是高位“放量滞涨/放量阴线”的主力派发。",
            en="Tests whether volume expands on up-days and dries up on pullbacks (healthy accumulation) vs high-volume distribution.",
        ),
        data_source=BiText(
            zh="硬科技合成指数收盘价与成交额 20 日相关系数 + 三大科技子篮子 20日收益率标准差（离散度）",
            en="20D correlation between Hard Tech price level/returns and daily turnover + cross-basket 20D return dispersion",
        ),
        meaning=BiText(
            zh=(
                "**量价相关性（VPC）**直接量化“量价配合度”：\n"
                "• 健康主升浪：上涨放量推进、回调缩量惜售，VPC 处于 **+0.20 ~ +0.65** 良性正相关；\n"
                "• 底部吸筹期：缩量磨底后温和放量抬头；\n"
                "• 高位风险区：若 VPC 飙至 **> +0.80 极端拥挤一致**，或高位突变为 **负值（下跌放巨量、反弹无量，即放量派发）**，均提示波段见顶。\n"
                "附带的 **子赛道离散度** 越高，说明算力、国产替代、半导体分化越剧烈，越必须依赖 RRG 选对领涨分支！"
            ),
            en=(
                "Volume-Price Correlation (VPC) quantifies accumulation vs distribution quality: moderate positive (+0.20 to +0.65) reflects healthy volume on rallies and light pullbacks; "
                "negative VPC near highs exposes high-volume distribution selloffs. High Sub-Sector Dispersion highlights strong divergence across the 3 tech legs."
            ),
        ),
        formula=BiText(
            zh=(
                "VPC_20D_t = Corr_20( Tech_Close, Tech_Turnover )_t\n"
                "Dispersion_20D_t (%) = Std_{b ∈ {COMPUTING, CN_SUB, SEMI}}( Ret_20D(b)_t )"
            ),
            en=(
                "VPC_20D_t = Corr_20( Tech_Close, Tech_Turnover )_t\n"
                "Dispersion_20D_t (%) = Std_{b ∈ {COMPUTING, CN_SUB, SEMI}}( Ret_20D(b)_t )"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="VPC 处于 +0.15 ~ +0.65 正向量价齐升区间：买盘主动承接力强、回调惜售明显。",
                en="VPC in +0.15 to +0.65: Healthy accumulation (expanding volume on advances, contracting on dips).",
            ),
            neutral=BiText(
                zh="VPC 在 -0.15 ~ +0.15 附近：存量无序换手。",
                en="VPC near zero (-0.15 to +0.15): Directionless volume churn.",
            ),
            bearish=BiText(
                zh="指数处于高位而 VPC 跌破 -0.25（放量杀跌、缩量弱反抽），或极端冲上 > +0.85 后拐头：主力筹码松动派发。",
                en="High-level VPC dropping < -0.25 (heavy-volume down days, anemic bounces) or rolling over from > +0.85 climax.",
            ),
            pitfall=BiText(
                zh="当子赛道离散度 > 8%（如今日国产替代 +27% 而算力基建 +8%）时，千万不能买错分支，务必优先配 RRG 领涨象限赛道。",
                en="When sub-sector dispersion exceeds 8%, picking the wrong tech branch costs huge alpha—always follow the RRG Leading basket.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M3.25",
        module_id="tech_offense",
        category="core_indicator",
        polarity="sweet_spot",
        unit="%",
        name=BiText(
            zh="硬科技三赛道融资杠杆拥挤度 & 「价滞杠杆增」背离",
            en="Hard Tech 3-Track Margin Crowding & Leverage-Chasing Divergence",
        ),
        tagline=BiText(
            zh="汇总算力/国产替代/半导体核心成分股真实融资存量占比——精准识别“股价破位但散户融资加速接飞刀”的高危背离。",
            en="Aggregates exact cap-weighted constituent margin ratios across Hard Tech tracks to flag retail falling-knife leverage traps.",
        ),
        data_source=BiText(
            zh="东方财富个股两融明细表（RPTA_WEB_RZRQ_GGMX：RZYE / RZYEZB / RZJME，T+1 早盘因果对齐）",
            en="Official per-stock SSE/SZSE margin disclosures via EastMoney (RZYE, RZYEZB, RZJME), strictly T+1 causal",
        ),
        meaning=BiText(
            zh=(
                "A股融资盘高度扎堆于光模块、算力芯片、半导体等高弹性硬科技，而红利股几乎无杠杆盘。利用官方个股 `RZYE / (RZYEZB/100)` 可反推出当日精确流通市值（免除常股本假设漂移），进而合成硬科技整体与三赛道的真实杠杆拥挤度：\n"
                "• **「价滞杠杆增」见顶背离**：当硬科技合成指数已跌破 20 日均线，但存量杠杆仍处近3年 **≥ {tech_margin_crowded_pct}%** 高位且近 5 日融资仍在净买入（散户加杠杆补仓接飞刀），极易引发随后的多杀多急跌；\n"
                "• **「去杠杆出清」右侧前瞻**：急跌末期融资余额连续缩水、分位数回落至 ≤ 22% 时，浮筹清洗完毕。"
            ),
            en=(
                "In China A-shares, retail margin concentrates heavily in AI/optical/semiconductor names. Using exact exchange-implied float cap (RZYE / [RZYEZB/100]) avoids constant-share drift. "
                "When Tech breaks below MA20 while margin crowding stays ≥ {tech_margin_crowded_pct}% and 5D margin net buy remains positive, retail is leveraging into weakness—a classic unwind trap."
            ),
        ),
        formula=BiText(
            zh=(
                "Implied_FloatCap_{i,t} = RZYE_{i,t} / (RZYEZB_{i,t} / 100)\n"
                "Tech_Margin_Ratio_T (%) = 100 × (Sum_{i ∈ Tech} RZYE_{i, t<T}) / (Sum_{i ∈ Tech} Implied_FloatCap_{i, t<T})\n"
                "Divergence = (Percentile_750D ≥ {tech_margin_crowded_pct}%) AND (Tech_Close_T < SMA_20) AND (NetBuy_5D_{t<T} > 0)"
            ),
            en=(
                "Implied_FloatCap_{i,t} = RZYE_{i,t} / (RZYEZB_{i,t} / 100)\n"
                "Tech_Margin_Ratio_T (%) = 100 × (Sum_{i ∈ Tech} RZYE_{i, t<T}) / (Sum_{i ∈ Tech} Implied_FloatCap_{i, t<T})\n"
                "Divergence = (Percentile_750D ≥ {tech_margin_crowded_pct}%) AND (Tech_Close_T < SMA_20) AND (NetBuy_5D_{t<T} > 0)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="近3年分位 ≤ 22% 且近5日融资净流向 ≤ 0：硬科技高危杠杆浮筹已完成去杠杆出清。",
                en="3Y percentile ≤ 22% with non-positive 5D margin net flow: Leveraged overhang washed out.",
            ),
            neutral=BiText(
                zh="近3年分位 22% ~ {tech_margin_crowded_pct}% 且顺应均线多头：良性趋势杠杆伴随。",
                en="3Y percentile 22%–{tech_margin_crowded_pct}% alongside intact MA20 uptrend: Healthy trend participation.",
            ),
            bearish=BiText(
                zh="触发「价滞杠杆增」背离（分位 ≥ {tech_margin_crowded_pct}% + 跌破MA20 + 5D净买 > 0），或单纯存量分位突破 {tech_margin_crowded_pct}%：收缩进攻杠杆敞口。",
                en="Leverage-chasing divergence triggered (≥{tech_margin_crowded_pct}th pct + below MA20 + 5D net buy > 0) or extreme crowding.",
            ),
            pitfall=BiText(
                zh="主升浪中段融资余额往往随股价上涨自然抬升，因此必须看“除流通市值后的占比分位”并结合均线破位判断，避免牛市半山腰恐高下车。",
                en="Raw margin balances naturally rise with share prices during bull runs; always evaluate float-cap-normalized percentiles paired with MA20 trend state.",
            ),
        ),
    ),
)
