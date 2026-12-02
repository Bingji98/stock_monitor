"""Core domain enumerations for assets, calendars, boards, signals, and allocations."""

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


class RegimeAllocation(str, Enum):
    TECH_OFFENSE = "tech_offense"                    # Overweight Hard Tech (AI/Computing/Semi)
    DIVIDEND_DEFENSE = "dividend_defense"            # Overweight CSI Dividend Defense
    BALANCED_BARBELL = "balanced_barbell"            # Balanced Tech + Dividend Barbell
    DUAL_OVERHEAT_DEFENSE = "dual_overheat_defense"  # Both Tech & Dividend overheated/exiting -> raise Cash/Bond
    SYSTEMIC_CASH_DEFENSE = "cash_defense"           # Systemic double-kill / risk-off cash & short bond
