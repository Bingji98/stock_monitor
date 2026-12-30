"""Bilingual catalog entries for market-learning indicators (M1.13 Style Spectrum & M2.19 Macro Clock)."""

from __future__ import annotations

from stock_monitor.catalog.schema import BiText, IndicatorDocSpec, SignalPlaybook

ENTRIES_LEARNING: tuple[IndicatorDocSpec, ...] = (
    IndicatorDocSpec(
        indicator_id="M1.13",
        module_id="broad_market",
        category="core_indicator",
        polarity="regime_compass",
        unit="%",
        name=BiText(
            zh="A股全谱系市值风格光谱（上证50/沪深300/中证500/创业板/中证1000）",
            en="A-Share Cap & Style Spectrum (SSE50 / CSI300 / CSI500 / ChiNext / CSI1000)",
        ),
        tagline=BiText(
            zh="一图看懂大盘价值、核心资产、中盘均衡、机构成长与小微盘的20日强弱切换，是理解市场主线的L1核心锚。",
            en="Visualizes 20D return rotation across mega-cap value, core large-cap, mid-cap, institutional growth, and small-cap indices.",
        ),
        data_source=BiText(
            zh="上证50(000016.SH)、沪深300(000300.SH)、中证500(000905.SH)、创业板指(399006.SZ)、中证1000(000852.SH)日线收盘价",
            en="Daily closes of SSE 50 (000016.SH), CSI 300 (000300.SH), CSI 500 (000905.SH), ChiNext (399006.SZ), and CSI 1000 (000852.SH)",
        ),
        meaning=BiText(
            zh="A股的风格切换本质上是流动性预期与风险偏好的映射：主线曲线为中证1000减上证50的20日收益剪刀差，叠加五条宽基20日收益率，帮你快速识别当前资金是在交易大盘防御还是小盘成长。",
            en="Tracks small-vs-large risk appetite via the 20D return spread (CSI 1000 minus SSE 50) alongside all five benchmark 20D returns.",
        ),
        formula=BiText(
            zh="StyleSpread_t (%) = Ret20D(000852.SH)_t - Ret20D(000016.SH)_t",
            en="StyleSpread_t (%) = Ret20D(000852.SH)_t - Ret20D(000016.SH)_t",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="小盘-大盘20日差值 ≥ +4%：小盘成长风险偏好主导，适合观察进攻主线扩散。",
                en="Small-Large 20D spread >= +4%: Risk-on small/growth appetite leading.",
            ),
            neutral=BiText(
                zh="差值处于 -4% ~ +4%：大小盘风格相对均衡，聚焦结构性行业主线。",
                en="Spread between -4% and +4%: Balanced cap style; focus on sector leadership.",
            ),
            bearish=BiText(
                zh="差值 ≤ -4%：资金向大盘价值/红利避险收缩，谨防小微盘流动性回撤。",
                en="Spread <= -4%: Defensive rotation toward mega-cap value; beware small-cap drawdowns.",
            ),
            pitfall=BiText(
                zh="单看强弱差值容易忽略全市场同涨同跌，应结合五条宽基绝对收益率及M1.03均线宽度联合判断。",
                en="Always inspect the absolute 20D returns of all five benchmarks alongside M1.03 breadth.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M2.19",
        module_id="smart_money",
        category="core_indicator",
        polarity="regime_compass",
        unit="x",
        name=BiText(
            zh="宏观增长与再通胀时钟（铜金比 CU/AU & 南华工业品 NHCI）",
            en="Macro Growth & Reflation Clock (Copper/Gold CU/AU & NHCI)",
        ),
        tagline=BiText(
            zh="用沪铜/沪金比值衡量全球增长vs避险偏好，用南华工业品20日趋势刻画国内实体景气与PPI方向。",
            en="Pairs SHFE Copper/Gold ratio (global growth vs safe-haven) with NHCI 20D momentum (domestic industrial reflation).",
        ),
        data_source=BiText(
            zh="上期所沪铜(CU)、沪金(AU)主力连续合约及南华工业品指数(NHCI)日频价格",
            en="SHFE Copper (CU), SHFE Gold (AU) front contracts, and Nanhua Industrial Index (NHCI)",
        ),
        meaning=BiText(
            zh="铜价代表工业制造与全球需求预期，金价代表避险与实际利率对冲；铜金比上行叠加南华工业品走强，通常意味着实体再通胀与企业盈利预期改善，有助于区分真复苏与估值陷阱。",
            en="Rising Copper/Gold alongside positive NHCI momentum signals real industrial reflation and improving corporate earnings backdrop.",
        ),
        formula=BiText(
            zh="CopperGold_t (x) = Price(CU)_t / Price(AU)_t ; MA20_t = SMA_20(CopperGold)_t ; NHCI_Ret20D_t (%) = 100 × (NHCI_t / NHCI_{t-20} - 1)",
            en="CopperGold_t (x) = Price(CU)_t / Price(AU)_t ; MA20_t = SMA_20(CopperGold)_t ; NHCI_Ret20D_t (%) = 100 * (NHCI_t / NHCI_{t-20} - 1)",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="铜金比站上20日均线且南华工业品20日涨幅 > 0%：实体景气与再通胀脉冲共振。",
                en="Copper/Gold above 20D MA and NHCI 20D return > 0%: Reflationary growth impulse.",
            ),
            neutral=BiText(
                zh="铜金比与工业品信号分化：宏观处于温和震荡或结构性分化阶段。",
                en="Divergent Copper/Gold and NHCI signals: Mixed macro cycle.",
            ),
            bearish=BiText(
                zh="铜金比跌破20日均线且南华工业品20日跌幅 < -2%：通缩/避险主导，警惕顺周期与估值陷阱。",
                en="Copper/Gold below 20D MA and NHCI 20D return < -2%: Deflationary risk-off tilt.",
            ),
            pitfall=BiText(
                zh="单一供给冲击（如铜矿罢工或地缘买金）会短期扰动铜金比，应结合CN10Y利率走势交叉验证。",
                en="Supply shocks or geopolitical gold bids can distort short-term moves; cross-check with CN10Y yields.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M1.14",
        module_id="broad_market",
        category="core_indicator",
        polarity="inverse_risk",
        unit="%",
        name=BiText(
            zh="银行间资金面与政策利率走廊（DR007 vs 央行政策利率锚 & 1Y AAA同业存单）",
            en="DR007, PBOC Policy Rate Anchor & 1Y AAA NCD",
        ),
        tagline=BiText(
            zh="以DR007紧盯银行间短端资金松紧，对照央行最新主要政策利率锚（2026年11月起已换锚为1.25%隔夜逆回购利率）与1Y同业存单负债成本。",
            en="Tracks DR007 against PBOC's primary policy rate anchor (switched from 7D OMO 1.40% to O/N OMO 1.25% on 2026-11-02) and 1Y AAA NCD.",
        ),
        data_source=BiText(
            zh="中国货币网(CFETS)官方DR007/FDR007、中央结算公司(ChinaBond)+中国货币网1年期AAA同业存单(CYCC41B)及中国人民银行官方政策利率公告",
            en="CFETS official DR007/FDR007, ChinaBond + CFETS 1Y AAA NCD (CYCC41B) yield, and PBOC statutory primary policy rate announcements",
        ),
        meaning=BiText(
            zh="DR007是存款类机构7天质押式回购利率，最纯正反映银行体系流动性；2024年7月央行淡化MLF确立7天OMO为主要政策利率，2026年11月2日进一步换锚为隔夜逆回购利率（1.25%）。DR007相对政策锚的偏离决定短端松紧，1Y AAA存单则刻画银行中端负债成本。",
            en="DR007 measures core bank funding conditions relative to PBOC's primary policy rate anchor, while 1Y AAA NCD reflects medium-term bank liability cost.",
        ),
        formula=BiText(
            zh="Spread_bp = (DR007_t - PBOC_PolicyRate_t) × 100 ; 历史政策锚：2024-07(1.70%)→2024-09(1.50%)→2025-05(1.40%)→2026-11-02换锚隔夜(1.25%)",
            en="Spread_bp = (DR007_t - PBOC_PolicyRate_t) * 100; Anchor history: 2024-07 (1.70%) -> 2024-09 (1.50%) -> 2025-05 (1.40%) -> 2026-11-02 O/N (1.25%)",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="DR007 贴近或低于政策利率锚（偏离 ≤ +5bp）：银行间资金充裕，对权益估值与成长风格友好。",
                en="DR007 hugging or below policy anchor (<= +5bp): Ample interbank liquidity supportive for equities.",
            ),
            neutral=BiText(
                zh="DR007 高于政策锚 +5bp ~ +25bp：资金面处于合理紧平衡区间。",
                en="DR007 +5bp to +25bp above policy anchor: Balanced interbank funding corridor.",
            ),
            bearish=BiText(
                zh="DR007 高于政策锚 ≥ +25bp 或 1Y存单持续上行：资金面显著收紧，警惕高估值成长与小盘流动性承压。",
                en="DR007 >= +25bp above policy anchor: Tight funding conditions; watch for liquidity pressure on growth/small caps.",
            ),
            pitfall=BiText(
                zh="月末、季末、税期及跨年时点DR007会出现季节性脉冲，需结合M1.15央行净投放力度判断是季节性摩擦还是趋势性收紧。",
                en="Tax dates and quarter-ends cause temporary DR007 spikes; cross-check with M1.15 PBOC net injections.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M1.15",
        module_id="broad_market",
        category="core_indicator",
        polarity="momentum_up",
        unit="100M",
        name=BiText(
            zh="央行公开市场资金净投放/回笼（质押式逆回购 + 买断式逆回购 + MLF）",
            en="PBOC Open Market Net Liquidity (OMO / Outright Repo / MLF)",
        ),
        tagline=BiText(
            zh="以零轴双向柱状图（绿=净投放，红=净回笼）叠加20日累计净投放，直观追踪央行是在放水还是收水。",
            en="Bidirectional zero-axis bar chart (green=net injection, red=net withdrawal) with 20D cumulative liquidity flow.",
        ),
        data_source=BiText(
            zh="中国人民银行官网(pbc.gov.cn)每日公开市场业务交易公告、买断式逆回购招标公告及MLF操作公告，按期限精确推算到期量",
            en="Official PBOC (pbc.gov.cn) daily OMO, Outright Reverse Repo, and MLF announcements with exact tenor maturity scheduling",
        ),
        meaning=BiText(
            zh="每日净投放 = 当日投放规模 - 当日到期规模，拆分质押式逆回购（含隔夜/7天/14天）、买断式逆回购（3M/6M中长期流动性新工具）与MLF（1年期）。绿色正柱代表央行向市场净投放基础货币，红色负柱代表净回笼。",
            en="Daily Net = Gross Injection minus Scheduled Maturities across Pledged OMO, Outright Reverse Repo, and MLF.",
        ),
        formula=BiText(
            zh="TotalNet_t (亿, 左轴) = OMO_Net_t + OutrightRepo_Net_t + MLF_Net_t ; Cum20D_t (万亿, 右轴) = Σ_{i=0..19} TotalNet_{t-i} / 10000",
            en="TotalNet_t (100M, Left) = OMO_Net_t + OutrightRepo_Net_t + MLF_Net_t ; Cum20D_t (Tn, Right) = Sum_{20D}(TotalNet) / 10000",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="20日累计净投放 ≥ +2000亿元且零轴上方绿柱持续：央行持续净呵护流动性。",
                en="20D cumulative net injection >= +200B RMB: Sustained PBOC liquidity support.",
            ),
            neutral=BiText(
                zh="20日累计净投放处于 -2000亿 ~ +2000亿：央行以削峰填谷、对冲到期为主。",
                en="20D cumulative flow between -200B and +200B RMB: Neutral rollover / smoothing operations.",
            ),
            bearish=BiText(
                zh="20日累计净回笼 ≤ -2000亿元且红柱密集：央行持续回笼资金，若叠加密集DR007上行需防范资金面收紧。",
                en="20D cumulative net withdrawal <= -200B RMB: Active liquidity draining; watch DR007 reaction.",
            ),
            pitfall=BiText(
                zh="跨节/跨季后的自然净回笼（资金面本身很松）并非主动紧缩，务必配合M1.14 DR007位置交叉解读。",
                en="Post-holiday roll-offs when DR007 stays low are passive normalization, not active tightening.",
            ),
        ),
    ),
    IndicatorDocSpec(
        indicator_id="M2.20",
        module_id="smart_money",
        category="core_indicator",
        polarity="inverse_risk",
        unit="%",
        name=BiText(
            zh="离岸人民币香港同业拆息（CNH HIBOR 隔夜 / 1周 / 3个月）",
            en="Offshore RMB Funding Cost (CNH HIBOR O/N, 1W, 3M)",
        ),
        tagline=BiText(
            zh="衡量香港离岸人民币资金成本与做空人民币的逼空力度，与M2.17离岸汇率及M2.18中美利差构成离岸监控三角。",
            en="Tracks Hong Kong offshore RMB funding costs (O/N, 1W, 3M), completing the offshore FX/rates triangle with M2.17 & M2.18.",
        ),
        data_source=BiText(
            zh="香港财资市场公会(TMA)每日定盘价（东方财富银行间同业拆借接口 MARKET_CODE=005, CURRENCY=CNH）",
            en="HK Treasury Markets Association (TMA) daily CNH HIBOR fixings via Eastmoney interbank feed",
        ),
        meaning=BiText(
            zh="CNH HIBOR反映香港离岸市场借入人民币的利率。当离岸人民币汇率承压、央行通过发行离岸央票或大行收紧离岸流动性稳汇率时，CNH HIBOR（尤其隔夜与1周）会急剧飙升，大幅抬高做空人民币成本，往往领先于汇率与港股/A50风险偏好拐点。",
            en="Spikes in CNH HIBOR reflect offshore RMB liquidity tightening (often during FX defense), raising short-CNH carry costs and signaling offshore risk-appetite inflections.",
        ),
        formula=BiText(
            zh="主线监控：CNH_HIBOR_1W_t (%)，同步对照隔夜 O/N（脉冲敏感度最高）与 3M（中期离岸资金中枢）",
            en="Primary: CNH_HIBOR_1W_t (%), paired with O/N (squeeze sensitivity) and 3M (medium-term offshore funding anchor)",
        ),
        signals=SignalPlaybook(
            bullish=BiText(
                zh="CNH HIBOR 1W ≤ 2.0%：离岸人民币资金宽松平稳，无汇率防守抽水压力，利好港股与外资配置。",
                en="CNH HIBOR 1W <= 2.0%: Benign offshore liquidity without FX-defense squeeze.",
            ),
            neutral=BiText(
                zh="CNH HIBOR 1W 处于 2.0% ~ 4.5%：离岸利率温和波动。",
                en="CNH HIBOR 1W between 2.0% and 4.5%: Normal offshore funding range.",
            ),
            bearish=BiText(
                zh="CNH HIBOR 1W ≥ 4.5% 或 隔夜 ≥ 5.0%：离岸流动性剧烈收紧（稳汇率/逼空信号），短期警惕港股与外资风偏波动。",
                en="CNH HIBOR 1W >= 4.5% or O/N >= 5.0%: Acute offshore squeeze; watch for HK/A50 volatility.",
            ),
            pitfall=BiText(
                zh="离岸拆息飙升虽短期压制风险偏好，但也往往意味着汇率贬值接近政策底线，需结合M2.17 USD/CNH方向判断。",
                en="HIBOR spikes can signal FX defense near a policy floor; always read alongside USD/CNH in M2.17.",
            ),
        ),
    ),
)
