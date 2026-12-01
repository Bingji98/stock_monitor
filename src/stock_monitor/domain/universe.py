"""Declarative asset and basket universe specifications."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from stock_monitor.domain.enums import AssetClass, BarbellRole, BoardType, ExchangeCalendar


@dataclass(frozen=True)
class AssetSpec:
    symbol: str
    name: str
    asset_class: AssetClass
    calendar: ExchangeCalendar = ExchangeCalendar.SSE
    barbell_role: BarbellRole = BarbellRole.WATCHLIST
    include_in_barbell: bool = False
    board: BoardType | None = None
    benchmark: str = "000300.SH"
    parent_sector: str | None = None
    etf_proxy: str | None = None
    option_underlying: str | None = None
    sw_industry: str | None = None
    weighting: str = "free_float_mv"
    tags: tuple[str, ...] = ()
    members: tuple[str, ...] = ()
    sub_bucket_map: dict[str, tuple[str, ...]] = field(default_factory=dict)
    proxy_futures: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.symbol or not self.symbol.strip():
            raise ValueError("AssetSpec.symbol cannot be empty")
        if not self.name or not self.name.strip():
            raise ValueError("AssetSpec.name cannot be empty")

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> AssetSpec:
        sub_map = {
            str(k): tuple(str(x) for x in v)
            for k, v in (raw.get("sub_bucket_map") or {}).items()
        }
        board_raw = raw.get("board")
        return cls(
            symbol=str(raw["symbol"]).strip(),
            name=str(raw["name"]).strip(),
            asset_class=AssetClass(raw["asset_class"]),
            calendar=ExchangeCalendar(raw.get("calendar", "SSE")),
            barbell_role=BarbellRole(raw.get("barbell_role", "watchlist")),
            include_in_barbell=bool(raw.get("include_in_barbell", False)),
            board=BoardType(board_raw) if board_raw else None,
            benchmark=str(raw.get("benchmark", "000300.SH")),
            parent_sector=raw.get("parent_sector"),
            etf_proxy=raw.get("etf_proxy"),
            option_underlying=raw.get("option_underlying"),
            sw_industry=raw.get("sw_industry"),
            weighting=str(raw.get("weighting", "free_float_mv")),
            tags=tuple(str(t) for t in (raw.get("tags") or [])),
            members=tuple(str(m) for m in (raw.get("members") or [])),
            sub_bucket_map=sub_map,
            proxy_futures=tuple(str(p) for p in (raw.get("proxy_futures") or [])),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "name": self.name,
            "asset_class": self.asset_class.value,
            "calendar": self.calendar.value,
            "barbell_role": self.barbell_role.value,
            "include_in_barbell": self.include_in_barbell,
            "board": self.board.value if self.board else None,
            "benchmark": self.benchmark,
            "parent_sector": self.parent_sector,
            "etf_proxy": self.etf_proxy,
            "option_underlying": self.option_underlying,
            "sw_industry": self.sw_industry,
            "weighting": self.weighting,
            "tags": list(self.tags),
            "members": list(self.members),
            "sub_bucket_map": {k: list(v) for k, v in self.sub_bucket_map.items()},
            "proxy_futures": list(self.proxy_futures),
        }
