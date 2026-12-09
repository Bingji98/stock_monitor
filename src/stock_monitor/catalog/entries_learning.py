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
            zh="CopperGold_t (x) = Price(CU)_t / Price(AU)_t ; NHCI_Ret20D_t (%) = 100 × (NHCI_t / NHCI_{t-20} - 1)",
            en="CopperGold_t (x) = Price(CU)_t / Price(AU)_t ; NHCI_Ret20D_t (%) = 100 * (NHCI_t / NHCI_{t-20} - 1)",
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
)
