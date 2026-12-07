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
            zh="TMT与泛科技成交额占比 & 细分拥挤度红绿灯",
            en="TMT & Broad-Tech Turnover Share & Sub-Sector Crowding Traffic Light",
        ),
        tagline=BiText(
            zh="以经验校准的 TMT 四行业 38.5% 红灯线为主轴，同步叠加快捷切换的「泛科技全口径占比（含新能源 399808 + 恒科ETF 513180）」。",
            en="Preserves the empirically calibrated {tmt_crowding_red_pct}% TMT 4-sector red line while overlaying Broad-Tech (incl. CSI New Energy & HK Tech ETF) share.",
        ),
        data_source=BiText(
            zh="中证/申万电子、通信(000994)、计算机(000993信息减电子互斥口径)、传媒(399971) + 中证新能源(399808) + 恒生科技ETF(513180)成交额 ÷ 中证全指(000985)成交额",
            en="Mutually-exclusive TMT (Elec/Comm/Comp/Media) plus CSI New Energy (399808.SZ) & Hang Seng Tech ETF (513180.SH) daily turnover divided by All-A (000985.CSI)",
        ),
        meaning=BiText(
            zh=(
                "A股历史反复验证（2015互联网+、2019半导体、2023 ChatGPT、2024-2026算力与AI行情）："
                "当 **TMT 四大行业合计成交额占全 A 比例突破 {tmt_crowding_red_pct}%~42%** 时，意味着场内跟风买盘已悉数进场，极易引发剧烈踩踏回调。"
                "为防止新增新能源与恒科成交额污染 38.5% 经典阈值，系统严格保留 `TMT占比` 为主判定曲线，并新增 `泛科技占比（TMT + 中证新能源 + 恒科ETF）` 供全景吸金强度对比。"
            ),
            en=(
                "Whenever combined TMT turnover exceeds {tmt_crowding_red_pct}%–42% of All-A, marginal buyers are exhausted. "
                "To keep the empirical {tmt_crowding_red_pct}% red line exact, TMT Share remains the primary trigger trace while Broad Tech Share (adding CSI New Energy + HK Tech ETF) tracks full-spectrum growth liquidity."
            ),
        ),
        formula=BiText(
            zh=(
                "TMT_Share_t (%) = 100 × (Amt_Elec + Amt_Comm + Amt_Comp + Amt_Media)_t / Amt_AllA_t\n"
                "Broad_Tech_Share_t (%) = 100 × (Amt_TMT + Amt_399808 + Amt_513180)_t / Amt_AllA_t\n"
                "• 非线性打分算子 score_crowding_regime_0_100：冰点区(<15%分位)逆向加分，主升舒适区(30%~82%分位)顺势加分，>={sector_crowding_red_percentile}%分位强制红灯扣分！"
            ),
            en=(
                "TMT_Share_t (%) = 100 × (Amt_Elec + Amt_Comm + Amt_Comp + Amt_Media)_t / Amt_AllA_t\n"
                "Broad_Tech_Share_t (%) = 100 × (Amt_TMT + Amt_399808 + Amt_513180)_t / Amt_AllA_t\n"
                "• Non-linear regime scorer rewards contrarian ice bottoms (<15th pct) and healthy trends (30th–82nd pct), while penalizing >={sector_crowding_red_percentile}th pct euphoria."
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
            zh="TMT全市场与七大科技赛道内部 MA20/MA60 宽度 & 缩圈背离",
            en="TMT All-Market & 7-Track Internal MA20/MA60 Breadth & Narrow-Leadership Divergence",
        ),
        tagline=BiText(
            zh="同步观测全市场 TMT 宽度与七大核心赛道（60只A股龙头 + 10只港股恒科权重）内部是百花齐放，还是仅靠个别权重硬撑指数。",
            en="Monitors both broad TMT MA20/MA60 breadth and 7-track constituent participation to catch narrow mega-cap divergence early.",
        ),
        data_source=BiText(
            zh="TMT四行业全市场 MA20/MA60 宽度均值 + 七大零重叠科技赛道（算力/国产替代/半导体/AI软件/机器人智驾/新能源/港股恒科）内部宽度与缩圈检测",
            en="TMT 4-sector mean % above MA20/MA60 + 7-track constituent MA20 breadth & narrow-leadership divergence detector",
        ),
        meaning=BiText(
            zh=(
                "一轮健康的科技主升浪中，全市场 TMT 及七大科技赛道内部应有 60%~100% 的成分股同步站上 20 日均线。"
                "如果在行情高位，任一赛道合成指数仍在 20 日高点附近（距离高点不足 3%），但内部站上 MA20 的成分股比例却跌破 **{internal_breadth_divergence_floor}%**，"
                "说明二三线成分股已提前掉队破位，仅靠个别巨无霸强撑门面——这是典型的**“内部缩圈顶背离”**，补跌风险极高。"
            ),
            en=(
                "Healthy sector advances lift 60%–100% of constituents above MA20. When any of the 7 Tech tracks sits within 3% of its 20D high "
                "yet internal MA20 breadth drops below {internal_breadth_divergence_floor}%, narrow mega-cap masking is underway—warning of imminent catch-down."
            ),
        ),
        formula=BiText(
            zh=(
                "TMT_MA20 (%) = Mean_TMT[ MA20_Pct(Elec, Comm, Comp, Media) ],   Tracks_MA20 (%) = Mean_7Tracks[ Basket_MA20_Pct ]\n"
                "Narrow_Divergence = (Basket_Close ≥ 0.97 × Max_20D(Basket_Close)) AND (Basket_MA20_Breadth < {internal_breadth_divergence_floor}%)"
            ),
            en=(
                "TMT_MA20 (%) = Mean_TMT[ MA20_Pct(Elec, Comm, Comp, Media) ],   Tracks_MA20 (%) = Mean_7Tracks[ Basket_MA20_Pct ]\n"
                "Narrow_Divergence = (Basket_Close ≥ 0.97 × Max_20D(Basket_Close)) AND (Basket_MA20_Breadth < {internal_breadth_divergence_floor}%)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="TMT内部 MA20 宽度跌至 ≤ 14%（恐慌洗盘极值逆向买点），或子赛道内部 MA20 ≥ 65% 且未触发缩圈背离（主线梯队共振）。",
                en="TMT MA20 breadth ≤ 14% (oversold capitulation setup) or internal MA20 ≥ 65% with zero narrow-leadership divergence.",
            ),
            neutral=BiText(
                zh="内部 MA20 宽度处于 14% ~ 65% 且未触发高位缩圈：板块内部正常分化轮动。",
                en="Internal MA20 breadth between 14% and 65% without high-level divergence: Normal intra-sector rotation.",
            ),
            bearish=BiText(
                zh="触发缩圈背离（指数近20日高位而子赛道内部 MA20 < {internal_breadth_divergence_floor}%）：二三线掉队，防范强势股补跌。",
                en="Narrow divergence triggered (basket near 20D highs while internal MA20 < {internal_breadth_divergence_floor}%): Laggards weakening; guard against catch-down.",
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
            zh="泛科技 / A股科技 / 港股恒科 超额相对强弱（RS vs 沪深300）& 20D乖离率",
            en="Broad Tech / A-Share Tech / HK Tech Excess RS (vs CSI 300) & 20D BIAS (%)",
        ),
        tagline=BiText(
            zh="基于官方宽基无幸存者偏差合成指数，同图拆解「泛科技整体、纯A股科技、港股恒生科技」三条超额 RS 曲线，一眼看清 A 股硬科技与中概互联的背离或共振！",
            en="Separates survivorship-bias-free Broad Tech RS, Pure A-Share Tech RS, and HK Hang Seng Tech RS vs CSI 300 alongside 20D BIAS.",
        ),
        data_source=BiText(
            zh="中证全指信息(000993, 45%) + 全指通信(000994, 20%) + 中证新能源(399808, 20%) + 上交所恒生科技ETF(513180, 15% 人民币15:00同截面收盘) ÷ 沪深300(000300.SH)",
            en="Official Broad Tech Composite (45% 000993.CSI + 20% 000994.CSI + 20% 399808.SZ + 15% 513180.SH) vs CSI 300 (000300.SH)",
        ),
        meaning=BiText(
            zh=(
                "摒弃仅靠少数龙头股静态回溯带来的幸存者偏差，顶层直接采用覆盖逾千只成分股、半年动态调样的官方宽基合成指数，并显式拆分为三条超额曲线：\n"
                "• **泛科技超额 RS**：A+H 全谱系科技成长相对沪深300的总超额；\n"
                "• **A股科技 RS**（信息+通信+新能源） vs **港股恒科 RS**（腾讯/阿里/美团/小米等互联网平台 `513180.SH`）：直观解释为何会出现“中概互联下跌而 A 股算力芯片独立上涨”的跨市场分化；\n"
                "• **20日乖离率（BIAS_20）**：一旦超过 **+{bias_20d_overheat}%**，提示短线获利盘回踩风险。"
            ),
            en=(
                "Replaces narrow stock-pick composites with ~1,000-stock dynamically rebalanced official indices, explicitly plotting Broad Tech RS, "
                "Pure A-Share Tech RS (InfoTech + Comm + New Energy), and HK Hang Seng Tech RS (513180.SH RMB 15:00 close) so A-vs-H tech divergences are immediately visible."
            ),
        ),
        formula=BiText(
            zh=(
                "Ret_TechBroad = 0.45·Ret(000993) + 0.20·Ret(000994) + 0.20·Ret(399808) + 0.15·Ret(513180)\n"
                "RS_Broad = 100 × (TechBroad / CSI300) / Base_0,  RS_AShare = 100 × (TechAShare / CSI300) / Base_0,  RS_HK = 100 × (513180 / CSI300) / Base_0\n"
                "BIAS_20D_t (%) = 100 × (TechBroad_t - SMA_20_t) / SMA_20_t"
            ),
            en=(
                "Ret_TechBroad = 0.45·Ret(000993) + 0.20·Ret(000994) + 0.20·Ret(399808) + 0.15·Ret(513180)\n"
                "RS_Broad = 100 × (TechBroad / CSI300) / Base_0,  RS_AShare = 100 × (TechAShare / CSI300) / Base_0,  RS_HK = 100 × (513180 / CSI300) / Base_0\n"
                "BIAS_20D_t (%) = 100 × (TechBroad_t - SMA_20_t) / SMA_20_t"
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
            zh="官方泛科技宽基合成指数（000993 + 000994 + 399808 + 513180）日内最高价(High)、最低价(Low)、收盘价(Close)序列",
            en="Daily High, Low, and Close series of the Official Broad Tech Composite Index (000993 + 000994 + 399808 + 513180)",
        ),
        meaning=BiText(
            zh=(
                "1. **符号安全版右偏 RSRS**：用过去 {rsrs_ols_window} 日的最高价对最低价做线性回归（High = α + β·Low），斜率 β 代表买盘向上突破阻力的弹性。"
                "经因果 MAD 极值裁剪后标准化为近 {rsrs_zscore_window} 日 Z-Score，乘以拟合优度 R²，再乘以 `max(β_clean, 0)` 得到**符号安全右偏 RSRS**（避免极端暴跌负 β 与负 Z 相乘“负负得正”产生假买点）。\n"
                "2. **LLT（Low-Lag Trend 低延迟趋势线）**：二阶递归数字滤波器，在保持与 MA{llt_period} 平滑度相当的同时，大幅消除了传统均线的拐点滞后。"
            ),
            en=(
                "1. Right-Skewed RSRS regresses {rsrs_ols_window}D High on Low: slope β measures upside breakout elasticity relative to downside support. "
                "MAD-winsorized over {rsrs_zscore_window}D (Z), weighted by OLS R², and multiplied by max(β_clean, 0) so negative crash slopes never flip positive.\n"
                "2. LLT ({llt_period}D) is a 2nd-order recursive low-pass filter delivering smooth trend direction with minimal turning-point lag."
            ),
        ),
        formula=BiText(
            zh=(
                "High_t = α + β_t · Low_t  (OLS 窗口 N={rsrs_ols_window}，记录斜率 β_t 与决定系数 R²_t)\n"
                "β_clean = Winsorize_MAD(β_t, {rsrs_zscore_window}, 4.0),   Z_t = ZScore_{rsrs_zscore_window}(β_clean)\n"
                "RSRS_RightSkew_t = Z_t × R²_t × max(β_clean, 0)\n"
                "LLT_t = (α - α²/4)P_t + (α²/2)P_{t-1} - (α - 3α²/4)P_{t-2} + 2(1-α)LLT_{t-1} - (1-α)²LLT_{t-2},  α=2/({llt_period}+1)"
            ),
            en=(
                "High_t = α + β_t · Low_t  ({rsrs_ols_window}D OLS slope β_t & goodness-of-fit R²_t)\n"
                "β_clean = Winsorize_MAD(β_t, {rsrs_zscore_window}, 4.0),   Z_t = Rolling_ZScore_{rsrs_zscore_window}(β_clean)\n"
                "RSRS_RightSkew_t = Z_t × R²_t × max(β_clean, 0)\n"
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
            zh="七大科技赛道 JdK RRG 四象限排名 & 20日夏普动量",
            en="7-Track Tech JdK RRG Quadrant & 20D Risk-Adjusted Sharpe Momentum Leader",
        ),
        tagline=BiText(
            zh="在「算力基建 / 国产替代 / 半导体 / AI软件 / 机器人智驾 / 新能源硬科技 / 港股恒科」七条赛道中选出风险收益比与旋转象限最优的领头羊。",
            en="Ranks all 7 zero-overlap Tech tracks by JdK RRG quadrant + 20D Sharpe ratio, plotting Broad Tech Sharpe alongside the #1 Leader Sharpe.",
        ),
        data_source=BiText(
            zh="七大零重叠科技赛道（60只A股单票15%封顶加权 + 513180恒科ETF）对标沪深300的 JdK RRG 坐标（{rrg_window}日）与 {sharpe_window}日夏普动量",
            en="JdK RRG coordinates ({rrg_window}D) vs CSI 300 + {sharpe_window}D annualized Sharpe across all 7 Tech tracks (15% single-stock cap)",
        ),
        meaning=BiText(
            zh=(
                "科技内部轮动极快：上半年可能是光模块算力独强，下半年切换到 AI 应用软件、人形机器人智驾、锂电光伏出海或港股互联网平台。"
                "本指标对全部 **七大零重叠科技赛道** 实施 **15% 单股流通市值权重封顶**（避免宁德时代、工业富联等单只万亿巨头绑架整条赛道），结合 **JdK RRG 相对旋转象限** 与 **20日风险调整夏普动量**，精准锁定当前领涨主线。"
            ),
            en=(
                "Tech leadership rotates rapidly across hardware, AI software, robotics/EV, clean energy, and HK internet platforms. "
                "Applying a 15% single-stock weight cap within each 10-stock A-share basket prevents mega-cap distortion while JdK RRG + {sharpe_window}D Sharpe pinpoint the #1 track."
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
                zh="看跌保护恐慌脉冲（当月隐波 ≥ 34%、成交 PCR ≥ 1.25 且 25D 偏度 < -2pp）：市场过度对冲下行风险，逆向恐慌底信号。",
                en="Put-protection spike (Front ATM IV ≥ 34%, Vol PCR ≥ 1.25, and 25D Skew < -2pp): Contrarian fear floor.",
            ),
            neutral=BiText(
                zh="科创隐波在 22% ~ 34%，偏度在 -2pp ~ +6.5pp：正常科技高弹性定价（若隐波 ≥ 28% 且偏度 ≥ +6.5pp 则进入升温预警）。",
                en="STAR ATM IV 22%–34% and Skew -2pp to +6.5pp: Normal baseline (IV ≥ 28% with Skew ≥ +6.5pp triggers heating warning).",
            ),
            bearish=BiText(
                zh="科创隐波 ≥ 32% **且** 25D Call Skew 极度正偏（≥ +8.5pp）：虚值看涨期权投机拥挤狂热，警惕硬科技短线剧烈震荡洗盘！",
                en="STAR ATM IV ≥ 32% AND 25D Call Skew ≥ +8.5pp: Extreme upside call crowding; brace for sharp volatility mean-reversion.",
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
        unit="USD",
        name=BiText(
            zh="全球科技产业链映射（因果对齐美股SOXX / 纳指QQQ & 广期所工业硅）",
            en="Global Tech Chain Mapping (UTC-Causal US SOXX, US QQQ & GFEX Silicon)",
        ),
        tagline=BiText(
            zh="同图覆盖「美股半导体 SOXX（算力芯片锚）+ 纳指 QQQ（AI软件与港股互联网锚）+ 广期所工业硅 SI（新能源光伏上游锚）」三大外部坐标。",
            en="Pairs T-1 UTC-aligned US Semiconductor ETF (SOXX) and Nasdaq-100 ETF (QQQ) with domestic GFEX Industrial Silicon (SI).",
        ),
        data_source=BiText(
            zh="美股半导体 ETF (usSOXX.OQ) + 纳指100 ETF (usQQQ.OQ，均严格 T-1 UTC 因果对齐) + 广期所工业硅主力期货(SI)",
            en="US SOXX ETF & QQQ ETF (both strictly T-1 UTC-aligned prior to 15:00 CST close) + GFEX Industrial Silicon Futures (SI)",
        ),
        meaning=BiText(
            zh=(
                "扩充至七大科技赛道后，单一费城半导体已不足以映射全产业链，因此本卡同步追踪三条全球锚点：\n"
                "• **美股 SOXX**：映射 A 股「算力基础设施」与「半导体周期」的全球 AI 硬件资本开支温度；\n"
                "• **纳指 QQQ（NDX）**：映射「AI软件与信创」及「港股恒生科技互联网平台」的全球大模型应用与长久期科技估值锚；\n"
                "• **广期所工业硅（SI）**：映射「新能源硬科技（光伏/硅能源）」国内上游原材料供需价格周期。"
            ),
            en=(
                "Across 7 Tech tracks, three global anchors map the full value chain: US SOXX prices AI hardware/fab capex (Computing & Semi), "
                "US QQQ/NDX prices global AI software & internet platform multiples (AI Software & HK Tech), and GFEX Industrial Silicon (SI) prices domestic solar/new-energy upstream supply."
            ),
        ),
        formula=BiText(
            zh=(
                "Traces: SOXX_Causal (USD/美元),  QQQ_Causal (USD/美元),  GFEX_SI_Front (RMB/t, 元/吨)\n"
                "SOX_5D_Ret (%),  NDX_5D_Ret (%),  Corr_40D = Corr(Ret_TechBroad, Ret_SOXX),  SI_20D (%)"
            ),
            en=(
                "Traces: SOXX_Causal (USD),  QQQ_Causal (USD),  GFEX_SI_Front (RMB/t)\n"
                "SOX_5D_Ret (%),  NDX_5D_Ret (%),  Corr_40D = Corr(Ret_TechBroad, Ret_SOXX),  SI_20D (%)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="因果对齐 SOXX 近5日涨幅 > +3.5%：全球 AI 硬件与晶圆景气强劲上行，尤其利好「算力基础设施」与「半导体周期」。",
                en="Causal SOXX 5D return > +3.5%: Global AI hardware tailwind favoring Computing Infra & Semi Cycle.",
            ),
            neutral=BiText(
                zh="SOXX 近5日涨跌幅处于 -4.5% ~ +3.5%：外围半导体映射中性。",
                en="Causal SOXX 5D return within -4.5% to +3.5%: Neutral global semiconductor backdrop.",
            ),
            bearish=BiText(
                zh="SOXX 近5日急跌 < -4.5%：警惕海外半导体回调拖累海外光模块与算力基建链（注：若因外部摩擦引发下跌，常反向催化「国产替代」独立走强！）。",
                en="Causal SOXX 5D return < -4.5%: Headwind for overseas optical/server supply chains (export-control drops can inversely catalyze Domestic Substitution).",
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
            zh="泛科技20日量价相关性（VPC）& 七大赛道收益离散度",
            en="Broad Tech 20D Volume-Price Correlation (VPC) & 7-Track Return Dispersion",
        ),
        tagline=BiText(
            zh="检验官方泛科技宽基是“涨时放量、跌时缩量”的健康筹码结构，并度量七大科技赛道之间的分化烈度。",
            en="Tests whether Broad Tech volume expands on up-days vs distribution, paired with 20D return dispersion across all 7 Tech tracks.",
        ),
        data_source=BiText(
            zh="官方泛科技宽基合成指数收盘价与对应宽基总成交额 20日相关系数 + 七大科技赛道 20日收益率标准差（离散度）",
            en="20D correlation between Official Broad Tech Composite price and matched broad-tech turnover + 7-track 20D return dispersion",
        ),
        meaning=BiText(
            zh=(
                "**量价相关性（VPC）**直接量化同口径泛科技宽基的“量价配合度”：\n"
                "• 健康主升浪：上涨放量推进、回调缩量惜售，VPC 处于 **+0.20 ~ +0.65** 良性正相关；\n"
                "• 高位风险区：若高位突变为 **负值（下跌放巨量、反弹无量，即放量派发）**，提示波段见顶。\n"
                "附带的 **七大赛道离散度** 越高，说明算力、芯片、AI软件、机器人智驾、新能源与港股恒科之间撕裂越剧烈，越必须依赖 RRG 选对领涨分支！"
            ),
            en=(
                "Volume-Price Correlation (VPC) quantifies accumulation vs distribution on matched Broad Tech index price and volume; "
                "high 7-Track Dispersion signals sharp divergence across hardware, software, EV/robotics, clean energy, and HK internet."
            ),
        ),
        formula=BiText(
            zh=(
                "VPC_20D_t = Corr_20( TechBroad_Close, TechBroad_Turnover )_t\n"
                "Dispersion_20D_t (%) = Std_7Tracks( Ret_20D(Track_b)_t )"
            ),
            en=(
                "VPC_20D_t = Corr_20( TechBroad_Close, TechBroad_Turnover )_t\n"
                "Dispersion_20D_t (%) = Std_7Tracks( Ret_20D(Track_b)_t )"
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
            zh="科技六大A股赛道（60股）融资拥挤度 & 「价滞杠杆增」背离",
            en="60-Stock Tech Margin Crowding & Leverage-Chasing Divergence (plus HK ETF Margin)",
        ),
        tagline=BiText(
            zh="汇总算力/国产替代/半导体/AI软件/机器人智驾/新能源共 60 只 A 股核心成分真实融资存量占比（并在板块表独立展示 513180 恒科ETF融资比）。",
            en="Aggregates exact cap-weighted constituent margin ratios across all 60 A-share Tech stocks (while tracking 513180 ETF margin separately in Module 6A).",
        ),
        data_source=BiText(
            zh="东方财富个股与ETF两融明细表（RPTA_WEB_RZRQ_GGMX：60只A股科技龙头 + 513180恒科ETF，T+1 早盘因果对齐）",
            en="Official SSE/SZSE per-stock & ETF margin disclosures via EastMoney (60 A-share Tech constituents + 513180.SH), strictly T+1 causal",
        ),
        meaning=BiText(
            zh=(
                "将观察样本从早期 24 只扩充至覆盖六大 A 股科技赛道的 **60 只零重叠代表股**（同时将杠杆中枢约 19% 的 `513180` 跨境 ETF 独立于个股分母核算，防止不同制度尺度混算失真），利用官方个股 `RZYE / (RZYEZB/100)` 精确合成整体与分赛道杠杆拥挤度：\n"
                "• **「价滞杠杆增」见顶背离**：当官方泛科技宽基已跌破 20 日均线，但 60 股存量杠杆仍处近3年 **≥ {tech_margin_crowded_pct}%** 高位且近 5 日融资仍在净买入，提示散户加杠杆接飞刀风险；\n"
                "• **「去杠杆出清」右侧前瞻**：急跌末期融资余额连续缩水、分位数回落至 ≤ 22% 时，浮筹清洗完毕。"
            ),
            en=(
                "Aggregates exact exchange-implied float-cap margin across all 60 zero-overlap A-share Tech stocks (keeping 513180 ETF margin separate so ETF AUM leverage does not skew equity float-cap ratios). "
                "Flags bearish divergence when Broad Tech breaks below MA20 while margin crowding stays ≥ {tech_margin_crowded_pct}% with positive 5D net margin buying."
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
