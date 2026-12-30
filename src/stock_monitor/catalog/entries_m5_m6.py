"""Bilingual indicator specifications for Modules 5 & 6 (Scissors, Regime & Synthesis)."""

from __future__ import annotations

from stock_monitor.catalog.schema import BiText, IndicatorDocSpec, SignalPlaybook

ENTRIES_M5_M6: tuple[IndicatorDocSpec, ...] = (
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
            zh="泛科技 / A股科技 减 中证红利 20日 / 60日 收益率剪刀差",
            en="Broad Tech & Pure A-Share Tech minus Dividend 20D / 60D Return Scissors (%)",
        ),
        tagline=BiText(
            zh="基于官方泛科技宽基合成指数与中证红利全收益（H00922）的钟摆刻度尺，并同步提供剔除港股干扰的「纯A股科技20D剪刀差」。",
            en="Mean-reverting Barbell pendulum between Official Broad Tech Composite and CSI Dividend Total Return (H00922), plus Pure A-Share Tech 20D Scissors.",
        ),
        data_source=BiText(
            zh="官方泛科技宽基合成指数（000993+000994+399808+513180）及纯A股科技合成指数 20D/60D涨跌幅 减去 中证红利全收益(H00922.CSI) 涨跌幅",
            en="20D & 60D return spread of Official Broad Tech Composite (and Pure A-Share Tech) minus CSI Dividend Total Return (H00922.CSI)",
        ),
        meaning=BiText(
            zh=(
                "A 股存量博弈特征极强，**泛科技成长与红利低波天然呈现强烈的均值回归钟摆运动**（同步展示含恒科全口径与纯A股科技两条20D剪刀差）：\n"
                "• 当 20 日剪刀差飙升至近3年 **≥ {scissors_extreme_percentile}%** 分位，短期超额极度透支，高概率迎来风格收敛回摆；\n"
                "• 当剪刀差跌至 **≤ 8%** 极低分位（科技大幅跑输红利），一旦企稳往往爆发极具弹性的科技超跌反攻！"
            ),
            en=(
                "In liquidity-constrained markets, Broad Tech and Dividend swing like a mean-reverting pendulum. "
                "Plotting both Broad Tech (A+H) and Pure A-Share Tech 20D spreads against H00922 Total Return separates domestic style rotation from offshore HK internet swings."
            ),
        ),
        formula=BiText(
            zh=(
                "Scissors_20D_t (%) = 100 × [ Ret_20D(TechBroad)_t - Ret_20D(H00922.CSI)_t ]\n"
                "Scissors_60D_t (%) = 100 × [ Ret_60D(TechBroad)_t - Ret_60D(H00922.CSI)_t ]\n"
                "AShare_Scissors_20D_t (%) = 100 × [ Ret_20D(TechAShare)_t - Ret_20D(H00922.CSI)_t ]"
            ),
            en=(
                "Scissors_20D_t (%) = 100 × [ Ret_20D(TechBroad)_t - Ret_20D(H00922.CSI)_t ]\n"
                "Scissors_60D_t (%) = 100 × [ Ret_60D(TechBroad)_t - Ret_60D(H00922.CSI)_t ]\n"
                "AShare_Scissors_20D_t (%) = 100 × [ Ret_20D(TechAShare)_t - Ret_20D(H00922.CSI)_t ]"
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
            zh="TMT 与 泛科技 / 中证红利 成交额拥挤度天平比值",
            en="TMT & Broad-Tech to Dividend Turnover Crowding Ratio (x)",
        ),
        tagline=BiText(
            zh="同图对比「TMT/红利成交比」与含新能源及恒科的「泛科技/红利成交比」——直观称量进攻与防守两端的吸金倍数。",
            en="Pairs the classic TMT/Dividend turnover ratio with the full-spectrum Broad-Tech/Dividend liquidity ratio.",
        ),
        data_source=BiText(
            zh="M3.17 TMT占比及泛科技全口径占比（含399808新能源+513180恒科）÷ M4.25 中证红利(000922.CSI)成交额占比",
            en="M3.17 TMT Share (%) and Broad-Tech Share (%) divided by M4.25 CSI Dividend Turnover Share (%)",
        ),
        meaning=BiText(
            zh=(
                "正常平衡市下，TMT 四行业总成交额约为中证红利 100 只成分股总成交额的 **5倍 ~ 9倍**（全口径泛科技约为 **6.5倍 ~ 11倍**）。\n"
                "• 当 TMT/红利比值突破 **10.5x ~ 15x**（或泛科技/红利突破 **12.5x**）时，说明全市场资金一边倒狂炒科技、红利被抽干至极点；\n"
                "• 当 TMT/红利压缩至 **≤ 2.8x** 时，说明全场极度恐慌龟缩在红利里，科技筹码干净彻底。"
            ),
            en=(
                "Normally TMT trades 5x–9x (Broad Tech 6.5x–11x) the daily volume of CSI Dividend. "
                "Spikes above 10.5x (Broad Tech ≥12.5x) reveal one-sided tech mania starving defensive value; compression ≤ 2.8x marks peak defensive huddling."
            ),
        ),
        formula=BiText(
            zh=(
                "TMT_Div_Ratio_t (x) = TMT_Turnover_Share_t / Dividend_Turnover_Share_t\n"
                "BroadTech_Div_Ratio_t (x) = Broad_Tech_Turnover_Share_t / Dividend_Turnover_Share_t"
            ),
            en=(
                "TMT_Div_Ratio_t (x) = TMT_Turnover_Share_t / Dividend_Turnover_Share_t\n"
                "BroadTech_Div_Ratio_t (x) = Broad_Tech_Turnover_Share_t / Dividend_Turnover_Share_t"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="比值跌至 ≤ 2.8x 冰点出清区（全场过度防守、科技筹码干净，逆向关注硬科技弹性机会）。",
                en="Ratio ≤ 2.8x washout floor: Extreme defensive huddling clearing out Tech overhang.",
            ),
            neutral=BiText(
                zh="比值处于 2.8x ~ 10.5x 常态区间：哑铃两端资金交投配比均衡。",
                en="Ratio within 2.8x–10.5x corridor: Balanced offensive vs defensive liquidity.",
            ),
            bearish=BiText(
                zh="比值 ≥ 10.5x（资金极度单边偏向科技）：警示科技端相对红利成交拥挤（风险预警）。",
                en="Ratio ≥ 10.5x: One-sided speculative crowding in Tech relative to Dividend (Warning).",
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
        unit="x",
        name=BiText(
            zh="期指风格久期风向标（IM/IH现货比价 + 远季基差动量 + 全市场压力门控 + 30Y国债）",
            en="Futures Style & Duration Compass (IM/IH Spot + Far Basis Momentum + Stress Gate + 30Y TL)",
        ),
        tagline=BiText(
            zh="双层解耦跨资产投票：Layer 1 剥离分红与存量漂移测相对风格动量，Layer 2 全市场远季基差门控拦截“比烂陷阱”！",
            en="Dual-layer cross-asset style compass: Layer 1 orthogonal relative-style vote + Layer 2 causal 1Y market far-basis hedge stress veto gate.",
        ),
        data_source=BiText(
            zh="中证1000/上证50现货指数比价 + 中金所 IM/IH 远季合约年化基差（DTE 45~142天） + 30年期国债期货 TL（上市前无缝回退 10Y T）",
            en="CSI 1000 / SSE 50 spot index ratio + CFFEX IM/IH far-quarter annualized basis (DTE 45-142d) + 30Y TL futures (10Y T fallback pre-listing)",
        ),
        meaning=BiText(
            zh=(
                "采用**双层解耦架构**将“相对风格方向”与“绝对系统性风险”彻底拆分：\n"
                "• **Layer 1 三正交投票**：① `IM/IH` 现货比价 vs `SMA20`（剥离换月跳空）；② 远季相对基差动量 `SMA5(IM_far − IH_far) vs SMA20`（远季合约降低交割周噪声 5.6 倍，局部差分自动抵消分红季节误差与量化/雪球存量漂移）；③ 长债趋势 `TL > SMA20 & > SMA60` 投防守、`TL < SMA20` 投进攻（通胀债熊不误判为红利避险牛）；\n"
                "• **Layer 2 全市场远季基差压力门控**：`MktBasis = 0.5×(IM_far + IH_far)` 的 5 日均值落入近 1 年滚动底部 20% 分位（或 ≤25% 且弱于 20D 均线）时触发一票否决，严禁在大小盘同步深贴水的“比烂行情”中误判科技进攻。"
            ),
            en=(
                "Dual-layer architecture decouples relative style direction from absolute hedge stress:\n"
                "• Layer 1 (3 Orthogonal Votes): (1) IM/IH spot ratio vs SMA20 (roll-gap free); (2) Far-quarter relative basis momentum SMA5(IM_far - IH_far) vs SMA20 (5.6x less expiry noise and cancels dividend/hedge-stock drift via differencing); (3) Long-bond trend (TL > SMA20 & > SMA60 votes Defense; TL < SMA20 votes Growth).\n"
                "• Layer 2 (Market Far-Basis Stress Gate): When 5D mean of MktBasis = 0.5*(IM_far + IH_far) sits in its causal 1Y bottom 20% pct (or <=25% and < SMA20), Growth signals are vetoed to prevent race-to-the-bottom false entries."
            ),
        ),
        formula=BiText(
            zh=(
                "IM_IH_Spot_t = Spot(IM)_t / Spot(IH)_t;  RelBasis_t = AnnBasis(IM_far)_t - AnnBasis(IH_far)_t;  MktBasis_t = 0.5 × [AnnBasis(IM_far)_t + AnnBasis(IH_far)_t]\n"
                "StressGate = (Pct_250D(SMA5(MktBasis)) ≤ 20%) OR (Pct_250D ≤ 25% AND SMA5 < SMA20);  F2_Growth = (SMA5(RelBasis) > SMA20(RelBasis)) AND NOT StressGate"
            ),
            en=(
                "IM_IH_Spot_t = Spot(IM)_t / Spot(IH)_t;  RelBasis_t = AnnBasis(IM_far)_t - AnnBasis(IH_far)_t;  MktBasis_t = 0.5 × [AnnBasis(IM_far)_t + AnnBasis(IH_far)_t]\n"
                "StressGate = (Pct_250D(SMA5(MktBasis)) ≤ 20%) OR (Pct_250D ≤ 25% AND SMA5 < SMA20);  F2_Growth = (SMA5(RelBasis) > SMA20(RelBasis)) AND NOT StressGate"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="IM/IH 现货比价 > SMA20、IM−IH 远季基差 5D 动量强于 20D，且未触发全市场远季基差压力门控：成长/小盘科技占优（BULLISH_ENTRY）。",
                en="IM/IH spot > SMA20 with rising IM-IH far-basis momentum and healthy market far basis (no stress gate): Growth / Small-Cap Tech.",
            ),
            neutral=BiText(
                zh="风格三因子拉锯、债熊遇大盘占优、或压力门控下小盘逆势反弹降级观察：保持均衡配置或常态红利防守（NEUTRAL_HOLD）。",
                en="Mixed style votes, reflation bond-bear with large-cap lead, or Defensive / Large-Cap Dividend without systemic stress: NEUTRAL_HOLD.",
            ),
            bearish=BiText(
                zh="全市场远季基差落入近 1 年底部 20% 分位触发系统性对冲承压门控（且 IM/IH 走弱或防守 ≥ 2 票）：一票否决科技进攻，输出 WARNING 警示！",
                en="Market far-quarter basis drops into its causal 1Y bottom 20% pct (Systemic Hedge Stress Gate): Vetoes Growth and emits WARNING.",
            ),
            pitfall=BiText(
                zh="切忌拿临期当月合约基差硬套固定阈值：交割周 365/DTE 会将微小滑点放大百倍，且中期分红与对冲存量变化会令绝对基差中枢漂移。",
                en="Never apply fixed thresholds to front-month expiry basis: 365/DTE explodes delivery-week noise and structural dividend/hedge drift shifts absolute levels.",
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
            zh="全景三维总控综合分 & 市场客观状态判定",
            en="Master 3D Composite Score & Objective Market Regime State",
        ),
        tagline=BiText(
            zh="汇聚全系统 44 项核心指标的顶层状态罗盘——仅输出客观综合评分、风控/入场规则触发状态与相对强弱体制，不预设固定仓位比例。",
            en="Top-level regime synthesizer summarizing all 44 core indicators plus objective rule triggers without prescribing fixed portfolio weights.",
        ),
        data_source=BiText(
            zh="模块一(大盘) + 模块二(聪明钱) + 模块三(硬科技) + 模块四(红利与5条清单) 综合合成",
            en="Hierarchical synthesis of Module 1 (Broad), Module 2 (Smart Money), Module 3 (Tech), and Module 4 (Dividend + Checklist)",
        ),
        meaning=BiText(
            zh=(
                "总控引擎遵循**“系统风控触发优先 → 双端拥挤预警次之 → 相对强弱分化第三 → 多空均衡震荡”**五层客观状态判定（由投资者结合自身风险偏好自主决定仓位）：\n"
                "1. **系统性压力触发态（Systemic Stress）**：触发 M2.16 股债双杀或宏观/聪明钱环境分跌破 {systemic_cash_floor_score} 分（信号：风控出场）；\n"
                "2. **双端拥挤预警态（Dual-Overheat Alert）**：TMT 拥挤红灯与红利出场风控规则同时触发（信号：风险预警）；\n"
                "3. **红利相对占优态（Dividend Lead）**：TMT 过热红灯而红利未拥挤，或红利得分 ≥ {defense_tilt_score} 且领先科技 ≥ 10 分；\n"
                "4. **硬科技相对占优态（Hard Tech Lead）**：科技得分 ≥ {offense_tilt_score} 且领先红利 ≥ 10 分、同时 TMT 处于安全区（信号：积极入场）；\n"
                "5. **多空均衡震荡态（Neutral Equilibrium）**：两端评分接近且无极端出场警报触发（信号：中性持有）。"
            ),
            en=(
                "Objective 5-regime diagnostic decision tree (leaving position sizing strictly to the investor):\n"
                "1. Systemic Stress: Stock-Bond Double-Kill active or macro/smart-money score ≤ {systemic_cash_floor_score} (Bearish Exit);\n"
                "2. Dual-Overheat Alert: Both TMT red crowding and Dividend exit rules triggered simultaneously (Warning);\n"
                "3. Dividend Relative Lead: TMT overcrowded while Dividend is uncrowded, or Dividend ≥ {defense_tilt_score} leads Tech by ≥10 pts;\n"
                "4. Hard Tech Relative Lead: Tech score ≥ {offense_tilt_score} leads Dividend by ≥10 pts without TMT red crowding (Bullish Entry);\n"
                "5. Neutral Equilibrium: Balanced module scores with zero extreme exit triggers (Neutral Hold)."
            ),
        ),
        formula=BiText(
            zh="Master_Score = 0.35 × (0.55 × Score_Broad + 0.45 × Score_SmartMoney) + 0.35 × Score_Tech + 0.30 × Score_Dividend",
            en="Master_Score = 0.35 × (0.55 × Score_Broad + 0.45 × Score_SmartMoney) + 0.35 × Score_Tech + 0.30 × Score_Dividend",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="总评分 ≥ 62 且无系统性双杀或拥挤红灯：市场内部广度与聪明钱顺风（积极入场）。",
                en="Master Score ≥ 62 with zero systemic or crowding red alerts: Constructive broad & smart-money environment (Bullish Entry).",
            ),
            neutral=BiText(
                zh="总评分 42 ~ 62 且无极端风控触发：结构分化震荡环境（中性持有）。",
                en="Master Score 42–62 with no extreme exit triggers: Rotational equilibrium environment (Neutral Hold).",
            ),
            bearish=BiText(
                zh="总评分 < 38 或触发股债双杀/双端拥挤警报：系统性或拥挤度风险亮灯（风险预警 / 风控出场）。",
                en="Master Score < 38 or Systemic Double-Kill / Dual-Overheat triggered: Elevated drawdown risk (Warning / Bearish Exit).",
            ),
            pitfall=BiText(
                zh="总控分是跨维度合成温度计，实战决策请同步核查具体是哪一项底层指标或清单规则触发了异动。",
                en="Treat Master Score as a top-level thermometer and always inspect the exact underlying triggered rules.",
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
            zh="科技 vs 红利 20日波动率对比 & 1:1 欧拉方差占比",
            en="Tech vs Dividend 20D Volatility Ratio & 1:1 Euler Variance Share (%)",
        ),
        tagline=BiText(
            zh="客观度量「单位资金下科技波动是红利的几倍」——核算含 20 日相关性的 1:1 等资金欧拉方差贡献与等波动倒数比。",
            en="Measures relative realized volatility and exact covariance-adjusted Euler variance contribution under an objective 1:1 equal-capital benchmark.",
        ),
        data_source=BiText(
            zh="官方泛科技宽基合成指数(000993+000994+399808+513180) 20日年化波动率(Vol_Tech)、中证红利全收益 20日年化波动率(Vol_Div) 与两者 20日收益率相关系数 ρ",
            en="20D annualized volatility of Official Broad Tech Composite (Vol_T) and CSI Dividend Total Return (Vol_D) plus 20D return correlation ρ",
        ),
        meaning=BiText(
            zh=(
                "客观展示进攻端与防守端的波动率量级差异（不绑定任何主观建议仓位）：\n"
                "1. **等波动倒数比（Vol_Div / (Vol_Tech + Vol_Div)）**：刻画两类资产波动率的反比关系（例如科技年化波动 30%、红利 10% 时，等波动倒数比为 25 : 75）；\n"
                "2. **1:1 等资金基准下的科技欧拉方差占比**：计入两者 20 日相关系数 ρ 后，衡量同等本金下硬科技贡献了多少比例的组合方差波动，超过 **82%** 时提示科技端波动率相对红利急剧放大；当读数 **> 100%** 时，并非红利没有波动，而是两者处于强负相关（ρ < −σ_D/σ_T）下红利产生负风险贡献、起反向减震作用（欧拉加总恒满足 科技 + 红利 = 100%）。"
            ),
            en=(
                "Provides a pure volatility and covariance benchmark independent of subjective portfolio weights: "
                "(1) Inverse-Volatility Ratio (Vol_D / (Vol_T + Vol_D)), and "
                "(2) Exact 1:1 Equal-Capital Tech Euler Variance Share incorporating 20D correlation ρ—flashing Warning when Tech variance dominance reaches ≥82%. "
                "Readings >100% do not mean Dividend has zero volatility; under strong negative correlation (ρ < -σ_D/σ_T), Dividend contributes negative marginal variance (active hedging offset, with Tech + Dividend ≡ 100%)."
            ),
        ),
        formula=BiText(
            zh=(
                "InvVol_Tech_Ratio (%) = 100 × Vol_Div_20D / (Vol_Tech_20D + Vol_Div_20D)\n"
                "EqualCap_Tech_Var_Share (%) = 100 × (σ_T² + ρ_{T,D} σ_T σ_D) / (σ_T² + σ_D² + 2 ρ_{T,D} σ_T σ_D)"
            ),
            en=(
                "InvVol_Tech_Ratio (%) = 100 × Vol_Div_20D / (Vol_Tech_20D + Vol_Div_20D)\n"
                "EqualCap_Tech_Var_Share (%) = 100 × (σ_T² + ρ_{T,D} σ_T σ_D) / (σ_T² + σ_D² + 2 ρ_{T,D} σ_T σ_D)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="1:1 科技方差占比处于 45% ~ 75%：科技与红利波动率比值处于历史温和常态。",
                en="1:1 Tech variance share between 45% and 75%: Normal relative volatility regime.",
            ),
            neutral=BiText(
                zh="1:1 科技方差占比 75% ~ 82%：科技波动弹性有所放大。",
                en="1:1 Tech variance share 75%–82%: Moderately elevated Tech volatility relative to Dividend.",
            ),
            bearish=BiText(
                zh="1:1 科技方差占比 ≥ 82%：科技端短期波动率相对红利达到 2.2 倍以上极值（风险预警）。",
                en="1:1 Tech variance share ≥ 82%: Tech realized volatility is ≥2.2x Dividend volatility (Warning).",
            ),
            pitfall=BiText(
                zh="当红利自身波动率极低（如 <10%）时，即便科技未大幅波动，1:1 科技方差占比也会明显抬升并降低触发负相关突破的门槛；当两者强负相关（ρ < −σ_D/σ_T）使读数突破 100% 时，并非红利无波动，而是红利贡献了负方差（反向减震），请结合绝对年化波动率与相关系数 ρ 一并研判。",
                en="Compressed Dividend vol (<10%) elevates the 1:1 Tech share toward 100% and lowers the negative-correlation threshold; readings >100% arise specifically under strong negative correlation (ρ < -σ_D/σ_T) where Dividend provides negative risk contribution (hedging offset), not zero Dividend vol — inspect absolute 20D vols alongside ρ.",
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
                "1. 篮子合成收益：Ret_Basket_t = Sum_i( w_capped_i,t-1 × Ret_i,t )，采用 T-1 自由流通市值加权并实施 15% 单股权重上限封顶（防万亿巨头绑架赛道）；\n"
                "2. 相对强弱归一化：RS_t = 100 × (Close_Basket_t / Close_CSI300_t) / Base_0\n"
                "3. 横轴相对趋势（X）：RS_Ratio_t = 100 + 10 × ZScore_{rrg_window}×3( EMA_{rrg_window}(RS)_t )\n"
                "4. 纵轴超额加速度（Y）：RS_Momentum_t = 100 + 10 × ZScore_{rrg_window}×3( Diff_k(RS_Ratio)_t ),  k = max(1, ⌊{rrg_window}/3⌋)"
            ),
            en=(
                "1. Basket Synthesis: Ret_Basket_t = Sum_i( w_capped_i,t-1 × Ret_i,t ) using T-1 free-float market-cap weights with a 15% single-stock weight cap;\n"
                "2. Normalized Relative Strength: RS_t = 100 × (Close_Basket_t / Close_CSI300_t) / Base_0\n"
                "3. X-Axis (Trend): RS_Ratio_t = 100 + 10 × ZScore_{rrg_window}×3( EMA_{rrg_window}(RS)_t )\n"
                "4. Y-Axis (Velocity): RS_Momentum_t = 100 + 10 × ZScore_{rrg_window}×3( Diff_k(RS_Ratio)_t ),  k = max(1, ⌊{rrg_window}/3⌋)"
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
        unit="RMB",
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
                "自选股诊断执行严格的**自上而下三级共振体检**：\n"
                "• **第一级（大盘总闸门）**：若大盘模块 < 35 分系统风险爆发，所有个股一票否决提示避险；\n"
                "• **第二级（所属板块水位）**：检查父板块（如 `SECTOR:CN_SUB`）是否拥挤过热（≥90%分位），同时计算**个股相对父板块的20日超额收益**——识别跑赢板块的前排真龙头（Alpha > 0）；\n"
                "• **第三级（2倍ATR人民币波动参考位）**：将复权序列前向锚定至当日真实人民币盘口价尺度（QFQ at T），用 Wilder 平滑计算 {atr_window} 日 ATR，输出 `现价 - 2 × ATR` 真实盘口参考位（同时输出近20日高点吊灯止损位）。"
            ),
            en=(
                "Top-down 3-Level Resonance filter for individual stocks:\n"
                "• Level 1 (Macro Gate): Flags systemic risk if Broad Market score < 35;\n"
                "• Level 2 (Sector Crowding & Relative Alpha): Checks parent sector crowding (<90th pct) and 20D alpha vs its own sector;\n"
                "• Level 3 (2×ATR RMB Volatility Reference): Scales adjusted bars to current unadjusted RMB quote level, computes Wilder's {atr_window}D ATR, and reports `Raw_Close - 2 × RMB_ATR`."
            ),
        ),
        formula=BiText(
            zh=(
                "Alpha_vs_Sector_20D (%) = 100 × [ (Close_Stock / Close_Sector)_t / (Close_Stock / Close_Sector)_t-20 - 1 ]\n"
                "TR_t = max( QFQ_High_t - QFQ_Low_t, |QFQ_High_t - QFQ_Close_t-1|, |QFQ_Low_t - QFQ_Close_t-1| ),   RMB_ATR_{atr_window} = WilderEMA_{atr_window}(TR)\n"
                "Stop_Loss_2ATR = Raw_Close_t - 2.0 × RMB_ATR_{atr_window}   (Chandelier_20D = Max_20D(QFQ_High) - 2.0 × RMB_ATR_{atr_window})"
            ),
            en=(
                "Alpha_vs_Sector_20D (%) = 100 × [ (Close_Stock / Close_Sector)_t / (Close_Stock / Close_Sector)_t-20 - 1 ]\n"
                "TR_t = max( QFQ_High_t - QFQ_Low_t, |QFQ_High_t - QFQ_Close_t-1|, |QFQ_Low_t - QFQ_Close_t-1| ),   RMB_ATR_{atr_window} = WilderEMA_{atr_window}(TR)\n"
                "Stop_Loss_2ATR = Raw_Close_t - 2.0 × RMB_ATR_{atr_window}   (Chandelier_20D = Max_20D(QFQ_High) - 2.0 × RMB_ATR_{atr_window})"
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
