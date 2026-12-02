"""End-to-end DashboardEngine orchestrating ingestion, Modules 1-5, custom sectors & watchlist stocks."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from stock_monitor.config import AppConfig
from stock_monitor.data.provider import MarketDataProvider
from stock_monitor.data.sources.akshare_source import AKShareSource
from stock_monitor.data.sources.demo_source import DEMO_SCENARIOS, DemoScenarioSource
from stock_monitor.data.sources.live_source import LiveMarketSource
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore
from stock_monitor.domain.enums import AssetClass
from stock_monitor.domain.signals import BarbellCockpitSnapshot
from stock_monitor.factors.basket_pipeline import evaluate_sector_basket
from stock_monitor.factors.equity_pipeline import evaluate_stock_diagnostics
from stock_monitor.modules.barbell import evaluate_barbell_module
from stock_monitor.modules.broad_market import evaluate_broad_market_module
from stock_monitor.modules.dividend_defense import evaluate_dividend_defense_module
from stock_monitor.modules.smart_money import evaluate_smart_money_module
from stock_monitor.modules.tech_offense import evaluate_tech_offense_module


class DashboardEngine:
    """Coordinates market data queries, Modules 1-6 computation, and SQLite snapshot persistence."""

    def __init__(
        self,
        *,
        cfg: AppConfig,
        store: SQLiteStore,
        universe: UniverseStore,
    ) -> None:
        self.cfg = cfg
        self.store = store
        self.universe = universe
        self.provider = MarketDataProvider(
            store,
            universe,
            max_staleness_days=int(cfg.ingest.get("max_staleness_days", 7)),
        )

    @staticmethod
    def available_scenarios() -> dict[str, str]:
        return dict(DEMO_SCENARIOS)

    def seed_demo_and_compute(self, scenario: str = "balanced", lookback_days: int | None = None) -> BarbellCockpitSnapshot:
        days = lookback_days or int(self.cfg.ingest.get("default_lookback_days", 360))
        DemoScenarioSource(scenario=scenario, lookback_days=days).ingest_all(
            self.store,
            self.universe.list_assets(),
        )
        return self.compute_snapshot(scenario=scenario)

    def sync_realtime_and_compute(
        self,
        *,
        fast_incremental: bool = False,
    ) -> tuple[BarbellCockpitSnapshot, dict[str, Any]]:
        days = int(self.cfg.ingest.get("default_lookback_days", 850))
        live_src = LiveMarketSource(lookback_bars=days)
        telemetry = live_src.sync_all(
            self.store,
            self.universe.list_assets(),
            fast_incremental=fast_incremental,
        )
        snap = self.compute_snapshot(scenario="live")
        return snap, telemetry

    def sync_live_and_compute(self, start_date: str = "20230101") -> BarbellCockpitSnapshot:
        snap, _telemetry = self.sync_realtime_and_compute(fast_incremental=False)
        return snap

    def backfill_full_breadth_and_compute(
        self,
        *,
        max_workers: int = 24,
    ) -> tuple[BarbellCockpitSnapshot, dict[str, Any]]:
        days = int(self.cfg.ingest.get("default_lookback_days", 850))
        live_src = LiveMarketSource(lookback_bars=days)
        telemetry = live_src.backfill_full_market_breadth(self.store, max_workers=max_workers)
        snap = self.compute_snapshot(scenario="live")
        return snap, telemetry

    def compute_snapshot(
        self,
        scenario: str = "live",
        as_of_date: str | None = None,
        *,
        now_cst: datetime | None = None,
    ) -> BarbellCockpitSnapshot:
        active_provider = (
            MarketDataProvider(
                self.store,
                self.universe,
                max_staleness_days=int(self.cfg.ingest.get("max_staleness_days", 7)),
                as_of_date=as_of_date,
            )
            if as_of_date
            else self.provider
        )
        sse_dates = active_provider.get_sse_dates()
        as_of_str = sse_dates[-1].strftime("%Y-%m-%d") if len(sse_dates) > 0 else (as_of_date or "2026-11-30")
        eff_now = None if as_of_date else (now_cst or (datetime.now(timezone(timedelta(hours=8))) if scenario == "live" else None))

        # Module 1: Broad Market
        broad_card = evaluate_broad_market_module(active_provider, self.cfg, now_cst=eff_now)

        # Module 2: Futures & Options Smart Money
        smart_card, smart_meta = evaluate_smart_money_module(active_provider, self.cfg)

        # Module 3: Hard Tech Offense
        tech_card, tech_meta = evaluate_tech_offense_module(active_provider, self.cfg)

        # Module 4: Dividend Defense & Entry/Exit Checklist
        div_card, div_meta = evaluate_dividend_defense_module(
            active_provider,
            self.cfg,
            tmt_overcrowded=bool(tech_meta["tmt_overcrowded"]),
            tl_bond_uptrend=bool(smart_meta["tl_10d_up"]),
            curve_regime=str(smart_meta["curve_regime"]),
        )

        # Module 5: Barbell Scissors & Master Cockpit
        barbell_card, alloc = evaluate_barbell_module(
            active_provider,
            self.cfg,
            broad_card=broad_card,
            smart_card=smart_card,
            tech_card=tech_card,
            div_card=div_card,
            smart_meta=smart_meta,
            tech_meta=tech_meta,
            div_meta=div_meta,
        )

        # Module 6A (M6.35): Evaluate ALL sector_baskets & Barbell core legs (including official 000922.CSI defense index)
        sector_specs = [
            a
            for a in self.universe.list_assets()
            if a.asset_class == AssetClass.SECTOR_BASKET or a.include_in_barbell
        ]
        sector_diags: list[dict[str, Any]] = [
            evaluate_sector_basket(sp, active_provider, self.cfg) for sp in sector_specs
        ]
        sector_diags.sort(key=lambda d: 0.0 if d.get("score") is None else float(d["score"]), reverse=True)
        sec_map = {d["symbol"]: d for d in sector_diags}

        # Module 6B (M6.36): Evaluate ALL watchlist individual equities (3-level resonance + 2xATR stop)
        equity_specs = self.universe.list_assets(asset_class=AssetClass.EQUITY)
        stock_diags: list[dict[str, Any]] = [
            evaluate_stock_diagnostics(
                eq_sp,
                active_provider,
                self.cfg,
                broad_score=broad_card.score,
                sector_diagnostics=sec_map,
            )
            for eq_sp in equity_specs
        ]

        m12_r = next((r for r in broad_card.readings if r.indicator_id == "M1.12"), None)
        turn_sum: dict[str, Any] = {}
        if m12_r is not None:
            ex12 = m12_r.extra or {}
            turn_sum = {
                "actual_turnover_tn": ex12.get("actual_turnover_tn"),
                "projected_turnover_tn": ex12.get("projected_turnover_tn"),
                "effective_turnover_tn": ex12.get("effective_turnover_tn"),
                "is_intraday_projected": bool(ex12.get("is_intraday_projected", False)),
                "intraday_cum_fraction": ex12.get("intraday_cum_fraction"),
                "prev_turnover_tn": ex12.get("prev_turnover_tn"),
                "delta_prev_yi": ex12.get("delta_prev_yi"),
                "delta_prev_pct": ex12.get("delta_prev_pct"),
                "ma5_turnover_tn": ex12.get("ma5_turnover_tn"),
                "ma20_turnover_tn": ex12.get("ma20_turnover_tn"),
                "vol_ratio_5d": ex12.get("vol_ratio_5d"),
                "vol_ratio_20d": ex12.get("vol_ratio_20d"),
                "percentile_3y": m12_r.percentile_3y,
            }

        snap = BarbellCockpitSnapshot(
            as_of_date=as_of_str,
            broad_score=broad_card.score,
            smart_money_score=smart_card.score,
            tech_offense_score=tech_card.score,
            dividend_defense_score=div_card.score,
            recommended_regime=alloc["recommended_regime"],
            suggested_equity_cap_pct=alloc["suggested_equity_cap_pct"],
            suggested_tech_weight_pct=alloc["suggested_tech_weight_pct"],
            suggested_dividend_weight_pct=alloc["suggested_dividend_weight_pct"],
            suggested_cash_bond_pct=alloc["suggested_cash_bond_pct"],
            headline=alloc["headline"],
            action_notes=alloc["action_notes"],
            modules={
                "broad_market": broad_card,
                "smart_money": smart_card,
                "tech_offense": tech_card,
                "dividend_defense": div_card,
                "barbell": barbell_card,
            },
            sector_rankings=tuple(sector_diags),
            stock_diagnostics=tuple(stock_diags),
            turnover_summary=turn_sum,
        )
        self.store.save_cockpit_snapshot(as_of_str, scenario, snap.to_dict())
        return snap
