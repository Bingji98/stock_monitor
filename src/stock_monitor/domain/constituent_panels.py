"""Stratified Representative Constituent Panels (`domain/constituent_panels.py`).

Centralizes all sampling baskets for incremental market breadth, Shenwan TMT sector breadth,
CSI Dividend (`000922.CSI`) Stable vs Cyclical internals, Hang Seng Tech (`HSTECH`) breadth,
A+H dual-listed valuation spread (`HSAHP`), and Broad-Base ETF share flows.

Every equity ticker declared here is automatically collected via `collect_all_panel_equities()`
so `LiveMarketSource` never silently drops constituents during incremental bar syncs.
"""

from __future__ import annotations

# 1. CSI Dividend (000922.CSI) Stratified 32-Stock Core Panel (16 Stable + 16 Cyclical, zero overlap)
DIVIDEND_SUB_BUCKETS: dict[str, tuple[str, ...]] = {
    "stable": (
        # Hydro / Nuclear / Regulated Clean Power (4)
        "600900.SH",  # China Yangtze Power (长江电力)
        "600025.SH",  # Huaneng Lancang River Hydropower (华能水电)
        "600886.SH",  # SDIC Power (国投电力)
        "601985.SH",  # China National Nuclear Power (中国核电)
        # High-Dividend State & Joint-Stock Banks (8)
        "601398.SH",  # ICBC (工商银行)
        "601288.SH",  # ABC (农业银行)
        "601939.SH",  # CCB (建设银行)
        "601988.SH",  # BOC (中国银行)
        "601328.SH",  # Bank of Communications (交通银行)
        "601658.SH",  # PSBC (邮储银行)
        "600036.SH",  # China Merchants Bank (招商银行)
        "601166.SH",  # Industrial Bank (兴业银行)
        # Telecom Carriers & Toll-Road / Rail Infrastructure (4)
        "600941.SH",  # China Mobile (中国移动)
        "601728.SH",  # China Telecom (中国电信)
        "601006.SH",  # Daqin Railway (大秦铁路)
        "600377.SH",  # Jiangsu Expressway (宁沪高速)
    ),
    "cyclical": (
        # Thermal & Coking Coal Leaders (6)
        "601088.SH",  # China Shenhua (中国神华)
        "601225.SH",  # Shaanxi Coal (陕西煤业)
        "600188.SH",  # Yankuang Energy (兖矿能源)
        "601898.SH",  # China Coal Energy (中煤能源)
        "601699.SH",  # Lu'an Environmental Energy (潞安环能)
        "600985.SH",  # Huaibei Mining (淮北矿业)
        # Upstream / Integrated Oil & Gas (3)
        "601857.SH",  # PetroChina (中国石油)
        "600028.SH",  # Sinopec (中国石化)
        "600938.SH",  # CNOOC (中国海油)
        # Metals, Steel, Cement, Chemicals, Shipping & Heavy Infra (7)
        "601899.SH",  # Zijin Mining (紫金矿业)
        "601600.SH",  # Chalco (中国铝业)
        "600019.SH",  # Baoshan Iron & Steel (宝钢股份)
        "600585.SH",  # Conch Cement (海螺水泥)
        "600309.SH",  # Wanhua Chemical (万华化学)
        "601919.SH",  # COSCO Shipping Holdings (中远海控)
        "601668.SH",  # CSCEC (中国建筑)
    ),
}

DIVIDEND_CONSTITUENT_PANEL: tuple[str, ...] = (
    DIVIDEND_SUB_BUCKETS["stable"] + DIVIDEND_SUB_BUCKETS["cyclical"]
)

# 2. Shenwan TMT 4-Sector Stratified 64-Stock Breadth Panel (16 per sector across Large/Mid/Small caps)
TMT_SECTOR_BREADTH_PANEL: dict[str, tuple[str, ...]] = {
    "Electronics": (
        "688981.SH", "002371.SZ", "002475.SZ", "002415.SZ",
        "603501.SH", "688012.SH", "688008.SH", "000725.SZ",
        "000100.SZ", "600584.SH", "002156.SZ", "002916.SZ",
        "603986.SH", "300661.SZ", "002241.SZ", "600703.SH",
    ),
    "Computers": (
        "688041.SH", "688111.SH", "688256.SH", "603019.SH",
        "002230.SZ", "000977.SZ", "600588.SH", "600570.SH",
        "002410.SZ", "300454.SZ", "300496.SZ", "300033.SZ",
        "600845.SH", "000938.SZ", "300253.SZ", "688561.SH",
    ),
    "Communications": (
        "300308.SZ", "300502.SZ", "300394.SZ", "601138.SH",
        "000063.SZ", "600941.SH", "601728.SH", "600050.SH",
        "600522.SH", "600487.SH", "002281.SZ", "603236.SH",
        "300628.SZ", "002396.SZ", "300136.SZ", "688668.SH",
    ),
    "Media": (
        "300059.SZ", "002027.SZ", "300418.SZ", "002555.SZ",
        "603444.SH", "300413.SZ", "600637.SH", "601098.SH",
        "601928.SH", "002624.SZ", "300251.SZ", "600977.SH",
        "002517.SZ", "300182.SZ", "601801.SH", "002292.SZ",
    ),
}

# 3. Stratified 120-Stock All-A Multi-Cap & Multi-Industry Panel (40 CSI300 + 40 CSI500 + 40 CSI1000)
BREADTH_STRATIFIED_PANEL: tuple[str, ...] = (
    # --- Tier A: Large-Cap CSI 300 Core across 20 industries (40) ---
    "600519.SH", "000858.SZ", "600887.SH", "603288.SH", "000568.SZ",
    "601318.SH", "601601.SH", "600030.SH", "601688.SH", "300059.SZ",
    "600036.SH", "601398.SH", "601288.SH", "601166.SH", "002142.SZ",
    "600900.SH", "601985.SH", "600941.SH", "601088.SH", "601857.SH",
    "601899.SH", "600309.SH", "600585.SH", "600019.SH", "601668.SH",
    "600276.SH", "603259.SH", "300760.SZ", "300015.SZ", "600436.SH",
    "000333.SZ", "000651.SZ", "600690.SH", "002594.SZ", "601633.SH",
    "300750.SZ", "601012.SH", "300274.SZ", "300124.SZ", "688981.SH",
    # --- Tier B: Mid-Cap CSI 500 Industrials, Materials, Defense, Pharma, Consumer & Tech (40) ---
    "600438.SH", "600150.SH", "600406.SH", "601111.SH", "600029.SH",
    "002352.SZ", "600760.SH", "600893.SH", "002179.SZ", "600176.SH",
    "002271.SZ", "000425.SZ", "600031.SH", "002050.SZ", "601689.SH",
    "002920.SZ", "002371.SZ", "002475.SZ", "000063.SZ", "000725.SZ",
    "002027.SZ", "600809.SH", "600600.SH", "002304.SZ", "000895.SZ",
    "002714.SZ", "600426.SH", "002648.SZ", "603993.SH", "002460.SZ",
    "002466.SZ", "300014.SZ", "600885.SH", "601877.SH", "600089.SH",
    "600536.SH", "002236.SZ", "600183.SH", "002008.SZ", "600584.SH",
    # --- Tier C: Small/Mid Elastic CSI 1000 Representative Breadth Tail (40) ---
    "603605.SH", "603345.SH", "603882.SH", "603129.SH", "600487.SH",
    "600522.SH", "603728.SH", "688008.SH", "688111.SH", "688396.SH",
    "688599.SH", "002156.SZ", "002463.SZ", "002837.SZ", "002916.SZ",
    "300316.SZ", "300450.SZ", "300661.SZ", "300782.SZ", "300496.SZ",
    "688017.SH", "688777.SH", "688188.SH", "300454.SZ", "688072.SH",
    "688082.SH", "688126.SH", "603893.SH", "688525.SH", "300476.SZ",
    "300442.SZ", "002624.SZ", "300251.SZ", "002555.SZ", "603444.SH",
    "002281.SZ", "300628.SZ", "603236.SH", "002396.SZ", "300253.SZ",
)

# 4. Hang Seng Tech (HSTECH) 20 Core Constituents (>90% index market-cap weight)
HK_TECH_BREADTH_CODES: tuple[str, ...] = (
    "hk00700",  # Tencent
    "hk09988",  # Alibaba
    "hk03690",  # Meituan
    "hk01810",  # Xiaomi
    "hk00981",  # SMIC
    "hk09618",  # JD.com
    "hk09999",  # NetEase
    "hk09888",  # Baidu
    "hk01024",  # Kuaishou
    "hk02015",  # Li Auto
    "hk09868",  # XPeng
    "hk09866",  # NIO
    "hk00992",  # Lenovo
    "hk00285",  # BYD Electronic
    "hk02382",  # Sunny Optical
    "hk01347",  # Hua Hong Semi
    "hk03888",  # Kingsoft
    "hk09961",  # Trip.com
    "hk09626",  # Bilibili
    "hk06690",  # Haier Smart Home
)

# 5. Cross-Industry 20 Dual-Listed A+H Blue-Chip Pairs (HSAHP fallback/verification)
DUAL_LISTED_AH_PAIRS: tuple[tuple[str, str], ...] = (
    ("601398.SH", "hk01398"),  # ICBC
    ("601939.SH", "hk00939"),  # CCB
    ("601288.SH", "hk01288"),  # ABC
    ("601988.SH", "hk03988"),  # BOC
    ("600036.SH", "hk03968"),  # CMB
    ("601318.SH", "hk02318"),  # Ping An
    ("601628.SH", "hk02628"),  # China Life
    ("600030.SH", "hk06030"),  # CITIC Securities
    ("601857.SH", "hk00857"),  # PetroChina
    ("600028.SH", "hk00386"),  # Sinopec
    ("601088.SH", "hk01088"),  # China Shenhua
    ("600188.SH", "hk01171"),  # Yankuang Energy
    ("601899.SH", "hk02899"),  # Zijin Mining
    ("601600.SH", "hk02600"),  # Chalco
    ("600941.SH", "hk00941"),  # China Mobile
    ("601728.SH", "hk00728"),  # China Telecom
    ("601919.SH", "hk01919"),  # COSCO Shipping
    ("600585.SH", "hk00914"),  # Conch Cement
    ("002594.SZ", "hk01211"),  # BYD
    ("688981.SH", "hk00981"),  # SMIC
)

# 6. Flagship 8 Broad-Base A-Share ETFs (>1.2 Trillion RMB institutional AUM)
BROAD_ETF_SHARE_CODES: tuple[tuple[str, str], ...] = (
    ("510050.SH", "sh510050"),  # SSE 50 ETF (ChinaAMC)
    ("510300.SH", "sh510300"),  # CSI 300 ETF (Huatai-PineBridge)
    ("510310.SH", "sh510310"),  # CSI 300 ETF (E Fund)
    ("510500.SH", "sh510500"),  # CSI 500 ETF (China Southern)
    ("512100.SH", "sh512100"),  # CSI 1000 ETF (China Southern)
    ("159845.SZ", "sz159845"),  # CSI 1000 ETF (ChinaAMC)
    ("588000.SH", "sh588000"),  # STAR 50 ETF (ChinaAMC)
    ("159915.SZ", "sz159915"),  # ChiNext ETF (E Fund)
)


def collect_all_panel_equities() -> set[str]:
    """Return the complete union of A-share equity tickers across all representative panels."""
    out: set[str] = set(BREADTH_STRATIFIED_PANEL)
    out.update(DIVIDEND_CONSTITUENT_PANEL)
    for members in TMT_SECTOR_BREADTH_PANEL.values():
        out.update(members)
    for a_sym, _ in DUAL_LISTED_AH_PAIRS:
        out.add(a_sym)
    return out
