"""Core domain enumerations for assets, calendars, boards, signals, and market regimes."""

from __future__ import annotations

from enum import Enum


class AssetClass(str, Enum):
    EQUITY = "equity"
    ETF = "etf"
    INDEX = "index"
    SECTOR_BASKET = "sector_basket"
    FUTURES = "futures"
    OPTION_CHAIN = "option_chain"
    MACRO_RATE = "macro_rate"
    OFFSHORE_INDEX = "offshore_index"


class ExchangeCalendar(str, Enum):
    SSE = "SSE"
    CFFEX = "CFFEX"
    SHFE = "SHFE"
    HKEX = "HKEX"
    SGX = "SGX"
    US = "US"
    FX24 = "FX24"


class BoardType(str, Enum):
    MAIN = "MAIN"        # ±10% (ST ±5%)
    STAR = "STAR"        # ±20% (688xxx)
    CHINEXT = "CHINEXT"  # ±20% (300xxx/301xxx)
    BSE = "BSE"          # ±30% (8xxxxx/43xxxx/92xxxx)


class BarbellRole(str, Enum):
    OFFENSE = "offense"
    DEFENSE = "defense"
    BENCHMARK = "benchmark"
    HEDGE = "hedge"
    MACRO_ANCHOR = "macro_anchor"
    WATCHLIST = "watchlist"


class SignalState(str, Enum):
    BULLISH_ENTRY = "bullish_entry"  # Green light: high odds / strong trend
    NEUTRAL_HOLD = "neutral_hold"    # Neutral: maintain baseline
    WARNING = "warning"              # Amber: elevated crowding / divergence
    BEARISH_EXIT = "bearish_exit"    # Red light: extreme crowding / breakdown / double-kill
    WARMUP = "warmup"                # Insufficient historical lookback


class MarketRegime(str, Enum):
    """Objective 5-state market regime classification (free of prescriptive portfolio weights)."""

    TECH_OFFENSE = "tech_offense"                    # Hard Tech relative strength lead
    DIVIDEND_DEFENSE = "dividend_defense"            # CSI Dividend relative strength / TMT crowded
    BALANCED_BARBELL = "balanced_barbell"            # Neutral equilibrium across legs
    DUAL_OVERHEAT_DEFENSE = "dual_overheat_defense"  # Both TMT red crowding & Dividend exit active
    SYSTEMIC_CASH_DEFENSE = "cash_defense"           # Systemic stock-bond co-drawdown / macro stress


# Backwards-compatible alias for external callers & tests
RegimeAllocation = MarketRegime
