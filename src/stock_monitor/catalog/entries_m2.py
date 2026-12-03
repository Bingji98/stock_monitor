"""Bilingual indicator specifications for Module 2 (Futures & Options Smart Money)."""

from __future__ import annotations

from stock_monitor.catalog.schema import BiText, IndicatorDocSpec, SignalPlaybook

ENTRIES_M2: tuple[IndicatorDocSpec, ...] = (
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
                "Expected_Div_Pts_t = Spot_t × DivYield_Ann × (DTE / 365)\n"
                "Ann_Basis_t (%) = 100 × [ (Futures_t + Expected_Div_Pts_t - Spot_t) / Spot_t ] × (365 / DTE)"
            ),
            en=(
                "Expected_Div_Pts_t = Spot_t × DivYield_Ann × (DTE / 365)\n"
                "Ann_Basis_t (%) = 100 × [ (Futures_t + Expected_Div_Pts_t - Spot_t) / Spot_t ] × (365 / DTE)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="IM 年化基差站上 ≥ +{im_squeeze_premium_ann_pct}%（机构主动升水逼空做多），或深贴水后伴随 M2.11 空头减仓快速收敛。",
                en="IM annualized basis ≥ +{im_squeeze_premium_ann_pct}% (institutional bullish premium squeeze) or rapid discount repair.",
            ),
            neutral=BiText(
                zh="IM 年化基差处于 {im_deep_discount_ann_pct}% ~ +{im_squeeze_premium_ann_pct}%（国内量化中性与对冲产品常态贴水走廊）。",
                en="IM annualized basis between {im_deep_discount_ann_pct}% and +{im_squeeze_premium_ann_pct}% (normal hedging carry corridor).",
            ),
            bearish=BiText(
                zh="IM 年化基差跌至 ≤ {im_deep_discount_ann_pct}% 深度贴水：空头对冲盘与衍生品敲入压力沉重（风险预警）。",
                en="IM annualized basis ≤ {im_deep_discount_ann_pct}% deep discount: Heavy hedging/autocall pressure (Warning).",
            ),
            pitfall=BiText(
                zh="临近交割日（DTE 极小）会放大年化乘数，系统在交割日前自动切换至下一顺位活跃合约并屏蔽 DTE ≤ 0 异常点。",
                en="Near expiry tiny DTE magnifies annualization; the ingestion layer rolls before expiry day and guards DTE > 0.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M2.10",
        module_id="smart_money",
        category="core_indicator",
        polarity="momentum_up",
        unit="pp",
        name=BiText(
            zh="股指期货跨期期限结构斜率（远季 - 当月）",
            en="Index Futures Term Structure Slope (Far Quarter minus Front Month, pp)",
        ),
        tagline=BiText(
            zh="同图对比 IM 当月与远季两条分红修正年化基差率及其差值（百分点 pp）——看贴水到底是近端更深还是远端更深。",
            en="Overlays Far-Quarter vs Front-Month IM dividend-adjusted annualized basis and their spread in percentage points (pp).",
        ),
        data_source=BiText(
            zh="中金所 IM（中证1000）远季合约与当月合约收盘价、各自剩余到期天数(DTE)及对应预期分红补点",
            en="CFFEX IM far-quarter & front-month contract prices, individual DTEs, and expected dividend points",
        ),
        meaning=BiText(
            zh=(
                "M2.10 将 **远季合约分红修正年化基差率** 减去 **当月合约分红修正年化基差率**（单位为**百分点 pp**），并在同一零轴坐标系下同时画出「跨期斜率、远季IM基差、当月IM基差」三条线：\n"
                "• **斜率 > 0pp**：远季年化贴水浅于当月（即使两份合约都贴水，眼下当月的年化贴水更深）；\n"
                "• **斜率 = 0pp（等基差零轴）**：两份合约的年化基差率相等（例如同为 -8%），注意零轴代表“等基差”而非期货=现货的“平水”；\n"
                "• **斜率 < 0pp**：远季年化贴水深于当月。"
            ),
            en=(
                "M2.10 subtracts Front-Month IM dividend-adjusted annualized basis (%) from Far-Quarter IM annualized basis (%), reported in percentage points (pp), "
                "and plots all three curves (Slope, Far IM Basis, Front IM Basis) on a unified zero-anchored axis:\n"
                "• Slope > 0pp: Far-quarter annualized discount is shallower than front-month;\n"
                "• Slope = 0pp: Equal annualized basis across both expiries (even if both sit at -8% discount);\n"
                "• Slope < 0pp: Far-quarter annualized discount is deeper than front-month."
            ),
        ),
        formula=BiText(
            zh=(
                "AnnBasis_Front_t (%) = 100 × [ (Futures_Front_t + DivPts_Front_t - Spot_t) / Spot_t ] × (365 / DTE_Front)\n"
                "AnnBasis_Far_t (%) = 100 × [ (Futures_Far_t + DivPts_Far_t - Spot_t) / Spot_t ] × (365 / DTE_Far)\n"
                "Term_Slope_t (pp) = AnnBasis_Far_t (%) - AnnBasis_Front_t (%)"
            ),
            en=(
                "AnnBasis_Front_t (%) = 100 × [ (Futures_Front_t + DivPts_Front_t - Spot_t) / Spot_t ] × (365 / DTE_Front)\n"
                "AnnBasis_Far_t (%) = 100 × [ (Futures_Far_t + DivPts_Far_t - Spot_t) / Spot_t ] × (365 / DTE_Far)\n"
                "Term_Slope_t (pp) = AnnBasis_Far_t (%) - AnnBasis_Front_t (%)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="斜率 ≥ +0.5pp 且远季年化贴水温和（> -6%）：远期定价稳健，中期预期显著优于近端短线扰动。",
                en="Slope ≥ +0.5pp with shallow far-quarter discount (> -6%): Constructive medium-term institutional pricing.",
            ),
            neutral=BiText(
                zh="斜率在 -8pp ~ +0.5pp 常态区间波动，或虽斜率转负但由当月贴水大幅快速修复驱动（双腿均在收敛）。",
                en="Slope within -8pp to +0.5pp, or negative slope driven by rapid front-month basis repair while far-quarter holds steady.",
            ),
            bearish=BiText(
                zh="斜率 ≤ -8pp **且** 远季基差单日主动下沉走阔（< -0.5pp）：机构正在远季合约集中加挂中长期空头套保（风险预警）。",
                en="Slope ≤ -8pp WITH active far-quarter basis widening (< -0.5pp/day): Heavy medium-term short hedging.",
            ),
            pitfall=BiText(
                zh="实战核心避坑：斜率由正翻负时必须看「是哪条腿动了」！若远季贴水也在收窄，只是当月贴水收敛快得多（如当月从 -18% 修复到 -8%），斜率下行反而是近端急剧回暖的结果，切忌单凭负斜率误读为“市场突然看空远期”。",
                en="Crucial attribution rule: when slope drops from positive to negative, check WHICH leg moved! If both legs narrowed their discounts but Front repaired much faster than Far, the drop reflects bullish front-month relief—not new far-quarter bearishness.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M2.11",
        module_id="smart_money",
        category="core_indicator",
        polarity="regime_compass",
        unit="%",
        name=BiText(
            zh="期指 持仓量(OI) × 价格 × 基差 三维共振状态",
            en="Futures Open Interest (OI) × Price × Basis 3D Resonance",
        ),
        tagline=BiText(
            zh="分辨行情是“真金白银增仓主升”、“空头回补假反弹”还是“恐慌增仓杀跌”。",
            en="Classifies futures microstructure into Long Buildup, Short Covering, Long Liquidation, or Panic Shorting.",
        ),
        data_source=BiText(
            zh="中金所 IM 全市场四合约汇总总持仓量(Total OI) 5日变化率、现货价格变化与基差变化",
            en="CFFEX IM 4-contract aggregate Open Interest (Total OI) 5D % change, spot return, and annualized basis shift",
        ),
        meaning=BiText(
            zh=(
                "单看涨跌不知真假，加入**全合约汇总持仓量（Total OI，当月+下月+随后两季月未平仓合约总数，消除换月断层）**与**基差变化**才能看清主力底牌：\n"
                "1. **增仓上行 + 基差走强** = 多头主动进攻建仓（最健康主升浪）；\n"
                "2. **减仓上行 + 贴水急收** = 空头止损平仓推升（逼空修复，持续性取决于后续有无新多接力）；\n"
                "3. **增仓下跌 + 贴水恶化** = 空头主动砸盘建仓（最危险主跌浪，严禁盲目接飞刀）；\n"
                "4. **减仓下跌** = 多头止损离场尾声（离见底不远）。"
            ),
            en=(
                "Combining price direction, product-wide Open Interest (sum of all 4 listed contracts, eliminating roll cliffs), and basis shifts decodes institutional intent:\n"
                "• OI↑ + Price↑ + Basis↑ = Genuine Long Buildup (strongest trend);\n"
                "• OI↓ + Price↑ = Short-Covering Rally;\n"
                "• OI↑ + Price↓ + Basis↓ = Aggressive Short Attack (dangerous); \n"
                "• OI↓ + Price↓ = Long Liquidation washout (nearing exhaustion)."
            ),
        ),
        formula=BiText(
            zh=(
                "OI_Chg_5D_t (%) = 100 × (Total_OI_t / Total_OI_{t-5} - 1)\n"
                "Resonance_State_t = classify( Δ_1D Spot, Δ_1D Total_OI, Δ_1D AnnBasis )"
            ),
            en=(
                "OI_Chg_5D_t (%) = 100 × (Total_OI_t / Total_OI_{t-5} - 1)\n"
                "Resonance_State_t = classify( Δ_1D Spot, Δ_1D Total_OI, Δ_1D AnnBasis )"
            ),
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
                "正常宏观环境下，增长预期驱动市场时**股债呈负相关（跷跷板效应）**：股市跌时国债涨，哑铃里的国债与红利能有效缓冲回撤。"
                "但当爆发**系统性流动性危机、赎回负反馈或资金面剧烈收紧**时，机构被迫“卖股又卖债换现金”，股债相关性跳升为显著正相关且近 10 日同步下跌（**股债双杀 Double-Kill**）——这是总控引擎最高优先级的系统性压力风控触发器！"
            ),
            en=(
                "Under normal growth shocks, stocks and 30Y bonds are negatively correlated (natural hedge). "
                "When systemic liquidity squeezes or redemption cascades hit, institutions liquidate BOTH equities and long bonds for cash—turning correlation positive while both fall over 10D ('Double-Kill'), triggering our top-priority Systemic Stress alert."
            ),
        ),
        formula=BiText(
            zh=(
                "Corr_SB_t = Corr_{corr_window}( Ret_CSI300, Ret_TL30Y )_t\n"
                "Double_Kill_Alert = (Corr_SB_t ≥ {stock_bond_pos_corr}) AND (Ret_10D(CSI300) < -2.5%) AND (Ret_10D(TL30Y) < -0.4%)"
            ),
            en=(
                "Corr_SB_t = Corr_{corr_window}( Ret_CSI300, Ret_TL30Y )_t\n"
                "Double_Kill_Alert = (Corr_SB_t ≥ {stock_bond_pos_corr}) AND (Ret_10D(CSI300) < -2.5%) AND (Ret_10D(TL30Y) < -0.4%)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="股债相关性 ≤ {stock_bond_neg_corr} 且收益率曲线温和陡峭化：股债对冲与科技-红利轮动效率最高。",
                en="Correlation ≤ {stock_bond_neg_corr} with reflationary curve steepening: Optimal diversification tailwind.",
            ),
            neutral=BiText(
                zh="相关性在 {stock_bond_neg_corr} ~ +{stock_bond_pos_corr} 之间，且未触发双杀：温和流动性充裕环境（偶尔股债双牛）。",
                en="Correlation between {stock_bond_neg_corr} and +{stock_bond_pos_corr} without joint drawdown: Benign liquidity.",
            ),
            bearish=BiText(
                zh="相关性 ≥ +{stock_bond_pos_corr} 且股债近 10 日同步下跌（触发股债双杀警报）：拉响系统性流动性风险警报！",
                en="Correlation ≥ +{stock_bond_pos_corr} WITH simultaneous 10D equity & bond drops (Double-Kill!): Systemic stress alert.",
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
        unit="ratio",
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
