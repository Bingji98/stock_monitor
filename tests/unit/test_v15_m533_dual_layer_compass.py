"""TDD contract tests for v15: Dual-layer first-principles M5.33 Futures Style & Duration Compass."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from stock_monitor.catalog import INDICATORS_BY_ID, build_template_params
from stock_monitor.config import load_app_config
from stock_monitor.domain.enums import SignalState
from stock_monitor.i18n import localize_snapshot

REPO_ROOT = Path(__file__).resolve().parents[2]


def _mk_futures_df(
    dates: pd.DatetimeIndex,
    *,
    spot: np.ndarray,
    front: np.ndarray,
    far: np.ndarray,
    front_dte: np.ndarray | int = 15,
    far_dte: np.ndarray | int = 90,
) -> pd.DataFrame:
    n = len(dates)
    return pd.DataFrame(
        {
            "spot_price": spot,
            "front_price": front,
            "front_dte": np.full(n, front_dte, dtype=int) if isinstance(front_dte, int) else front_dte,
            "far_price": far,
            "far_dte": np.full(n, far_dte, dtype=int) if isinstance(far_dte, int) else far_dte,
            "expected_div_pts": np.zeros(n),
            "far_expected_div_pts": np.zeros(n),
            "volume": np.full(n, 50000.0),
            "total_oi": np.full(n, 100000.0),
        },
        index=dates,
    )


def _far_price_for_ann_basis(spot: np.ndarray, ann_basis_pct: np.ndarray, dte: int = 90) -> np.ndarray:
    return spot * (1.0 + (ann_basis_pct / 100.0) * (dte / 365.0))


def test_v15_delivery_week_front_spike_does_not_pollute_m533() -> None:
    """Scenario 1: Extreme front-month expiry noise (DTE=2, -65% ann basis) must NOT pollute M5.33."""
    from stock_monitor.modules.barbell import evaluate_futures_style_compass

    dates = pd.bdate_range("2025-01-02", periods=280)
    n = len(dates)
    ih_spot = np.full(n, 2700.0)
    im_spot = np.linspace(5400.0, 6200.0, n)  # Strong IM/IH uptrend
    # Healthy far basis: IM improving from -6% to -2%, IH flat at -3% -> RelBasis rising, MktBasis high
    im_far_b = np.linspace(-6.0, -2.0, n)
    ih_far_b = np.full(n, -3.0)
    im_front = im_spot.copy()
    im_front[-3:] = im_spot[-3:] * 0.996  # -73% annualized near-month noise at DTE=2!
    dte_arr = np.full(n, 20, dtype=int)
    dte_arr[-3:] = 2

    im_df = _mk_futures_df(dates, spot=im_spot, front=im_front, far=_far_price_for_ann_basis(im_spot, im_far_b), front_dte=dte_arr)
    ih_df = _mk_futures_df(dates, spot=ih_spot, front=ih_spot, far=_far_price_for_ann_basis(ih_spot, ih_far_b), front_dte=dte_arr)
    tl_df = _mk_futures_df(dates, spot=np.linspace(116.0, 112.0, n), front=np.linspace(116.0, 112.0, n), far=np.linspace(116.0, 112.0, n))

    res = evaluate_futures_style_compass(im_df=im_df, ih_df=ih_df, tl_df=tl_df)
    assert res["compass_vote"] == "Growth / Small-Cap Tech"
    assert res["signal"] == SignalState.BULLISH_ENTRY
    assert res["hedge_stress_gate"] is False
    assert abs(res["rel_basis_5d_pp"]) < 10.0  # Clean far-quarter spread, NOT -65pp spike!


def test_v15_systemic_hedge_stress_vetoes_race_to_bottom_growth_trap() -> None:
    """Scenario 2: When both IM_far and IH_far plunge into 1Y bottom 20%, gate MUST block Growth -> WARNING."""
    from stock_monitor.modules.barbell import evaluate_futures_style_compass

    dates = pd.bdate_range("2025-01-02", periods=280)
    n = len(dates)
    ih_spot = np.full(n, 2700.0)
    # IM/IH dipping slightly below MA20 at tail while both indices suffer deep systemic discount
    im_spot = np.concatenate([np.full(n - 10, 6000.0), np.linspace(5980.0, 5820.0, 10)])
    # Normal history ~ -2% / -1%, then systemic crash: IH drops to -11%, IM drops to -10% (IM-IH ticks UP!)
    im_far_b = np.concatenate([np.full(n - 15, -2.5), np.linspace(-3.0, -10.0, 15)])
    ih_far_b = np.concatenate([np.full(n - 15, -1.5), np.linspace(-2.0, -11.5, 15)])

    im_df = _mk_futures_df(dates, spot=im_spot, front=im_spot, far=_far_price_for_ann_basis(im_spot, im_far_b))
    ih_df = _mk_futures_df(dates, spot=ih_spot, front=ih_spot, far=_far_price_for_ann_basis(ih_spot, ih_far_b))
    tl_df = _mk_futures_df(dates, spot=np.linspace(110.0, 118.0, n), front=np.linspace(110.0, 118.0, n), far=np.linspace(110.0, 118.0, n))

    res = evaluate_futures_style_compass(im_df=im_df, ih_df=ih_df, tl_df=tl_df)
    assert res["hedge_stress_gate"] is True
    assert res["compass_vote"] == "Defensive / Systemic Hedge Stress"
    assert res["signal"] == SignalState.WARNING
    assert res["mkt_basis_pct_1y"] is not None and res["mkt_basis_pct_1y"] <= 20.0

    # Even if IM/IH bounces above MA20 with weak bond during stress, gate MUST downgrade Growth -> Balanced!
    im_spot_bounce = np.concatenate([np.full(n - 10, 5800.0), np.linspace(5850.0, 6100.0, 10)])
    im_df_b = _mk_futures_df(dates, spot=im_spot_bounce, front=im_spot_bounce, far=_far_price_for_ann_basis(im_spot_bounce, im_far_b))
    tl_weak = _mk_futures_df(dates, spot=np.linspace(118.0, 110.0, n), front=np.linspace(118.0, 110.0, n), far=np.linspace(118.0, 110.0, n))
    res_bounce = evaluate_futures_style_compass(im_df=im_df_b, ih_df=ih_df, tl_df=tl_weak)
    assert res_bounce["hedge_stress_gate"] is True
    assert res_bounce["compass_vote"] == "Balanced"
    assert res_bounce["signal"] == SignalState.NEUTRAL_HOLD


def test_v15_bond_bear_with_large_cap_lead_stays_balanced_not_dividend_bull() -> None:
    """Scenario 3: In reflation/bond-bear (TL < SMA20) with large-cap lead (IM/IH < SMA20) and improving rel basis -> Balanced."""
    from stock_monitor.modules.barbell import evaluate_futures_style_compass

    dates = pd.bdate_range("2025-01-02", periods=280)
    n = len(dates)
    ih_spot = np.linspace(2600.0, 3000.0, n)  # Large-cap cyclical leading
    im_spot = np.full(n, 5800.0)              # IM/IH falling (< SMA20)
    im_far_b = np.linspace(-5.0, -1.0, n)     # Rel basis improving (+1 growth)
    ih_far_b = np.full(n, -2.0)
    tl_bear = np.linspace(118.0, 108.0, n)    # Bond bear: TL < SMA20 (+1 growth / 0 defense)

    im_df = _mk_futures_df(dates, spot=im_spot, front=im_spot, far=_far_price_for_ann_basis(im_spot, im_far_b))
    ih_df = _mk_futures_df(dates, spot=ih_spot, front=ih_spot, far=_far_price_for_ann_basis(ih_spot, ih_far_b))
    tl_df = _mk_futures_df(dates, spot=tl_bear, front=tl_bear, far=tl_bear)

    res = evaluate_futures_style_compass(im_df=im_df, ih_df=ih_df, tl_df=tl_df)
    assert res["tl_bond_bull"] is False and res["tl_bond_weak"] is True
    assert res["compass_vote"] == "Balanced"
    assert res["signal"] == SignalState.NEUTRAL_HOLD


def test_v15_spot_ratio_immune_to_front_roll_jump_and_tl_falls_back_to_t10() -> None:
    """Scenario 4: IM/IH uses spot_price (ignoring front-month roll gap) and falls back to 10Y T when TL is empty."""
    from stock_monitor.modules.barbell import evaluate_futures_style_compass

    dates = pd.bdate_range("2022-08-01", periods=100)
    n = len(dates)
    ih_spot = np.full(n, 2700.0)
    im_spot = np.full(n, 5400.0)
    # Introduce huge artificial front-month roll gap on IM while spot stays flat 2.000
    im_front = np.concatenate([np.full(n - 5, 5300.0), np.full(5, 5700.0)])
    im_df = _mk_futures_df(dates, spot=im_spot, front=im_front, far=_far_price_for_ann_basis(im_spot, np.full(n, -4.0)))
    ih_df = _mk_futures_df(dates, spot=ih_spot, front=ih_spot, far=_far_price_for_ann_basis(ih_spot, np.full(n, -2.0)))
    t10_bull = np.linspace(100.0, 105.0, n)
    t10_df = _mk_futures_df(dates, spot=t10_bull, front=t10_bull, far=t10_bull)

    res = evaluate_futures_style_compass(im_df=im_df, ih_df=ih_df, tl_df=pd.DataFrame(), t10_df=t10_df)
    assert float(res["im_ih_ratio"].iloc[-1]) == pytest.approx(2.0, abs=1e-6)
    assert res["tl_bond_bull"] is True
    assert res["bond_proxy_symbol"] == "T"
    assert res["compass_vote"] == "Defensive / Large-Cap Dividend"


def test_v15_warmup_guards_block_unvetted_growth_and_short_ma20_false_defense() -> None:
    """Hardening tests: <20D far-basis must not cast false SMA5==SMA20 defense vote; missing 1Y gate must cap Growth at Balanced."""
    from stock_monitor.modules.barbell import evaluate_futures_style_compass

    # Case A: 5 rising far-basis sessions (<20D) must NOT fire f2_def
    dts5 = pd.bdate_range("2025-01-02", periods=5)
    im5 = _mk_futures_df(dts5, spot=np.full(5, 6000.0), front=np.full(5, 6000.0), far=_far_price_for_ann_basis(np.full(5, 6000.0), np.array([-5, -4, -3, -2, -1], dtype=float)))
    ih5 = _mk_futures_df(dts5, spot=np.full(5, 2700.0), front=np.full(5, 2700.0), far=_far_price_for_ann_basis(np.full(5, 2700.0), np.full(5, -3.0)))
    r5 = evaluate_futures_style_compass(im_df=im5, ih_df=ih5, tl_df=pd.DataFrame())
    assert r5["def_votes"] == 0 and r5["compass_vote"] == "Balanced"

    # Case B: 30 sessions (<60D 1Y percentile warmup) with rising IM/IH & weak TL must NOT emit unvetted BULLISH_ENTRY
    dts30 = pd.bdate_range("2025-01-02", periods=30)
    im_sp = np.linspace(5500.0, 6200.0, 30)
    ih_sp = np.full(30, 2700.0)
    im30 = _mk_futures_df(dts30, spot=im_sp, front=im_sp, far=_far_price_for_ann_basis(im_sp, np.linspace(-5.0, -1.0, 30)))
    ih30 = _mk_futures_df(dts30, spot=ih_sp, front=ih_sp, far=_far_price_for_ann_basis(ih_sp, np.full(30, -3.0)))
    tl30 = _mk_futures_df(dts30, spot=np.linspace(116.0, 110.0, 30), front=np.linspace(116.0, 110.0, 30), far=np.linspace(116.0, 110.0, 30))
    r30 = evaluate_futures_style_compass(im_df=im30, ih_df=ih30, tl_df=tl30)
    assert r30["mkt_basis_pct_1y"] is None
    assert r30["compass_vote"] == "Balanced" and r30["signal"] == SignalState.NEUTRAL_HOLD


def test_v15_m533_catalog_trace_spec_and_i18n_alignment() -> None:
    """Scenario 5: Catalog M5.33, trace_spec, and i18n reflect dual-layer far-basis + Hedge Stress cleanly."""
    cfg = load_app_config(REPO_ROOT / "config")
    params = build_template_params(cfg)
    zh = INDICATORS_BY_ID["M5.33"].render(lang="zh", params=params)
    en = INDICATORS_BY_ID["M5.33"].render(lang="en", params=params)
    assert "2.5pp" not in zh["formula"] and "5.0pp" not in zh["formula"]
    assert "IM_far" in zh["formula"] and "MktBasis" in zh["formula"]
    assert "IM_far" in en["formula"] and "MktBasis" in en["formula"]

    fake_snap = {
        "recommended_regime": "balanced_barbell",
        "modules": {
            "barbell": {
                "title": "Barbell",
                "score": 50.0,
                "state": "neutral_hold",
                "summary": "",
                "readings": [
                    {
                        "indicator_id": "M5.33",
                        "name": "M5.33",
                        "raw_value": 2.15,
                        "unit": "x",
                        "percentile_3y": 50.0,
                        "signal": "warning",
                        "interpretation": "",
                        "extra": {
                            "compass_vote": "Defensive / Systemic Hedge Stress",
                            "hedge_stress_gate": True,
                            "mkt_basis_pct_1y": 11.2,
                            "rel_basis_5d_pp": -1.45,
                        },
                    }
                ],
                "checklist": [],
            }
        },
    }
    zh_loc = localize_snapshot(fake_snap, "zh")
    en_loc = localize_snapshot(fake_snap, "en")
    r_zh = zh_loc["modules"]["barbell"]["readings"][0]
    r_en = en_loc["modules"]["barbell"]["readings"][0]
    assert "对冲承压" in r_zh["interpretation"] or "贴水压力" in r_zh["interpretation"]
    assert "Hedge Stress" in r_en["extra"]["context_note"]
