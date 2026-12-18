"""Markdown feasibility report generation with break-even and volume charts."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import DAYS_PER_MONTH, perform_sensitivity_analysis  # noqa: E402
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    if math.isinf(value):
        return "N/A"
    return f"CNY {value:,.2f}"


def _months(value: float) -> str:
    if math.isinf(value):
        return "Never (no positive net profit)"
    return f"{value:.1f} months"


def _pct(value: float) -> str:
    return f"{value:.1%}"


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(lines)


def _draw_break_even_chart(results: Dict[str, Any], project_name: str, path: Path) -> None:
    price = float(results["avg_item_price"])
    ratio = float(results["variable_cost_ratio"])
    fixed = float(results["monthly_fixed_cost"])
    orders = float(results["predicted_daily_orders"])
    be_daily = float(results["break_even_daily_orders"])

    candidates = [orders * 2.0, 10.0]
    if math.isfinite(be_daily):
        candidates.append(be_daily * 2.0)
    upper = max(candidates)

    xs = [upper * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + r * ratio for r in revenue]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, cost, label="Monthly total cost", color="tab:orange")
    if math.isfinite(be_daily):
        ax.axvline(be_daily, linestyle="--", color="gray", label=f"Break-even ({be_daily:.1f} orders/day)")
    ax.scatter(
        [orders],
        [orders * DAYS_PER_MONTH * price],
        color="red",
        zorder=5,
        label=f"Forecast ({orders:.1f} orders/day)",
    )
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Cost-Volume-Profit Analysis: {project_name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _draw_volume_curve(prediction: Dict[str, Any], project_name: str, path: Path) -> None:
    days: List[str] = prediction["day_names"]
    profile: List[float] = prediction["weekly_profile"]
    base = float(prediction["average_daily_orders"])
    values = [base * p for p in profile]

    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar([d[:3] for d in days], values, color="tab:green")
    ax.axhline(base, linestyle="--", color="gray", label=f"Average ({base:.1f})")
    ax.set_ylabel("Orders per day")
    ax.set_title(f"Weekly Order Volume Fluctuation: {project_name}")
    ax.legend()
    ax.grid(True, axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _build_markdown(
    project: Project,
    results: Dict[str, Any],
    prediction: Dict[str, Any],
    chart_name: str,
    curve_name: str,
) -> str:
    generated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    revenue = float(results["monthly_revenue"])
    fixed_breakdown = results["fixed_cost_breakdown"]
    variable_breakdown = results["variable_cost_breakdown"]
    be_daily = float(results["break_even_daily_orders"])
    be_text = f"{be_daily:.1f}" if math.isfinite(be_daily) else "N/A"

    categories = project.categories or {}
    total_share = sum(max(0.0, float(v)) for v in categories.values())
    category_rows = [
        (name, _pct(float(v) / total_share) if total_share > 0 else "-")
        for name, v in categories.items()
    ]
    category_table = _table(["Category", "Share"], category_rows) if category_rows else "_No category data._"

    kpi_table = _table(
        ["Indicator", "Value"],
        [
            ("Average daily orders", f"{float(results['predicted_daily_orders']):.1f} orders/day"),
            ("Customer unit price (after subsidy)", _money(float(results["avg_item_price"]))),
            ("Gross profit margin", _pct(float(results["gross_profit_margin"]))),
            ("Net profit (monthly)", _money(float(results["net_profit"]))),
            ("Payback period", _months(float(results["payback_period_months"]))),
            ("Monthly revenue", _money(revenue)),
            ("Break-even daily orders", f"{be_text} orders/day"),
        ],
    )

    forecast_table = _table(
        ["Stage", "Value"],
        [
            ("Exposure (location-adjusted traffic)", f"{float(prediction['exposure']):.1f}"),
            ("Location factor", f"{float(prediction['location_factor']):.2f}"),
            ("Category match score", f"{float(prediction['category_match_score']):.3f}"),
            ("In-store conversion rate", _pct(float(prediction["in_store_conversion_rate"]))),
            ("Visits per day", f"{float(prediction['visits_per_day']):.1f}"),
            ("Order conversion rate", _pct(float(prediction["order_conversion_rate"]))),
            ("Platform subsidy rate", _pct(float(prediction["platform_subsidy_rate"]))),
            ("Price elasticity", f"{float(prediction['price_elasticity']):.2f}"),
            ("Holiday factor", f"{float(prediction['holiday_factor']):.2f}"),
        ],
    )

    curve_rows = []
    for period, values in prediction["volume_curves"].items():
        curve_rows.append((period, ", ".join(f"{v:.1f}" for v in values)))
    curve_table = _table(["Period", "Orders/day (per day in period)"], curve_rows)

    fixed_table = _table(
        ["Fixed cost item", "Monthly (CNY)"],
        [(k.replace("_", " ").capitalize(), f"{v:,.2f}") for k, v in fixed_breakdown.items()]
        + [("Total fixed cost", f"{float(results['monthly_fixed_cost']):,.2f}")],
    )
    variable_table = _table(
        ["Variable cost item", "Monthly (CNY)"],
        [(k.replace("_", " ").capitalize(), f"{v:,.2f}") for k, v in variable_breakdown.items()]
        + [("Total variable cost", f"{float(results['monthly_variable_cost']):,.2f}")],
    )

    unit_rows = [
        (name, f"{value:,.2f}") for name, value in results.get("unit_contribution_by_category", {}).items()
    ]
    unit_table = _table(["Category", "Unit contribution (CNY/order)"], unit_rows) if unit_rows else "_No category data._"

    sensitivity = results.get("sensitivity_analysis", [])
    sensitivity_table = _table(
        ["Rank", "Factor", "Impact on monthly net profit (CNY)"],
        [(i + 1, name, f"{float(impact):,.2f}") for i, (name, impact) in enumerate(sensitivity)],
    )

    suggestions = results.get("suggestions", [])
    suggestion_lines = "\n".join(f"{i + 1}. {text}" for i, text in enumerate(suggestions))

    return f"""# Feasibility Analysis Report: {project.name}

Generated at: {generated}

## 1. Store Profile

- City: {project.city}
- Region: {project.area}
- Business district type: {project.business_circle_type}
- Coordinates (longitude, latitude): {project.longitude}, {project.latitude}

### Category Composition

{category_table}

## 2. Key Performance Indicators

{kpi_table}

## 3. Order Volume Forecast

Forecast chain: exposure -> in-store conversion (category match) -> order conversion (subsidy and price elasticity).

{forecast_table}

### Volume Fluctuation Curves ({prediction['decomposition_method']})

{curve_table}

![Weekly order volume fluctuation]({curve_name})

## 4. Cost Structure

Fixed and variable costs are separated; tiered ingredient discount in effect: {_pct(float(results['tier_discount_rate']))} ({results['tier_description']}).

{fixed_table}

{variable_table}

### Unit Contribution by Category

Contribution per order: {_money(float(results['contribution_per_order']))}

{unit_table}

## 5. Break-Even (Cost-Volume-Profit) Analysis

Break-even volume: {be_text} orders/day; break-even monthly revenue: {_money(float(results['break_even_monthly_revenue']))}.

![Break-even chart]({chart_name})

## 6. Sensitivity Ranking

Factors are ranked by the maximum change in monthly net profit caused by a +/-10% change.

{sensitivity_table}

## 7. Improvement Suggestions

{suggestion_lines}
"""


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Generate the Markdown feasibility report and charts.

    Returns the path (string) of the written .md file. The break-even chart is written to
    EVALUATION_DIR / f"{project.name}_break_even_chart.png".
    """
    merged: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in merged or "suggestions" not in merged:
        merged.update(perform_sensitivity_analysis(project, merged))

    prediction = predict_daily_orders(project)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    curve_path = EVALUATION_DIR / f"{project.name}_volume_curve.png"
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    _draw_break_even_chart(merged, project.name, chart_path)
    _draw_volume_curve(prediction, project.name, curve_path)

    markdown = _build_markdown(project, merged, prediction, chart_path.name, curve_path.name)
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
