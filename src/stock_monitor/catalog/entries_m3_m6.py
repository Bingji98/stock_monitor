"""Bilingual catalog specifications for Modules 3–6 (Hard Tech, Dividend + Rules, Barbell, Custom Pipelines)."""

from __future__ import annotations

from stock_monitor.catalog.schema import BiText, IndicatorDocSpec, SignalPlaybook

ENTRIES_M3_M6: tuple[IndicatorDocSpec, ...] = (
    # =========================================================================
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
        unit="%",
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
        unit="score",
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
        unit="%",
        name=BiText(
            zh="全球硬科技映射（因果对齐费城半导体SOX & 广期所工业硅）",
            en="Global Semiconductor Mapping (UTC-Causal US SOX & GFEX Silicon Futures)",
        ),
        tagline=BiText(
            zh="给「算力基础设施」与「半导体周期」提供全球产业景气外部锚——看隔夜英伟达/台积电/博通链与国内硅料上游温度。",
            en="External global tech anchor pairing UTC-aligned US Philadelphia Semiconductor Index (SOX) with domestic GFEX Industrial Silicon (SI).",
        ),
        data_source=BiText(
            zh="美股费城半导体指数ETF(SOXX，T-1严格UTC因果对齐) + 广期所工业硅主力期货(SI)",
            en="US iShares Semiconductor (SOXX, T-1 UTC-aligned prior to CST session) + GFEX Industrial Silicon Futures (SI)",
        ),
        meaning=BiText(
            zh=(
                "A 股硬科技中，**算力基础设施（光模块/PCB/服务器）**与**半导体存储周期**高度受全球 AI 资本开支与海外晶圆景气驱动——**费城半导体指数（SOX）**是全球算力与芯片周期的总风向标。"
                "同时辅以广期所 **工业硅期货（SI）** 观测国内泛硅能源/晶硅材料上游供需价格底部是否企稳。"
            ),
            en=(
                "Optical modules, AI PCBs, and memory cycles track global AI capex priced nightly in the US Philadelphia Semiconductor Index (SOX), "
                "complemented by domestic GFEX Industrial Silicon (SI) futures to monitor upstream silicon material pricing."
            ),
        ),
        formula=BiText(
            zh="Global_Semi_Pulse_t (%) = 0.70 × Ret_20D(SOX_{t_causal}) + 0.30 × Ret_20D(GFEX_SI_t)",
            en="Global_Semi_Pulse_t (%) = 0.70 × Ret_20D(SOX_{t_causal}) + 0.30 × Ret_20D(GFEX_SI_t)",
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
    # =========================================================================
    # MODULE 5: Barbell Master Controller & Risk-Parity (M5.31 - M5.35)
    # =========================================================================
    IndicatorDocSpec(
        indicator_id="M5.31",
        module_id="barbell",
        category="core_indicator",
        polarity="sweet_spot",
        unit="%",
        name=BiText(
            zh="科技减红利 20日 / 60日 收益率剪刀差",
            en="Hard Tech minus Dividend 20D & 60D Return Scissors (%)",
        ),
        tagline=BiText(
            zh="哑铃动态再平衡的“钟摆刻度尺”——剪刀差拉大到近3年极端极值时，就是卖强买弱“高低切”的最佳击球点！",
            en="Mean-reverting pendulum of A-share style rotation: extreme 20D/60D spreads trigger counter-cyclical Barbell rebalancing.",
        ),
        data_source=BiText(
            zh="三大硬科技进攻合成指数 20日/60日涨跌幅 减去 中证红利指数(000922.CSI) 20日/60日涨跌幅",
            en="20D & 60D return difference between Hard Tech Composite Index and CSI Dividend (000922.CSI)",
        ),
        meaning=BiText(
            zh=(
                "A 股存量博弈特征极强，**硬科技与红利低波天然呈现强烈的均值回归钟摆运动**（看板中间右侧主图即展示该曲线）：\n"
                "• 当 20 日剪刀差飙升至近3年 **≥ {scissors_extreme_percentile}%** 分位（例如科技20天跑赢红利超过 +20%~+30%），短期超额极度透支，高概率迎来风格收敛回摆；\n"
                "• 当剪刀差跌至 **≤ 8%** 极低分位（科技大幅跑输红利），一旦企稳往往爆发极具弹性的科技超跌反攻！"
            ),
            en=(
                "In liquidity-constrained A-shares, Hard Tech and Dividend swing like a mean-reverting pendulum. "
                "When the 20D return spread stretches beyond the {scissors_extreme_percentile}th percentile (or below the 8th percentile), "
                "counter-cyclical rebalancing ('trim the winner, feed the sleeper') captures recurring rotation alpha."
            ),
        ),
        formula=BiText(
            zh=(
                "Scissors_20D_t (%) = 100 × [ Ret_20D(Tech_Composite)_t - Ret_20D(000922.CSI)_t ]\n"
                "Scissors_60D_t (%) = 100 × [ Ret_60D(Tech_Composite)_t - Ret_60D(000922.CSI)_t ]"
            ),
            en=(
                "Scissors_20D_t (%) = 100 × [ Ret_20D(Tech_Composite)_t - Ret_20D(000922.CSI)_t ]\n"
                "Scissors_60D_t (%) = 100 × [ Ret_60D(Tech_Composite)_t - Ret_60D(000922.CSI)_t ]"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="近3年分位 ≤ 8%（科技极度超跌蓄势反弹，逆向加科技），或在 25% ~ 75% 温和顺势延展。",
                en="3Y Percentile ≤ 8% (elastic snap-back setup favoring Hard Tech) or healthy 25th–75th trend range.",
            ),
            neutral=BiText(
                zh="近3年分位 20% ~ 85%：两端轮动幅度在常态范围内，维持既定哑铃比例。",
                en="3Y Percentile 20th–85th: Normal style spread; hold target Barbell weights.",
            ),
            bearish=BiText(
                zh="近3年分位 ≥ {scissors_extreme_percentile}%（科技相对红利短期涨幅极端拉爆）：逆向锁定部分科技浮盈，再平衡补入红利低波！",
                en="3Y Percentile ≥ {scissors_extreme_percentile}%: Extreme Tech outperformance stretch; harvest partial Tech gains into Dividend.",
            ),
            pitfall=BiText(
                zh="做逆向再平衡时建议等剪刀差从极值“拐头回落第 2~3 天”再动手，避免在科技主升浪最猛烈的逼空连阳中途过早逆势。",
                en="Wait for the scissors spread to hook back for 1–2 sessions from ≥{scissors_extreme_percentile}th pct rather than stepping in front of a parabolic freight train.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M5.32",
        module_id="barbell",
        category="core_indicator",
        polarity="sweet_spot",
        unit="x",
        name=BiText(
            zh="TMT / 中证红利 成交额拥挤度天平比值",
            en="TMT-to-Dividend Turnover Crowding Ratio (x)",
        ),
        tagline=BiText(
            zh="直接把哑铃两端的吸金量放上天平称重——看场内资金在“进攻 vs 防守”上的筹码倾斜倍数。",
            en="Direct liquidity balance scale dividing total TMT turnover share by CSI Dividend turnover share.",
        ),
        data_source=BiText(
            zh="M3.17 TMT四行业成交额占比 ÷ M4.25 中证红利(000922.CSI)成交额占比",
            en="M3.17 TMT 4-Sector Turnover Share (%) divided by M4.25 CSI Dividend Turnover Share (%)",
        ),
        meaning=BiText(
            zh=(
                "正常平衡市下，TMT 四行业总成交额约为中证红利 100 只成分股总成交额的 **5倍 ~ 9倍**（例如 TMT 占 28% ÷ 红利占 3.5% = 8.0x）。\n"
                "• 当比值飙升突破 **12x ~ 15x**（近3年 >90% 分位）时，说明全市场资金一边倒狂炒科技、红利被抽干至极点；\n"
                "• 当比值压缩至 **< 3.5x**（近3年 <10% 分位）时，说明全场极度恐慌龟缩在红利里，科技筹码干净彻底。"
            ),
            en=(
                "Normally TMT trades 5x–9x the daily volume of the 100-stock CSI Dividend index. "
                "Spikes above 12x–15x (>90th pct) reveal extreme one-sided tech mania starving defensive value; compression below 3.5x (<10th pct) marks peak defensive huddling."
            ),
        ),
        formula=BiText(
            zh="Crowding_Balance_Ratio_t (x) = TMT_Turnover_Share_t / Dividend_Turnover_Share_t",
            en="Crowding_Balance_Ratio_t (x) = TMT_Turnover_Share_t / Dividend_Turnover_Share_t",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="比值处于 5.0x ~ 9.5x 健康区间，或跌至近3年 ≤ 10% 分位后企稳（逆向加仓硬科技良机）。",
                en="Balanced 5.0x–9.5x corridor, or ≤10th pct washout setting up a Tech rebound.",
            ),
            neutral=BiText(
                zh="近3年分位 15% ~ 85%：哑铃两端资金配比均衡。",
                en="15th–85th 3Y percentile: Balanced offensive vs defensive liquidity.",
            ),
            bearish=BiText(
                zh="近3年分位 ≥ 90%（资金极度单边偏向科技）：警示科技端拥挤脆弱，宜向红利端分流。",
                en="≥90th 3Y percentile: One-sided speculative crowding in Tech; rebalance toward Dividend.",
            ),
            pitfall=BiText(
                zh="该比值综合了分子和分母两端，比单看 TMT 占比更灵敏捕捉“科技虹吸红利”的相对失衡度。",
                en="Because it captures numerator expansion AND denominator starvation simultaneously, it spots style extremes earlier than single-leg crowding.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M5.33",
        module_id="barbell",
        category="core_indicator",
        polarity="regime_compass",
        unit="idx",
        name=BiText(
            zh="期指风格久期风向标（IM/IH比价 + 基差差值 + 30Y国债）",
            en="Futures Style & Duration Compass (IM/IH Ratio + Basis Diff + 30Y TL)",
        ),
        tagline=BiText(
            zh="用衍生品市场跨品种投票决定风格归属——IM中证1000强则利好弹性科技，30年国债TL强则利好红利久期！",
            en="Cross-asset futures style compass voting between Small-Cap Growth/Tech (IM outperforming IH) vs Long-Duration Dividend (30Y TL uptrend).",
        ),
        data_source=BiText(
            zh="中金所 IM(中证1000)/IH(上证50)主力合约比价、年化基差差值与 30年期国债期货(TL)趋势",
            en="CFFEX IM / IH futures price ratio, annualized basis spread (IM - IH), and 30Y Treasury Futures (TL) MA20 trend",
        ),
        meaning=BiText(
            zh=(
                "硬科技属于“远期现金流高弹性成长久期”，红利属于“稳定现金流类长债久期”：\n"
                "• 当 **IM/IH 比价站上 20 日均线** 且 IM 贴水收敛快于 IH 时，衍生品聪明钱投票给**中小盘成长与硬科技进攻**；\n"
                "• 当 **IM/IH 走弱** 而 **30年期国债期货（TL）站上 20 日均线走牛** 时，宏观定价“低利率资产荒”，投票给**大盘红利低波防守**。"
            ),
            en=(
                "IM (CSI 1000) vs IH (SSE 50) futures directly price small-cap growth appetite against mega-cap value, while 30Y Treasury Futures (TL) "
                "price bond-proxy duration demand: IM/IH uptrend votes Tech Offense; TL uptrend with weak IM/IH votes Dividend Defense."
            ),
        ),
        formula=BiText(
            zh=(
                "IM_IH_Ratio_t = Price(IM_Front)_t / Price(IH_Front)_t,  Basis_Spread_t = AnnBasis(IH)_t - AnnBasis(IM)_t\n"
                "Vote = 'Tech' if (IM_IH > SMA_20 & TL ≤ SMA_20 & Basis_Spread < 4%) else 'Dividend' if ((TL > SMA_20 & IM_IH ≤ SMA_20) | Basis_Spread > 6%) else 'Balanced'"
            ),
            en=(
                "IM_IH_Ratio_t = Price(IM_Front)_t / Price(IH_Front)_t,  Basis_Spread_t = AnnBasis(IH)_t - AnnBasis(IM)_t\n"
                "Vote = 'Tech' if (IM_IH > SMA_20 & TL ≤ SMA_20 & Basis_Spread < 4%) else 'Dividend' if ((TL > SMA_20 & IM_IH ≤ SMA_20) | Basis_Spread > 6%) else 'Balanced'"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="IM/IH 比价持续上行且基差差值（IM-IH）走高：弹性成长风口顺畅，支持硬科技进攻端高配。",
                en="IM/IH ratio trending above MA20 with improving IM-IH basis spread: Strong growth tailwind.",
            ),
            neutral=BiText(
                zh="IM/IH 与 30Y 国债期货同涨（流动性充裕双牛）或窄幅震荡：标准哑铃双端均衡收益最佳。",
                en="Both IM/IH and 30Y TL rising (abundant liquidity) or range-bound: Ideal balanced Barbell regime.",
            ),
            bearish=BiText(
                zh="IM/IH 破位下行而 30Y 国债期货独强：风险偏好收缩，资金从高弹性题材撤往低波红利与长债。",
                en="IM/IH breaking below MA20 while 30Y TL rallies: Risk appetite contracting into bonds & Dividend Low-Vol.",
            ),
            pitfall=BiText(
                zh="由于 IM 合约点数与 IH 不同，绝对数值（如 2.25）仅代表点数比，核心看相对自身 20 日均线的方向斜率。",
                en="Raw IM/IH index point ratios (~2.2) reflect contract index levels; focus strictly on slope vs its 20D moving average.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M5.34",
        module_id="barbell",
        category="core_indicator",
        polarity="regime_compass",
        unit="score",
        name=BiText(
            zh="全景三维驾驶舱总评分 & 哑铃仓位体制建议",
            en="Master 3D Cockpit Composite Score & Target Barbell Regime Allocation",
        ),
        tagline=BiText(
            zh="汇聚全系统 40+ 项指标的最终决策大脑——自动输出四大市场体制判定与「科技 / 红利 / 国债现金」建议仓位比例。",
            en="Top-level decision synthesizer mapping Broad, Smart Money, Tech, and Dividend module scores into explicit target portfolio weights.",
        ),
        data_source=BiText(
            zh="模块一(大盘) + 模块二(聪明钱) + 模块三(硬科技) + 模块四(红利与5条清单) 综合合成",
            en="Hierarchical synthesis of Module 1 (Broad), Module 2 (Smart Money), Module 3 (Tech), and Module 4 (Dividend + Checklist)",
        ),
        meaning=BiText(
            zh=(
                "总控引擎遵循**“风控一票否决优先 → 双端拥挤防御次之 → 单端赔率倾斜第三 → 常态等权压舱”**五层决策树：\n"
                "1. **系统避险态（Cash Defense）**：若触发股债双杀或大盘/聪明钱双双跌破 {systemic_cash_floor_score} 分 → 参考配比 **5% 科技 / 20% 红利 / 75% 国债现金**；\n"
                "2. **双端拥挤防御态（Dual-Overheat Defense）**：若 TMT 过热或红利触发出场警报，且科技与红利得分双双低迷（≤42/45） → 参考配比 **15% 科技 / 25% 红利 / 60% 国债现金**；\n"
                "3. **防守倾斜态（Dividend Defense）**：若 TMT 过热红灯而红利未拥挤，或红利得分 ≥ {defense_tilt_score} 显著领先科技 → 参考配比 **15% 科技 / 55% 红利 / 30% 国债现金**；\n"
                "4. **进攻倾斜态（Tech Offense）**：若科技得分 ≥ {offense_tilt_score} 领先红利且 TMT 未过热 → 参考配比 **55% 科技 / 25% 红利 / 20% 国债现金**；\n"
                "5. **标准哑铃均衡态（Balanced Barbell）**：其余震荡轮动环境 → 参考配比 **37.5% 科技 + 37.5% 红利 + 25% 国债现金垫**。"
            ),
            en=(
                "Hierarchical 5-regime decision tree:\n"
                "1. Cash Defense (5% Tech / 20% Div / 75% Cash-Bond) on Stock-Bond Double-Kill or systemic score < {systemic_cash_floor_score};\n"
                "2. Dual-Overheat Defense (15% / 25% / 60%) when both Tech (≤42) and Dividend (≤45) are crowded or deteriorated;\n"
                "3. Dividend Defense (15% / 55% / 30%) when TMT is overcrowded while Dividend remains healthy, or Dividend ≥ {defense_tilt_score} leads;\n"
                "4. Tech Offense (55% / 25% / 20%) when Tech score ≥ {offense_tilt_score} leads without TMT red crowding;\n"
                "5. Balanced Barbell (37.5% / 37.5% / 25.0%) in rotational equilibrium."
            ),
        ),
        formula=BiText(
            zh="Master_Score = 0.35 × (0.55 × Score_Broad + 0.45 × Score_SmartMoney) + 0.35 × Score_Tech + 0.30 × Score_Dividend",
            en="Master_Score = 0.35 × (0.55 × Score_Broad + 0.45 × Score_SmartMoney) + 0.35 × Score_Tech + 0.30 × Score_Dividend",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="总评分 ≥ 62 且无系统性双杀警报：权益环境顺风，按建议比例积极运作进攻或均衡哑铃。",
                en="Master Score ≥ 62 with no systemic alerts: Constructive equity backdrop; deploy offensive or balanced Barbell.",
            ),
            neutral=BiText(
                zh="总评分 42 ~ 62：典型结构分化震荡市，严守 37.5% / 37.5% / 25% 标准哑铃获取两端轮动超额。",
                en="Master Score 42–62: Structural stock-picker's market; maintain 37.5% / 37.5% / 25% core Barbell.",
            ),
            bearish=BiText(
                zh="总评分 < 38 或切入系统避险态：无条件尊重风控纪律，将现金与短债垫提至 50%~75%。",
                en="Master Score < 38 or Cash Defense active: Respect risk-off discipline; raise Cash/Treasury buffer to 50%–75%.",
            ),
            pitfall=BiText(
                zh="建议仓位为周频/波段级战略配置锚，无需因单日 1~2 分的微小波动频繁全仓倒手。",
                en="Target weights represent swing/tactical regime anchors; avoid over-trading minor 1–2 point daily score fluctuations.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M5.35",
        module_id="barbell",
        category="core_indicator",
        polarity="sweet_spot",
        unit="%",
        name=BiText(
            zh="哑铃逆波动率风险平价基准 & 实际风险预算占比",
            en="Barbell Inverse-Volatility Risk-Parity Split & Active Tech Risk Share (%)",
        ),
        tagline=BiText(
            zh="揭开“等金额 ≠ 等风险”的盲区——因为科技波动率常是红利的 2.5 倍，50%:50% 金额其实有超过 70% 的净值波动来自科技！",
            en="Exposes why equal capital ≠ equal risk: since Tech vol is ~2.5x Dividend vol, tracks inverse-vol Risk Parity and active risk contribution.",
        ),
        data_source=BiText(
            zh="硬科技合成指数 20日年化波动率(Vol_Tech) 与 中证红利 20日年化波动率(Vol_Div) + 当前建议仓位权重",
            en="20D annualized volatility of Hard Tech (Vol_T) and CSI Dividend (Vol_D) combined with active target weights",
        ),
        meaning=BiText(
            zh=(
                "这是桥水全天候（Risk Parity 风险平价）的核心思想，也是新手做哑铃策略最容易踩的大坑：\n"
                "假设硬科技年化波动率 30%，红利年化波动率仅 12%。如果你按金额 **1:1（各买50万）** 配置，你的组合每天净值跳动里其实有 **30/(30+12) = 71.4%** 完全由硬科技决定，红利根本对冲不住科技的回撤！\n"
                "本指标实时算出：\n"
                "1. **等风险预算配比（逆波动率权重）**：要让两端贡献相等波动，科技在权益中应占多少比例（通常约 28%~35%）；\n"
                "2. **当前建议仓位下的科技实际风险贡献度**：一旦超过 **82%** 自动亮黄灯提醒波动失衡。"
            ),
            en=(
                "Equal dollar weight is NOT equal risk: if Tech vol is 30% and Dividend vol is 12%, a 50/50 dollar portfolio derives 71.4% of its risk from Tech! "
                "This indicator computes: (1) the true Inverse-Volatility Risk-Parity equity split (Vol_D / (Vol_T + Vol_D)), and "
                "(2) Active Tech Risk Contribution under current suggested weights—flashing a warning if Tech dominates ≥82% of portfolio risk."
            ),
        ),
        formula=BiText(
            zh=(
                "RiskParity_Tech_Share (%) = 100 × Vol_Div_20D / (Vol_Tech_20D + Vol_Div_20D)\n"
                "Active_Tech_Risk_Contrib (%) = 100 × [ W_T (W_T σ_T² + W_D ρ_{T,D} σ_T σ_D) ] / (W_T² σ_T² + W_D² σ_D² + 2 W_T W_D ρ_{T,D} σ_T σ_D)"
            ),
            en=(
                "RiskParity_Tech_Share (%) = 100 × Vol_Div_20D / (Vol_Tech_20D + Vol_Div_20D)\n"
                "Active_Tech_Risk_Contrib (%) = 100 × [ W_T (W_T σ_T² + W_D ρ_{T,D} σ_T σ_D) ] / (W_T² σ_T² + W_D² σ_D² + 2 W_T W_D ρ_{T,D} σ_T σ_D)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="实际科技风险贡献度处于 45% ~ 75%：组合进可攻退可守，红利压舱石真正能平滑账户净值曲线。",
                en="Active Tech risk contribution between 45% and 75%: Well-balanced volatility budget.",
            ),
            neutral=BiText(
                zh="风险贡献度 75% ~ 82%（进攻倾斜期常见）：知行合一承受适度进攻弹性。",
                en="Active Tech risk contribution 75%–82%: Intentional offensive tilt; monitor volatility.",
            ),
            bearish=BiText(
                zh="实际科技风险贡献度 ≥ 82%（科技波动率飙升叠加高仓位）：组合实质已退化为纯科技单边赌博，稳健型账户应参照等风险配比下调科技权重！",
                en="Active Tech risk share ≥ 82%: Portfolio risk completely dominated by Tech volatility; conservative accounts should scale toward Risk-Parity split.",
            ),
            pitfall=BiText(
                zh="如果你希望账户最大回撤严格控制在 8% 以内，实盘可直接按本指标给出的「等风险预算基准配比」替代名义等权配比。",
                en="Drawdown-sensitive mandates should size Tech vs Dividend directly using the Inverse-Vol Risk-Parity split shown in this reading.",
            ),
        ),
    ),
    # =========================================================================
    # MODULE 6: Custom Sector RRG Synthesis & Individual Stock 3-Level Resonance
    # =========================================================================
    IndicatorDocSpec(
        indicator_id="M6.A",
        module_id="custom_universe",
        category="pipeline_model",
        polarity="momentum_up",
        unit="RRG",
        name=BiText(
            zh="模块6A：板块篮子自动合成与 JdK RRG 相对旋转四象限模型",
            en="Module 6A: Sector Basket Auto-Synthesizer & JdK RRG 4-Quadrant Rotation Model",
        ),
        tagline=BiText(
            zh="看板左上主图的底层引擎——把任意自定义成分股合成为流通市值加权指数，并在对标沪深300的二维平面画出顺时针轮动轨迹。",
            en="Engine behind the 4-Quadrant RRG chart: synthesizes free-float cap-weighted sector indices and plots clockwise relative strength trajectories vs CSI 300.",
        ),
        data_source=BiText(
            zh="成分股后复权日K线 + 自由流通市值权重(T-1因果滞后防前视) + 沪深300基准指数(000300.SH)",
            en="Constituent backward-adjusted daily bars + T-1 lagged free-float market cap weights vs CSI 300 benchmark",
        ),
        meaning=BiText(
            zh=(
                "**JdK 相对旋转图（Relative Rotation Graph）** 将一维涨跌幅升维成二维“位置 × 速度”雷达（以 `100, 100` 为沪深300基准原点，通常沿顺时针旋转）：\n"
                "• **↖ 左上·改善/转强象限（X<100, Y≥100）**：前期跑输大盘，但近期超额动量率先转正加速——**最佳左侧/右侧拐点潜伏区**；\n"
                "• **↗ 右上·领涨象限（X≥100, Y≥100）**：既跑赢大盘、超额还在继续加速——**主升浪核心持有区**；\n"
                "• **↘ 右下·走弱象限（X≥100, Y<100）**：累计仍跑赢大盘，但超额增速已开始衰减——**高位降速分批止盈区**；\n"
                "• **↙ 左下·落后象限（X<100, Y<100）**：跑输大盘且仍在惯性加速下跌——**弱势磨底观望回避区**。"
            ),
            en=(
                "Julius de Kempenaer's RRG maps every sector onto a 2D plane centered on CSI 300 at (100, 100), typically rotating clockwise:\n"
                "• ↖ Improving (X<100, Y≥100): Still lagging in trend, but relative momentum is accelerating—prime early-rotation entry;\n"
                "• ↗ Leading (X≥100, Y≥100): Outperforming CSI 300 with accelerating momentum—core trend-holding zone;\n"
                "• ↘ Weakening (X≥100, Y<100): Uptrend decelerating—partial profit-taking zone;\n"
                "• ↙ Lagging (X<100, Y<100): Underperforming and losing momentum—avoid until hook upward."
            ),
        ),
        formula=BiText(
            zh=(
                "1. 篮子合成收益：Ret_Basket_t = Sum_i( w_{i,t-1} × Ret_{i,t} )，其中 w_{i,t-1} 为前一交易日活跃成分股自由流通市值占比；\n"
                "2. 相对强弱平滑：RS_Raw_t = Close_Basket_t / Close_CSI300_t\n"
                "3. 横轴相对趋势（X）：RS_Ratio_t = 100 + 10 × ZScore_{rrg_window}×4( EMA_{rrg_window}(RS_Raw)_t )\n"
                "4. 纵轴超额加速度（Y）：RS_Momentum_t = 100 + 10 × ZScore_{rrg_window}×4( EMA_5(ROC_1(RS_Ratio))_t )"
            ),
            en=(
                "1. Basket Synthesis: Ret_Basket_t = Sum_i( w_{i,t-1} × Ret_{i,t} ) using T-1 active free-float market-cap weights;\n"
                "2. Relative Strength: RS_Raw_t = Close_Basket_t / Close_CSI300_t\n"
                "3. X-Axis (Trend): RS_Ratio_t = 100 + 10 × ZScore( EMA_{rrg_window}(RS_Raw)_t )\n"
                "4. Y-Axis (Velocity): RS_Momentum_t = 100 + 10 × ZScore( EMA_5(ROC(RS_Ratio))_t )"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="轨迹在【↖ 转强区】向右上方 45° 斜率抬头冲向【↗ 领涨区】，且板块拥挤度分位 < {sector_crowding_red_percentile}%、MA20宽度 ≥ 60%。",
                en="Trail heading northeast (45°+) from Improving (↖) into Leading (↗) with crowding < {sector_crowding_red_percentile}th pct and MA20 breadth ≥ 60%.",
            ),
            neutral=BiText(
                zh="围绕 (100, 100) 原点小圈盘旋：与沪深300大盘表现基本持平。",
                en="Orbiting tightly near the (100, 100) origin: Performing in-line with CSI 300.",
            ),
            bearish=BiText(
                zh="在【↗ 领涨区】远端拐头垂直向下跌入【↘ 转弱区】或【↙ 落后区】，或伴随拥挤度 ≥ {sector_crowding_red_percentile}% 红灯。",
                en="Hooking sharply south into Weakening (↘) / Lagging (↙) or hitting ≥ {sector_crowding_red_percentile}th pct crowding alert.",
            ),
            pitfall=BiText(
                zh="注意看轨迹“箭头朝向”比单看所在象限更重要：在左下落后区但已掉头朝右上冲的板块，往往比在右上领涨区但已掉头朝左下栽的板块更有前途！",
                en="Trajectory heading matters more than static quadrant: a Lagging sector hooking northeast beats a Leading sector plunging southwest!",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M6.B",
        module_id="custom_universe",
        category="pipeline_model",
        polarity="momentum_up",
        unit="price",
        name=BiText(
            zh="模块6B：自选个股“大盘 × 板块 × 个股”三级共振与 2×ATR 人民币波动参考位",
            en="Module 6B: Individual Stock 3-Level Resonance & Unadjusted RMB 2×ATR Volatility Reference",
        ),
        tagline=BiText(
            zh="趋势与超额收益基于复权序列计算，而现价、ATR 与 2×ATR 波动参考位严格还原至当日真实人民币交易价格尺度。",
            en="Computes trend/alpha on backward-adjusted series while scaling Close, ATR, and 2×ATR volatility reference strictly to unadjusted RMB trading prices.",
        ),
        data_source=BiText(
            zh="模块一大盘评分 + 所属父板块拥挤度分位与走势 + 个股后复权均线/LLT/右偏RSRS/真实波幅ATR({atr_window})",
            en="Module 1 Broad Score × Parent Sector diagnostics × Stock backward-adjusted MA20/LLT/RSRS & raw {atr_window}D ATR",
        ),
        meaning=BiText(
            zh=(
                "散户个股亏大钱最常见的两个原因：一是大盘倾覆或板块见顶时逆势硬买个股；二是买入后没有客观止损标准。\n"
                "本流水线对自选股执行严格的**自上而下三级共振体检**：\n"
                "• **第一级（大盘总闸门）**：若大盘模块 < 30 分系统风险爆发，所有个股一票否决提示避险；\n"
                "• **第二级（所属板块水位）**：检查父板块（如 `SECTOR:CN_SUB`）是否拥挤过热（≥92%分位），同时计算**个股相对父板块的20日超额收益**——只做跑赢板块的前排真龙头（Alpha > 0）；\n"
                "• **第三级（2倍ATR波动率自适应止损位）**：根据个股自身脾气（{atr_window}日平均真实波幅 ATR），用近20日最高收盘价回撤 `2 × ATR` 作为客观离场红线（高波动芯片股给宽止损防洗盘，低波电力股给紧止损护本金）。"
            ),
            en=(
                "Top-down 3-Level Resonance filter for individual stocks:\n"
                "• Level 1 (Macro Gate): Vetoes new longs if Broad Market score < 30;\n"
                "• Level 2 (Sector Crowding & Relative Alpha): Checks parent sector crowding (<92nd pct) and requires positive 20D alpha vs its own sector (true leader, not laggard);\n"
                "• Level 3 (2×ATR Chandelier Stop): Sets an objective volatility-scaled trailing stop at 20D High Close minus 2 × ATR({atr_window})."
            ),
        ),
        formula=BiText(
            zh=(
                "Alpha_vs_Sector_20D (%) = 100 × [ (Close_Stock / Close_Sector)_t / (Close_Stock / Close_Sector)_{t-20} - 1 ]\n"
                "TR_t = max( High_t - Low_t, |High_t - Close_{t-1}|, |Low_t - Close_{t-1}| ),   ATR_{atr_window} = EMA_{atr_window}(TR)\n"
                "Stop_Loss_2ATR = Max_20D(Raw_Close) - 2.0 × Raw_ATR_{atr_window}"
            ),
            en=(
                "Alpha_vs_Sector_20D (%) = 100 × [ (Close_Stock / Close_Sector)_t / (Close_Stock / Close_Sector)_{t-20} - 1 ]\n"
                "TR_t = max( High_t - Low_t, |High_t - Close_{t-1}|, |Low_t - Close_{t-1}| ),   ATR_{atr_window} = EMA_{atr_window}(TR)\n"
                "Stop_Loss_2ATR = Max_20D(Raw_Close) - 2.0 × Raw_ATR_{atr_window}"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="【三级多头共振（板块领涨真龙头）】：大盘安全 + 板块未过热 + 股价站上 MA20 & LLT上行 + 跑赢所属板块（20日超额 > 0%）。",
                en="[3-Level Bullish Resonance (Sector Leader)]: Safe macro + uncrowded sector + Close > MA20 & rising LLT + positive 20D sector alpha.",
            ),
            neutral=BiText(
                zh="【趋势跟随（跑输板块后排）】：自身均线向上但跑输所属板块——不如直接换成该板块 ETF 或前排龙头。",
                en="[Uptrend Follower (Sector Laggard)]: Rising trend but lagging its parent sector—consider swapping into the sector ETF or top leader.",
            ),
            bearish=BiText(
                zh="触发【大盘系统风险否决】、【板块/个股乖离过热预警】或收盘跌破【2倍ATR止损价】：无条件执行纪律减仓或止损！",
                en="[Systemic Veto], [Overheated Warning], or Close breaking below [2×ATR Stop Price]: Execute disciplined risk reduction.",
            ),
            pitfall=BiText(
                zh="注意：趋势指标（均线/RSRS）用后复权价消除分红缺口，而【2倍ATR止损位】专门采用不复权真实盘口价计算，方便你直接对照看盘软件挂单！",
                en="Trend signals use backward-adjusted prices to avoid ex-dividend false breakdowns, whereas the 2×ATR Stop uses unadjusted raw prices so it matches live broker quotes directly!",
            ),
        ),
    ),
)
