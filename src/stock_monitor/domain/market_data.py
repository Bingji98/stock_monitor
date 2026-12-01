"""Market data domain helpers and A-share board price-limit rules."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from stock_monitor.domain.enums import BoardType


@dataclass(frozen=True)
class PriceLimitFlags:
    limit_up_price: float | None
    limit_down_price: float | None
    is_suspended: bool
    is_limit_up: bool
    is_limit_down: bool
    is_one_word_limit: bool
    touched_limit_up: bool
    is_broken_limit_up: bool


def infer_board_type(symbol: str) -> BoardType:
    """Infer A-share board type from ticker symbol prefix/suffix."""
    code = symbol.split(".")[0].strip()
    if code.startswith("688") or code.startswith("689"):
        return BoardType.STAR
    if code.startswith("300") or code.startswith("301"):
        return BoardType.CHINEXT
    if symbol.endswith(".BJ") or code.startswith(("8", "43", "92")):
        return BoardType.BSE
    return BoardType.MAIN


def _round_tick(price: float) -> float:
    return float(Decimal(str(price)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def board_limit_pct(board: BoardType, is_st: bool) -> float:
    """Return statutory price limit ratio for the board and ST status."""
    if board == BoardType.BSE:
        return 0.30
    if board in {BoardType.STAR, BoardType.CHINEXT}:
        return 0.20
    return 0.05 if is_st else 0.10


def evaluate_price_limit_flags(
    *,
    prev_close: float,
    open_p: float,
    high_p: float,
    low_p: float,
    close_p: float,
    volume: float,
    board: BoardType,
    is_st: bool = False,
    listed_days: int = 999,
) -> PriceLimitFlags:
    """Evaluate A-share price-limit flags strictly on raw unadjusted prices."""
    if volume <= 0.0 or prev_close <= 0.0:
        return PriceLimitFlags(
            limit_up_price=None,
            limit_down_price=None,
            is_suspended=True,
            is_limit_up=False,
            is_limit_down=False,
            is_one_word_limit=False,
            touched_limit_up=False,
            is_broken_limit_up=False,
        )

    # First 5 trading days of IPO have no statutory price limit on A-share boards
    if listed_days <= 5:
        return PriceLimitFlags(
            limit_up_price=None,
            limit_down_price=None,
            is_suspended=False,
            is_limit_up=False,
            is_limit_down=False,
            is_one_word_limit=False,
            touched_limit_up=False,
            is_broken_limit_up=False,
        )

    pct = board_limit_pct(board, is_st)
    up_px = _round_tick(prev_close * (1.0 + pct))
    dn_px = _round_tick(prev_close * (1.0 - pct))
    tol = 1e-4

    is_up = close_p >= up_px - tol
    is_dn = close_p <= dn_px + tol
    touched_up = high_p >= up_px - tol
    broken_up = touched_up and not is_up
    one_word = abs(high_p - low_p) <= tol and (is_up or is_dn)

    return PriceLimitFlags(
        limit_up_price=up_px,
        limit_down_price=dn_px,
        is_suspended=False,
        is_limit_up=is_up,
        is_limit_down=is_dn,
        is_one_word_limit=one_word,
        touched_limit_up=touched_up,
        is_broken_limit_up=broken_up,
    )
