"""Bilingual indicator specifications for Module 2 (Options & Futures Smart Money Radar: M2.09 - M2.18)."""

from __future__ import annotations

from stock_monitor.catalog.schema import BiText, IndicatorDocSpec, SignalPlaybook

ENTRIES_M2: tuple[IndicatorDocSpec, ...] = (
    # =========================================================================
    # MODULE 2: Options & Futures Smart Money Radar (M2.09 - M2.18)
    #   - Index Futures Core (3): M2.09, M2.10, M2.11
    #   - Options Smart-Money Suite (4): M2.12, M2.13, M2.14, M2.15
    #   - Cross-Asset & Offshore Macro (3): M2.16, M2.17, M2.18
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
                "当 IM 出现极端深贴水（≤ {im_deep_discount_ann_pct}%）时，空头套保成本极高，一旦企稳极易引发逼空修复；反之显著升水代表期货多头主动进场。"
            ),
            en=(
                "Raw futures basis is distorted during May–July dividend ex-dates because futures price in post-dividend index levels. "
                "Adjusting for expected remaining dividend yield reveals true hedging pressure—especially on small-cap IM (CSI 1000), "
                "where extreme discounts (≤ {im_deep_discount_ann_pct}%) reflect heavy hedging/autocall pressure while premiums ≥ +{im_squeeze_premium_ann_pct}% signal bullish squeeze."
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
                "• **斜率 = 0pp（等基差零轴）**：两份合约的年化基差率相等（例如同为 -8%），零轴代表“等基差”而非期货=现货的“平水”；\n"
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
            zh="期指持仓量价三维共振 & 前20席位净空比",
            en="Futures OI-Price-Basis Resonance & Top-20 Member Net Short (%)",
        ),
        tagline=BiText(
            zh="一张图合并全合约持仓变动、机构前20席位净空比与日内投机度——穿透增仓主升、空头回补与增仓砸盘。",
            en="Unifies roll-cleaned 5D Open Interest change, CFFEX Top-20 member net short %, and Vol/OI turnover heat.",
        ),
        data_source=BiText(
            zh="中金所 IM 四合约汇总持仓量(Total OI)、盘后前20会员多空持仓 XML 龙虎榜与日成交/持仓比(Vol/OI)",
            en="CFFEX IM 4-contract Total OI, official Top-20 member long/short XML disclosures, and daily Volume/OI ratio",
        ),
        meaning=BiText(
            zh=(
                "将期指微观持仓与席位结构高度浓缩为三条正交曲线与底部三维共振定性：\n"
                "1. **IM 5日持仓变动（剔除换月跳变）+ 三维共振**：增仓上行+基差走强为真多头建仓；减仓反弹+贴水收敛为空头回补；增仓破位+贴水走阔为空头主动杀跌；\n"
                "2. **前20会员净空单占比**：因中性私募天然空头套保，绝对值为正是常态，核心跟踪其**近3年分位回落**（空头减压）；\n"
                "3. **日内投机度（Vol/OI）**：突破 {speculation_vol_oi_warn}x 代表高频短炒压倒隔夜配置，盘面分歧加剧。"
            ),
            en=(
                "Consolidates index-futures positioning and institutional seat structure into one card:\n"
                "• Roll-cleaned 5D Total OI % change + 3D OI×Price×Basis state (Long Buildup, Short Covering, or Panic Shorting);\n"
                "• CFFEX Top-20 member Net Short % of Total OI (evaluated via 3Y percentile rollover);\n"
                "• Intraday Speculation Vol/OI (> {speculation_vol_oi_warn}x flags excessive intraday churning)."
            ),
        ),
        formula=BiText(
            zh=(
                "OI_Chg_5D_t (%) = 100 × (Clean_Total_OI_t / Clean_Total_OI_{t-5} - 1)\n"
                "Net_Short_Ratio_t (%) = 100 × (Top20_Short_OI_t - Top20_Long_OI_t) / Total_OI_t\n"
                "Speculation_Vol_OI_t (x) = Futures_Volume_t / Total_OI_t"
            ),
            en=(
                "OI_Chg_5D_t (%) = 100 × (Clean_Total_OI_t / Clean_Total_OI_{t-5} - 1)\n"
                "Net_Short_Ratio_t (%) = 100 × (Top20_Short_OI_t - Top20_Long_OI_t) / Total_OI_t\n"
                "Speculation_Vol_OI_t (x) = Futures_Volume_t / Total_OI_t"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="触发「多头增仓上攻」或「空头回补筑底」，或前20席位净空比处于 ≥ {net_short_extreme_pct}% 极值后5日拐头回落。",
                en="3D state in 'bullish_long_build' / 'short_covering_bottom', or Top-20 net short ≥ {net_short_extreme_pct}th pct rolling over downward.",
            ),
            neutral=BiText(
                zh="三维状态处于均衡震荡，前20净空比分位平稳且 Vol/OI < {speculation_vol_oi_warn}x。",
                en="3D state in neutral equilibrium with moderate Top-20 net short percentile and Vol/OI < {speculation_vol_oi_warn}x.",
            ),
            bearish=BiText(
                zh="触发「空头增仓杀跌（panic_short_build）」（风控出场），或日内投机度 Vol/OI ≥ {speculation_vol_oi_warn}x（过热预警）。",
                en="'panic_short_build' (falling spot + surging OI + widening discount -> Bearish Exit) or Vol/OI ≥ {speculation_vol_oi_warn}x (Warning).",
            ),
            pitfall=BiText(
                zh="切勿把“前20席位净空单 > 0”当成机构裸做空——ETF做市商与量化中性天然持空单对冲现货多头，必须结合三维共振与近3年分位阅读。",
                en="Never treat raw Net Short > 0 as naked bearishness; market-neutral funds hold structural short hedges—read 3Y percentiles alongside 3D resonance.",
            ),
        ),
    ),
    # =========================================================================
    # Four-Pillar Institutional Options Smart-Money Suite (M2.12 - M2.15)
    # =========================================================================
    IndicatorDocSpec(
        indicator_id="M2.12",
        module_id="smart_money",
        category="core_indicator",
        polarity="sweet_spot",
        unit="%",
        name=BiText(
            zh="沪深300期权（IO/510300）隐波、持仓/成交 PCR & 25D 偏度",
            en="CSI 300 Options (IO/510300) ATM iVIX, OI/Vol PCR & 25D Skew",
        ),
        tagline=BiText(
            zh="大盘蓝筹期权四维定价面板——同时区分机构过夜「持仓PCR保护墙」、日内「成交PCR」与 25D 虚值偏度。",
            en="4-curve large-cap option surface separating institutional overnight OI Put/Call wall, intraday Volume PCR, ATM iVIX, and 25D Skew.",
        ),
        data_source=BiText(
            zh="中金所沪深300股指期权(IO)日结全链与上交所华泰柏瑞300ETF期权(510300)实时 T 型报价及 BS 隐波反解",
            en="CFFEX IO official settlement option chains & live SSE 510300 ETF Option Greeks via damped-Newton Black-Scholes inversion",
        ),
        meaning=BiText(
            zh=(
                "大盘蓝筹期权反映险资、公募与外资对核心资产的尾部定价，四条曲线各司其职：\n"
                "1. **平值隐波（ATM iVIX, %）**：未来30日预期波动率；急跌冲高至 ≥22% 往往对应恐慌极值；\n"
                "2. **持仓 PCR（OI PCR, x）**：全链未平仓认沽/认购比，代表**机构过夜结构性保护墙**（比单日成交PCR稳定得多）；\n"
                "3. **成交 PCR（Vol PCR, x）**：日内认沽/认购交投热度，与持仓PCR对比可知日内是在抢沽还是抢购；\n"
                "4. **25D 偏度（IV_Call25D - IV_Put25D, pp）**：负值越深（≤ -5pp）代表暴跌保险越昂贵；翻正冲高（≥ +3.5pp）代表散户抢买虚值看涨彩票（FOMO预警）。"
            ),
            en=(
                "Decomposes large-cap option smart money into four orthogonal series:\n"
                "1. ATM iVIX (%): 30D implied volatility level;\n"
                "2. Open-Interest PCR (x): Overnight institutional put-vs-call positioning wall;\n"
                "3. Volume PCR (x): Intraday put-vs-call trading flow;\n"
                "4. 25-Delta Skew (IV_Call25D - IV_Put25D, pp): Deeply negative (≤ -5pp) signals expensive crash-put protection; strongly positive (≥ +3.5pp) warns of retail call-buying euphoria."
            ),
        ),
        formula=BiText(
            zh=(
                "iVIX_ATM (%) = OI_Weighted_Mean( IV_k | 0.32 ≤ |Delta_k| ≤ 0.65 )\n"
                "OI_PCR (x) = Sum(Put_OI) / Sum(Call_OI),   Vol_PCR (x) = Sum(Put_Vol) / Sum(Call_Vol)\n"
                "Skew_25D (pp) = Median(IV_Call, 0.16..0.36Δ) - Median(IV_Put, -0.36..-0.16Δ)"
            ),
            en=(
                "iVIX_ATM (%) = OI_Weighted_Mean( IV_k | 0.32 ≤ |Delta_k| ≤ 0.65 )\n"
                "OI_PCR (x) = Sum(Put_OI) / Sum(Call_OI),   Vol_PCR (x) = Sum(Put_Vol) / Sum(Call_Vol)\n"
                "Skew_25D (pp) = Median(IV_Call, 0.16..0.36Δ) - Median(IV_Put, -0.36..-0.16Δ)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="iVIX ≥ 22% +（持仓PCR 或 成交PCR ≥ 0.80x）+ 25D偏度 ≤ -5.0pp：大盘认沽保护极度拥挤，逆向恐慌见底信号。",
                en="iVIX ≥ 22% + (OI PCR or Vol PCR ≥ 0.80x) + 25D Skew ≤ -5.0pp: Contrarian put-protection climax.",
            ),
            neutral=BiText(
                zh="iVIX 处于 13% ~ 21%，持仓/成交 PCR 在 0.55x ~ 0.80x，25D偏度在 -5pp ~ +3.5pp 常态波动。",
                en="iVIX in 13%–21%, OI/Vol PCR in 0.55x–0.80x, and 25D Skew within -5pp to +3.5pp.",
            ),
            bearish=BiText(
                zh="iVIX ≥ 21% 且 25D偏度 ≥ +3.5pp（虚值认购抢筹过热预警），或 iVIX ≥ 26% 极端波动放大。",
                en="iVIX ≥ 21% with 25D Skew ≥ +3.5pp (upside call-FOMO crowding warning) or iVIX ≥ 26% acute turbulence.",
            ),
            pitfall=BiText(
                zh="A 股急涨行情常出现“指数与隐波同涨”，必须结合 25D 偏度正负号：正偏度飙升是看涨彩票过热，深负偏度飙升才是恐慌买沽。",
                en="In China A-shares, iVIX can rise during sharp rallies too—always inspect 25D Skew sign (+ call FOMO vs - put fear) alongside OI PCR.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M2.13",
        module_id="smart_money",
        category="core_indicator",
        polarity="sweet_spot",
        unit="%",
        name=BiText(
            zh="中证1000股指期权（MO）隐波、持仓/成交 PCR & 25D 偏度",
            en="CSI 1000 Index Options (CFFEX MO) ATM IV, OI/Vol PCR & 25D Skew",
        ),
        tagline=BiText(
            zh="A股小盘成长、雪球敲入对冲与量化指增保护的主战场——提前捕捉中小盘流动性踩踏或逼空。",
            en="Primary A-share small-cap, snowball-autocall & quant-DMA tail-risk battlefield from official CFFEX MO option chains.",
        ),
        data_source=BiText(
            zh="中金所中证1000股指期权(MO)全行权价官方日结行情、持仓量/成交量与 BS 精确反解波动率曲面",
            en="CFFEX MO (CSI 1000 Index Options) full-chain settlement prices, OI/Volume, and BS-inverted 25D Skew",
        ),
        meaning=BiText(
            zh=(
                "相比沪深300，A 股真正的弹性与尾部脆性集中在中小盘（中证1000）：券商场外雪球对冲、私募指增尾部保护均高度集中在 **中金所 MO 期权**。\n"
                "• MO 常态隐波中枢（~22.6%）与负偏度中枢（~-5.9pp）显著深于大盘 IO 期权；\n"
                "• 当小盘发生流动性挤兑时，MO 隐波会率先突破 30%~35%、25D 偏度深跌破 -8pp；而当小盘成长主升狂热时，MO 负偏度会迅速收敛甚至翻正（≥ +1.2pp）。"
            ),
            en=(
                "Small-cap tail risk, OTC autocall ('Snowball') gamma hedging, and quant-fund protection concentrate heavily in CFFEX MO (CSI 1000) options:\n"
                "• MO carries a structurally higher median IV (~22.6%) and deeper negative put skew (~-5.9pp) than large-cap IO;\n"
                "• Micro/small-cap liquidity squeezes drive MO IV above 30%–35% with Skew ≤ -8pp, whereas speculative small-cap manias flip MO Skew above +1.2pp."
            ),
        ),
        formula=BiText(
            zh=(
                "MO_IV_ATM (%) = OI_Weighted_Mean( IV_k | 0.32 ≤ |Delta_k| ≤ 0.65, Nearest DTE ≥ 5 )\n"
                "MO_OI_PCR (x) = Sum(MO_Put_OI) / Sum(MO_Call_OI),   MO_Vol_PCR (x) = Sum(MO_Put_Vol) / Sum(MO_Call_Vol)\n"
                "MO_Skew_25D (pp) = Median(MO_IV_Call25D) - Median(MO_IV_Put25D)"
            ),
            en=(
                "MO_IV_ATM (%) = OI_Weighted_Mean( IV_k | 0.32 ≤ |Delta_k| ≤ 0.65, Nearest DTE ≥ 5 )\n"
                "MO_OI_PCR (x) = Sum(MO_Put_OI) / Sum(MO_Call_OI),   MO_Vol_PCR (x) = Sum(MO_Put_Vol) / Sum(MO_Call_Vol)\n"
                "MO_Skew_25D (pp) = Median(MO_IV_Call25D) - Median(MO_IV_Put25D)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="MO 隐波 ≥ 30% +（MO持仓PCR 或 成交PCR ≥ 0.92x）+ MO 25D偏度 ≤ -8.0pp：小盘恐慌买沽达极值，左侧出清高赔率区。",
                en="MO IV ≥ 30% + (MO OI PCR or Vol PCR ≥ 0.92x) + MO 25D Skew ≤ -8.0pp: Small-cap put-hedging capitulation climax.",
            ),
            neutral=BiText(
                zh="MO 隐波处于 16% ~ 30%，持仓/成交 PCR 在 0.65x ~ 0.92x，25D偏度在 -8.0pp ~ +1.2pp 常态走廊。",
                en="MO IV in 16%–30%, PCR in 0.65x–0.92x, and 25D Skew within -8.0pp to +1.2pp.",
            ),
            bearish=BiText(
                zh="MO 隐波 ≥ 28% 且 25D偏度 ≥ +1.2pp（小盘看涨期权投机过热），或 MO 隐波 ≥ 34.5% 尾部剧烈震荡预警。",
                en="MO IV ≥ 28% with 25D Skew ≥ +1.2pp (small-cap call speculation froth) or MO IV ≥ 34.5% tail-volatility alert.",
            ),
            pitfall=BiText(
                zh="由于场外衍生品做市商对冲盘存在，MO 25D 偏度常年为负（中位数约 -6pp），切勿用沪深300的 0 轴标准机械套用 MO 偏度。",
                en="Because OTC exotic dealers structurally hedge downside knock-ins in MO, MO 25D Skew averages ~-6pp—evaluate against MO's own 3Y percentiles.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M2.14",
        module_id="smart_money",
        category="core_indicator",
        polarity="contrarian_value",
        unit="pp",
        name=BiText(
            zh="期权波动率风险溢价 VRP（隐波减20日实现波动率 IV - RV20）",
            en="Option Volatility Risk Premium VRP (Implied Vol minus 20D Realized Vol, pp)",
        ),
        tagline=BiText(
            zh="期权定价最核心的第一性指标——一眼分辨“实波已平息但隐波虚高=黄金恐慌买点”与“实波击穿隐波=真崩盘倒挂”。",
            en="First-principles option edge separating overpriced fear insurance (IV >> RV20) from dangerous realized-vol inversions (RV20 > IV).",
        ),
        data_source=BiText(
            zh="沪深300(IO/510300)与中证1000(MO)平值隐含波动率 减去 对应现货指数20日因果年化实现波动率(RV20)",
            en="CSI 300 (IO) & CSI 1000 (MO) ATM Implied Volatility minus 20D annualized close-to-close Realized Volatility (RV20)",
        ),
        meaning=BiText(
            zh=(
                "单看隐含波动率（iVIX）高低极易误判：同样是 25% 的隐波，若现货 20 日真实波动率（RV20）只有 15%，说明期权市场计入了 **+10pp 的超额恐慌溢价（VRP >> 0）**，往往对应错杀后的高赔率买点；"
                "反之若现货正在剧烈崩跌、RV20 飙升至 35% 而隐波只有 25%，**VRP 跌破零轴深陷负值（隐波 < 实波倒挂）**，说明真实冲击远超期权交易员预期，期权卖方被迫止损对冲（Negative Gamma 助跌），此时绝不可盲目抄底！"
            ),
            en=(
                "Raw IV alone is ambiguous without comparing against actual spot turbulence (RV20):\n"
                "• VRP = IV - RV20 >> 0 (≥ +5.5pp): Spot volatility is subsiding while option buyers still pay massive fear premiums—classic high-odds contrarian entry;\n"
                "• VRP < 0 (≤ -3.0pp on CSI 300 or ≤ -8.0pp on CSI 1000): Realized spot turbulence has blown past implied pricing ('RV > IV inversion'), signaling active gamma stress."
            ),
        ),
        formula=BiText(
            zh=(
                "RV20_t (%) = 100 × √252 × Std_20( ln(Spot_t / Spot_{t-1}) )\n"
                "VRP_300_t (pp) = IO_iVIX_t (%) - RV20_CSI300_t (%)\n"
                "VRP_1000_t (pp) = MO_IV_t (%) - RV20_CSI1000_t (%)"
            ),
            en=(
                "RV20_t (%) = 100 × √252 × Std_20( ln(Spot_t / Spot_{t-1}) )\n"
                "VRP_300_t (pp) = IO_iVIX_t (%) - RV20_CSI300_t (%)\n"
                "VRP_1000_t (pp) = MO_IV_t (%) - RV20_CSI1000_t (%)"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="沪深300 VRP ≥ +5.5pp **且** 中证1000 VRP ≥ +3.0pp：现货波动收敛而期权仍计入丰厚恐慌溢价，左侧赔率极佳。",
                en="CSI 300 VRP ≥ +5.5pp AND CSI 1000 VRP ≥ +3.0pp: Rich fear premium over stabilizing spot volatility; high-odds contrarian setup.",
            ),
            neutral=BiText(
                zh="沪深300 VRP 处于 -3.0pp ~ +5.5pp 且中证1000 VRP > -8.0pp（A股期权常态风险溢价中枢约 +1.5 ~ +3pp）。",
                en="CSI 300 VRP within -3.0pp to +5.5pp and CSI 1000 VRP > -8.0pp (normal +1.5 to +3pp insurance carry).",
            ),
            bearish=BiText(
                zh="沪深300 VRP ≤ -3.0pp **或** 中证1000 VRP ≤ -8.0pp：实现波动率倒挂击穿隐波，市场正处于未充分定价的冲击波中（风险预警）。",
                en="CSI 300 VRP ≤ -3.0pp OR CSI 1000 VRP ≤ -8.0pp: Realized volatility inversion (RV20 > IV); active unpriced shock warning.",
            ),
            pitfall=BiText(
                zh="由于 RV20 采用过去 20 日窗口，单日巨震刚结束后的数日内 RV20 仍会维持高位；建议同图叠加 RV20 与 VRP 观察斜率拐点。",
                en="Because RV20 trails over a 20-session window, inspect the overlaid RV20 and VRP curves together to spot when realized vol begins rolling over.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M2.15",
        module_id="smart_money",
        category="core_indicator",
        polarity="sweet_spot",
        unit="pp",
        name=BiText(
            zh="大小盘期权隐波剪刀差 & 偏度撕裂度（MO - IO）",
            en="Small-vs-Large Option IV Scissors & Skew Divergence (MO minus IO)",
        ),
        tagline=BiText(
            zh="专属于科技-红利哑铃体系的跨品种期权雷达——衡量中小盘相对大盘蓝筹的尾部波动溢价与持仓墙分化。",
            en="Cross-underlying option smart-money gauge comparing small-cap MO vs mega-cap IO implied vol, 25D skew, and OI-PCR walls.",
        ),
        data_source=BiText(
            zh="中金所中证1000股指期权(MO) 与 沪深300期权(IO/510300) 平值隐波差、25D偏度差及持仓PCR比值",
            en="CFFEX CSI 1000 (MO) minus CSI 300 (IO/510300) ATM IV spread (pp), 25D Skew diff (pp), and OI-PCR ratio (x)",
        ),
        meaning=BiText(
            zh=(
                "与期货端 `M5.33 (IM/IH)` 形成完美互补，直接从期权波动率维度透视大小盘风格裂口：\n"
                "1. **MO - IO 隐波剪刀差（pp）**：常态下中证1000隐波高于沪深300约 +6.5pp；一旦冲破 **+14pp（>93%分位）**，说明资金正对中小盘计入极端尾部波动溢价（常见于微盘流动性踩踏或小盘极端博弈）；\n"
                "2. **MO - IO 25D 偏度差（pp）**：负值急剧走阔说明小盘认沽保护需求远超大盘；\n"
                "3. **MO / IO 持仓 PCR 比（x）**：衡量机构过夜认沽对冲墙集中在小盘还是大盘。"
            ),
            en=(
                "Option-market counterpart to the IM/IH futures style compass:\n"
                "1. MO - IO ATM IV Spread (pp): Normally ~+6.5pp; spikes ≥ +14.0pp (>93rd pct) flag acute small-cap tail-volatility divergence;\n"
                "2. MO - IO 25D Skew Diff (pp): Deepening negative values indicate disproportionate crash-put demand on small caps;\n"
                "3. MO / IO OI-PCR Ratio (x): Tracks whether institutional overnight put walls are concentrated in small caps vs blue chips."
            ),
        ),
        formula=BiText(
            zh=(
                "IV_Spread_t (pp) = MO_IV_ATM_t (%) - IO_iVIX_ATM_t (%)\n"
                "Skew_Diff_t (pp) = MO_Skew_25D_t (pp) - IO_Skew_25D_t (pp)\n"
                "OI_PCR_Ratio_t (x) = MO_OI_PCR_t / IO_OI_PCR_t"
            ),
            en=(
                "IV_Spread_t (pp) = MO_IV_ATM_t (%) - IO_iVIX_ATM_t (%)\n"
                "Skew_Diff_t (pp) = MO_Skew_25D_t (pp) - IO_Skew_25D_t (pp)\n"
                "OI_PCR_Ratio_t (x) = MO_OI_PCR_t / IO_OI_PCR_t"
            ),
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="MO-IO 隐波差处于 +1.5pp ~ +9.0pp 温和走廊且偏度差 ≥ -4.5pp：大小盘期权定价收敛平稳，利于硬科技与成长端展开。",
                en="MO-IO IV spread within +1.5pp to +9.0pp with Skew diff ≥ -4.5pp: Benign cross-cap option pricing favorable for growth.",
            ),
            neutral=BiText(
                zh="MO-IO 隐波差在 +9.0pp ~ +14.0pp 之间波动：中小盘常态高弹性波动溢价区间。",
                en="MO-IO IV spread between +9.0pp and +14.0pp: Normal higher-beta small-cap volatility carry.",
            ),
            bearish=BiText(
                zh="MO-IO 隐波差突破 ≥ +14.0pp：中小盘期权隐波相对大盘极度撕裂，警惕小盘高波回撤或风格剧烈切换（风险预警）。",
                en="MO-IO IV spread ≥ +14.0pp: Extreme small-cap vs large-cap volatility divergence; guard against small-cap tail whipsaws.",
            ),
            pitfall=BiText(
                zh="当国家队护盘大盘宽基而中小盘急跌时，IO 隐波被压低而 MO 隐波飙升会导致该剪刀差瞬间走阔；反之大盘金融暴涨逼空时剪刀差可能短暂跌至 0pp 附近。",
                en="Large-cap ETF stabilization during small-cap selloffs widens MO-IO sharply, whereas mega-cap financial call squeezes can briefly compress MO-IO toward 0pp.",
            ),
        ),
    ),
    # =========================================================================
    # Cross-Asset & Offshore Macro Anchors (M2.16 - M2.18)
    # =========================================================================
    IndicatorDocSpec(
        indicator_id="M2.16",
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
            zh="沪深300指数 + 中金所30年期国债期货(TL)/2年期(TS) + 中债10Y与30Y期限利差",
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
                zh="股债相关性 ≤ {stock_bond_neg_corr} 且收益率曲线熊陡（再通胀复苏）：股债对冲与科技-红利轮动效率最高。",
                en="Correlation ≤ {stock_bond_neg_corr} with reflationary Bear Steepening: Optimal diversification tailwind.",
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
        indicator_id="M2.17",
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
            en="Offshore foreign-capital thermometer combining SGX A50 futures, HK Hang Seng Tech, and USD/CNH FX backdrop.",
        ),
        data_source=BiText(
            zh="新交所富时中国A50指数期货(CHA50CFD) + 港股恒生科技指数(HSTECH) + 离岸人民币汇率(USDCNH)，严格UTC因果对齐",
            en="SGX FTSE China A50 (CHA50CFD), HK Hang Seng Tech (HSTECH), and offshore USD/CNH (UTC-causally aligned)",
        ),
        meaning=BiText(
            zh=(
                "港股与离岸市场没有涨跌停限制且直接反映全球宏观基金对中国资产的态度：\n"
                "• **离岸人民币（USD/CNH 下降 = 人民币升值）**：人民币升值往往伴随外资回流大盘核心资产与港股科技；\n"
                "• **恒生科技（HSTECH）与 A50 期货**：按港交所 16:00 与新交所 17:00 收盘时间戳严格因果对齐（15:00 决策截面绝不前视），统一合成 5 日离岸先行收益率。"
            ),
            en=(
                "Offshore China assets enforce HKEX 16:00 and SGX 17:00 UTC causal cutoffs (no 15:00 lookahead), scoring and displaying the unified 5D offshore return composite alongside USD/CNH."
            ),
        ),
        formula=BiText(
            zh="Offshore_Composite_5D (%) = 0.60 × Ret_5D(HSTECH) + 0.40 × Ret_5D(A50)   (辅助监控 USD/CNH 汇率水平)",
            en="Offshore_Composite_5D (%) = 0.60 × Ret_5D(HSTECH) + 0.40 × Ret_5D(A50)   (paired with USD/CNH level)",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="离岸5日合成收益 > +2.2%：恒科与 A50 共振走强，外资风险偏好显著回暖。",
                en="Composite 5D return > +2.2%: Strong offshore risk-on tailwind across HSTECH and A50.",
            ),
            neutral=BiText(
                zh="离岸5日合成收益处于 -3.0% ~ +2.2% 之间：外围情绪中性，以内资结构博弈为主。",
                en="Composite 5D return between -3.0% and +2.2%: Neutral offshore backdrop; domestic flows dominate.",
            ),
            bearish=BiText(
                zh="离岸5日合成收益 < -3.0%：外盘显著承压，警惕外资阶段性避险流出（风险预警）。",
                en="Composite 5D return < -3.0%: Offshore risk-off headwind (Warning).",
            ),
            pitfall=BiText(
                zh="系统严格遵守跨时区 UTC 收盘时间戳因果对齐，历史回溯时绝不偷看当日 A 股 15:00 收盘后才发生的欧美夜盘涨跌。",
                en="All cross-market series enforce strict UTC close-timestamp causal alignment so historical backtests never peek into post-15:00 CST overnight moves.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M2.18",
        module_id="smart_money",
        category="core_indicator",
        polarity="momentum_up",
        unit="%",
        name=BiText(
            zh="中美10年期国债利差（CN10Y - 因果对齐US10Y）",
            en="China-US 10Y Sovereign Yield Spread (CN10Y minus Causal US10Y)",
        ),
        tagline=BiText(
            zh="决定全球跨境资本流向与成长股折现率（DCF分母）的宏观总阀门——美债回落倒挂收窄利好科技估值扩张。",
            en="Macro cross-border capital & DCF discount-rate anchor; retreating US10Y relieves FX pressure and boosts growth multiples.",
        ),
        data_source=BiText(
            zh="东方财富数据中心中债10年期国债收益率(CN10Y) + 美国10年期国债收益率(US10Y，T-1因果对齐至A股交易日)",
            en="China 10Y Treasury Yield (CN10Y) minus T-1 UTC-aligned US 10Y Treasury Yield (US10Y)",
        ),
        meaning=BiText(
            zh=(
                "中美 10Y 利差是跨境套息资金与汇率压力的底层锚，同时美债 10Y 收益率是全球科技成长股的估值分母。\n"
                "• 当美债利率显著回落（20日下行超 20bp）、**中美利差倒挂收窄**时，国内政策空间打开、外资流出压力骤减，A/H 股硬科技估值弹性最大；\n"
                "• 当美债利率高位（≥ 4.55%）且 20 日急升超 20bp 时，全球成长股承受分母端杀估值压力，哑铃防守端更具相对韧性。"
            ),
            en=(
                "The CN10Y - US10Y spread governs cross-border carry pressure while US10Y sets the global tech valuation discount rate. "
                "Falling US10Y (20D < -0.20%) eases FX headwinds and expands tech multiples; surging US10Y (≥ 4.55% with 20D > +0.20%) favors Dividend Defense."
            ),
        ),
        formula=BiText(
            zh="CN_US_Spread_t (%) = Yield_CN10Y_t - Yield_US10Y_{t_causal}   (其中 t_causal 为 A股收盘前已确定的最新美债收盘值)",
            en="CN_US_Spread_t (%) = Yield_CN10Y_t - Yield_US10Y_{t_causal}   (where t_causal is the latest closed US session prior to 15:00 CST)",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="美债10Y近20日变动 < -0.20%（海外无风险利率显著回落）：全球流动性宽松窗口，利好硬科技估值修复。",
                en="US10Y 20D change < -0.20%: Global discount-rate tailwind for A/H Hard Tech.",
            ),
            neutral=BiText(
                zh="美债10Y未突破 4.55% 高压线且 20 日波动在 -0.20% ~ +0.20% 之间：海外利率锚处于稳态。",
                en="US10Y below 4.55% or 20D change within ±0.20%: Stable external rate environment.",
            ),
            bearish=BiText(
                zh="美债10Y ≥ 4.55% 且近20日急升 > +0.20%：全球折现率抽水预警，警惕高估值成长股承压。",
                en="US10Y ≥ 4.55% AND 20D change > +0.20%: Global discount-rate headwind warning.",
            ),
            pitfall=BiText(
                zh="若利差走低是因为“国内利率大幅下行而美债不动”（国内宽货币资产荒），虽然利差读数变负，但对国内红利低波与30Y国债反而是巨大利好！",
                en="If spread drops because CN10Y falls domestically while US10Y is flat, domestic 'asset famine' actually strongly benefits CSI Dividend & 30Y Bonds!",
            ),
        ),
    ),
)
