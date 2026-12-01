"""Plotly JSON chart specification builders for RRG, Barbell Allocation, and Return Scissors."""

from __future__ import annotations

import json
from typing import Any, Sequence

import plotly.graph_objects as go


def _to_spec(fig: go.Figure) -> dict[str, Any]:
    return json.loads(fig.to_json())


def build_rrg_quadrant_spec(sector_rankings: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Build 4-Quadrant Relative Rotation Graph (RRG) Plotly JSON spec."""
    fig = go.Figure()
    palette = ["#38bdf8", "#34d399", "#fbbf24", "#f472b6", "#a78bfa", "#fb7185"]

    for idx, sec in enumerate(sector_rankings):
        trail_x = sec.get("rrg_trail_ratio") or [sec.get("rrg_rs_ratio", 100.0)]
        trail_y = sec.get("rrg_trail_momentum") or [sec.get("rrg_rs_momentum", 100.0)]
        color = palette[idx % len(palette)]
        fig.add_trace(
            go.Scatter(
                x=trail_x,
                y=trail_y,
                mode="lines+markers+text",
                name=str(sec.get("name", sec.get("symbol"))),
                text=[""] * max(0, len(trail_x) - 1) + [str(sec.get("name", ""))],
                textposition="top center",
                line={"color": color, "width": 2},
                marker={"size": [5] * max(0, len(trail_x) - 1) + [12], "color": color},
            )
        )

    fig.update_layout(
        title="Sector Relative Rotation Graph (JdK RRG vs CSI 300)",
        xaxis_title="RS-Ratio (Relative Trend)",
        yaxis_title="RS-Momentum (Rate of Change)",
        template="plotly_dark",
        paper_bgcolor="#0f172a",
        plot_bgcolor="#0f172a",
        margin={"l": 45, "r": 25, "t": 45, "b": 40},
        shapes=[
            {"type": "line", "x0": 100, "x1": 100, "y0": 80, "y1": 120, "line": {"color": "#475569", "dash": "dash"}},
            {"type": "line", "x0": 80, "x1": 120, "y0": 100, "y1": 100, "line": {"color": "#475569", "dash": "dash"}},
        ],
    )
    return _to_spec(fig)


def build_allocation_donut_spec(snapshot_dict: dict[str, Any]) -> dict[str, Any]:
    """Build Barbell Portfolio Allocation Donut Plotly JSON spec."""
    labels = ["Hard Tech Offense", "Dividend Low-Vol Defense", "Treasury / Cash Buffer"]
    values = [
        float(snapshot_dict.get("suggested_tech_weight_pct", 35.0)),
        float(snapshot_dict.get("suggested_dividend_weight_pct", 35.0)),
        float(snapshot_dict.get("suggested_cash_bond_pct", 30.0)),
    ]
    fig = go.Figure(
        data=[
            go.Pie(
                labels=labels,
                values=values,
                hole=0.62,
                marker={"colors": ["#38bdf8", "#10b981", "#64748b"]},
                textinfo="label+percent",
            )
        ]
    )
    fig.update_layout(
        title="Suggested Barbell Target Allocation",
        template="plotly_dark",
        paper_bgcolor="#0f172a",
        plot_bgcolor="#0f172a",
        margin={"l": 20, "r": 20, "t": 45, "b": 20},
        showlegend=False,
    )
    return _to_spec(fig)


def build_barbell_scissors_spec(barbell_card_dict: dict[str, Any]) -> dict[str, Any]:
    """Build Tech-minus-Dividend 20D Return Scissors time-series Plotly JSON spec."""
    readings = barbell_card_dict.get("readings") or []
    by_id = {r["indicator_id"]: r for r in readings}
    sc = by_id.get("M5.31", {})
    extra = sc.get("extra") or {}
    dates = extra.get("history_dates") or []
    vals = extra.get("history_values") or []

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=dates,
            y=vals,
            mode="lines",
            name="Tech - Dividend 20D Return Spread (%)",
            line={"color": "#f59e0b", "width": 2.2},
            fill="tozeroy",
            fillcolor="rgba(245, 158, 11, 0.14)",
        )
    )
    fig.update_layout(
        title="Barbell 20D Return Scissors (Hard Tech minus CSI Dividend %)",
        xaxis_title="Trade Date",
        yaxis_title="20D Excess Spread (%)",
        template="plotly_dark",
        paper_bgcolor="#0f172a",
        plot_bgcolor="#0f172a",
        margin={"l": 45, "r": 25, "t": 45, "b": 40},
    )
    return _to_spec(fig)
