"""Break-even analysis under different order volume scenarios, with charts."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from ..core.project_models import Project

DAYS_PER_MONTH = 30
SCENARIOS = (
    ("pessimistic (-40%)", 0.6),
    ("conservative (-20%)", 0.8),
    ("base case", 1.0),
    ("optimistic (+20%)", 1.2),
    ("aggressive (+40%)", 1.4),
)


def compute_break_even_point(analysis_results: dict) -> float:
    """Daily orders needed for zero monthly net profit (inf when impossible)."""
    contribution = float(analysis_results["contribution_per_order"])
    fixed = float(analysis_results["monthly_fixed_costs"])
    if contribution <= 0:
        return float("inf")
    return fixed / (contribution * DAYS_PER_MONTH)


def build_break_even_scenarios(analysis_results: dict) -> List[Dict[str, object]]:
    """Monthly net profit for several order volume scenarios."""
    contribution = float(analysis_results["contribution_per_order"])
    fixed = float(analysis_results["monthly_fixed_costs"])
    base_orders = float(analysis_results["predicted_daily_orders"])
    scenarios: List[Dict[str, object]] = []
    for name, multiplier in SCENARIOS:
        daily = base_orders * multiplier
        profit = daily * DAYS_PER_MONTH * contribution - fixed
        scenarios.append({
            "scenario": name,
            "daily_orders": round(daily, 4),
            "monthly_profit": round(profit, 4),
        })
    return scenarios


def render_break_even_chart(project: Project, analysis_results: dict, output_path) -> Path:
    """Draw the break-even chart (profit versus daily orders) and save it as PNG."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    contribution = float(analysis_results["contribution_per_order"])
    fixed = float(analysis_results["monthly_fixed_costs"])
    base_orders = float(analysis_results["predicted_daily_orders"])
    break_even = compute_break_even_point(analysis_results)

    candidates = [base_orders * 1.6, 10.0]
    if math.isfinite(break_even):
        candidates.append(break_even * 1.3)
    upper = max(candidates)
    xs = [upper * i / 100.0 for i in range(101)]
    ys = [x * DAYS_PER_MONTH * contribution - fixed for x in xs]

    figure = Figure(figsize=(8, 5))
    FigureCanvasAgg(figure)
    axis = figure.add_subplot(111)
    axis.plot(xs, ys, label="Monthly net profit")
    axis.axhline(0, color="gray", linestyle="--")

    scenarios = build_break_even_scenarios(analysis_results)
    axis.scatter(
        [s["daily_orders"] for s in scenarios],
        [s["monthly_profit"] for s in scenarios],
        color="orange", zorder=3, label="Volume scenarios",
    )
    if math.isfinite(break_even):
        axis.axvline(break_even, color="red", linestyle=":",
                     label=f"Break-even {break_even:.1f} orders/day")

    axis.set_xlabel("Average daily orders")
    axis.set_ylabel("Monthly net profit (CNY)")
    axis.set_title(f"Break-even analysis: {project.name}")
    axis.grid(alpha=0.3)
    axis.legend()
    figure.tight_layout()
    figure.savefig(output_path, dpi=120)
    return output_path
