"""Feasibility report (Markdown) and break-even chart generation."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    PAYBACK_CAP_MONTHS,
    UNREACHABLE_ORDERS,
    cost_structure,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import SENSITIVITY_FACTORS, Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def build_break_even_scenarios(project: Project, analysis_results: dict, points: int = 10) -> List[Dict[str, float]]:
    """Revenue and cost figures under a range of daily order volume scenarios."""
    price = float(analysis_results["avg_item_price"])
    base = float(analysis_results["predicted_daily_orders"])
    break_even = float(analysis_results["break_even_daily_orders"])
    upper = max(base * 1.5, 10.0)
    if break_even < UNREACHABLE_ORDERS:
        upper = max(upper, break_even * 1.3)
    rows: List[Dict[str, float]] = []
    for i in range(points + 1):
        orders = upper * i / points
        cs = cost_structure(project, orders, price)
        revenue = cs["monthly_revenue"]
        total_cost = cs["monthly_variable_cost"] + cs["monthly_fixed_cost"]
        rows.append({
            "daily_orders": orders,
            "monthly_revenue": revenue,
            "monthly_total_cost": total_cost,
            "monthly_profit": revenue - total_cost,
        })
    return rows


def plot_break_even_chart(project: Project, analysis_results: dict) -> Path:
    """Draw revenue vs. total cost across order volumes and save the PNG image."""
    scenarios = build_break_even_scenarios(project, analysis_results)
    xs = [row["daily_orders"] for row in scenarios]
    revenue = [row["monthly_revenue"] for row in scenarios]
    costs = [row["monthly_total_cost"] for row in scenarios]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, marker="o", label="Monthly revenue")
    ax.plot(xs, costs, marker="s", label="Monthly total cost")
    break_even = float(analysis_results["break_even_daily_orders"])
    if break_even < UNREACHABLE_ORDERS:
        price = float(analysis_results["avg_item_price"])
        ax.scatter(
            [break_even],
            [price * break_even * DAYS_PER_MONTH],
            color="red",
            zorder=5,
            label=f"Break-even ({break_even:.1f} orders/day)",
        )
    ax.axvline(
        float(analysis_results["predicted_daily_orders"]),
        color="gray",
        linestyle="--",
        label="Forecast daily orders",
    )
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _table(headers: List[str], rows: List[List[object]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _num(value: float) -> str:
    """Plain numeric cell: two decimals, no thousands separator, so it stays machine-readable."""
    return f"{float(value):.2f}"


def _full(value: float) -> str:
    """Full-precision plain numeric cell (no rounding, no thousands separator)."""
    return repr(float(value))


def _pct(value: float) -> str:
    """Plain percentage number (e.g. 35.00 for 35%) with the unit in the header."""
    return f"{float(value) * 100:.2f}"


def _render_markdown(project: Project, prediction: dict, results: dict, scenarios: List[Dict[str, float]]) -> str:
    sections: List[str] = []
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    break_even_reachable = break_even < UNREACHABLE_ORDERS
    payback = float(results["payback_period_months"])
    payback_recoverable = payback < PAYBACK_CAP_MONTHS
    safety = (orders - break_even) / orders if orders > 0 and break_even_reachable else None
    categories_text = ", ".join(f"{k} {_pct(v)}%" for k, v in project.categories.items()) or "Not provided"
    sens = list(results.get("sensitivity_analysis", []))
    suggestions = list(results.get("suggestions", []))

    sections.append(f"# Feasibility Analysis Report: {project.name}")

    sections.append("## 1. Project Overview")
    sections.append(_table(["Item", "Value"], [
        ["City", project.city],
        ["Region", project.area],
        ["Business district type", project.business_circle_type],
        ["Longitude", _num(project.longitude)],
        ["Latitude", _num(project.latitude)],
        ["Category composition (%)", categories_text],
        ["List price per order (CNY)", _num(project.avg_item_price)],
        ["Platform subsidy rate (%)", _pct(project.subsidy_rate)],
        ["Price elasticity coefficient", _num(project.price_elasticity)],
        ["Category influence factor", _num(project.category_influence)],
        ["Initial investment (CNY)", _num(project.initial_investment)],
    ]))

    sections.append("## 2. Key Performance Indicators")
    sections.append(_table(["Indicator", "Value", "Unit"], [
        ["Average daily orders", _full(orders), "orders/day"],
        ["Customer unit price after subsidy", _full(results["avg_item_price"]), "CNY"],
        ["Monthly revenue", _full(results["monthly_revenue"]), "CNY"],
        ["Gross profit margin", _full(results["gross_profit_margin"] * 100), "%"],
        ["Monthly net profit", _full(results["net_profit"]), "CNY"],
        ["Payback period", _full(payback), "months"],
        ["Payback status", "Recoverable" if payback_recoverable else "Not recoverable", "-"],
    ]))

    sections.append("## 3. Order Volume Forecast")
    sections.append(_table(["Metric", "Value", "Unit"], [
        ["Exposure (traffic x location factor)", _num(prediction["exposure"]), "visitors/day"],
        ["Location factor", _num(prediction["location_factor"]), "-"],
        ["Category match score", _pct(prediction["category_match_score"]), "%"],
        ["In-store conversion rate", _pct(prediction["in_store_conversion"]), "%"],
        ["Order conversion rate", _pct(prediction["order_conversion"]), "%"],
        ["Price factor from subsidy", f"{prediction['price_factor']:.3f}", "-"],
        ["Weekday daily orders", _num(prediction["weekday_orders"]), "orders/day"],
        ["Weekend daily orders", _num(prediction["weekend_orders"]), "orders/day"],
        ["Holiday daily orders", _num(prediction["holiday_orders"]), "orders/day"],
    ]))

    sections.append("## 4. Cost Structure")
    sections.append(_table(["Item", "Value", "Unit"], [
        ["Monthly rent", _num(project.monthly_rent), "CNY/month"],
        ["Monthly labor cost", _num(project.monthly_labor_cost), "CNY/month"],
        ["Monthly marketing cost", _num(project.monthly_marketing_cost), "CNY/month"],
        ["Monthly equipment depreciation", _num(project.initial_investment / 36.0), "CNY/month"],
        ["Total fixed cost", _full(results["monthly_fixed_cost"]), "CNY/month"],
        ["Total variable cost", _full(results["monthly_variable_cost"]), "CNY/month"],
        ["Contribution per order", _full(results["contribution_per_order"]), "CNY/order"],
    ]))

    sections.append("## 5. Break-even Analysis")
    sections.append(_table(["Metric", "Value", "Unit"], [
        ["Break-even daily orders", _full(break_even), "orders/day"],
        ["Break-even status", "Reachable" if break_even_reachable else "Unreachable", "-"],
        ["Forecast daily orders", _full(orders), "orders/day"],
        ["Safety margin above break-even", _full(safety * 100) if safety is not None else "0.0", "%"],
    ]))
    sections.append(_table(
        ["Daily orders", "Monthly revenue", "Monthly total cost", "Monthly profit"],
        [[_num(r["daily_orders"]), _num(r["monthly_revenue"]), _num(r["monthly_total_cost"]),
          _num(r["monthly_profit"])] for r in scenarios],
    ))

    sections.append("## 6. Sensitivity Ranking")
    sections.append(_table(
        ["Rank", "Factor", "Net profit impact (CNY/month)"],
        [[i + 1, name, _num(value)] for i, (name, value) in enumerate(sens)],
    ))

    sections.append("## 7. Key Profitability Factors")
    order_index = {name: i for i, name in enumerate(SENSITIVITY_FACTORS)}
    ranked = [(name, value) for name, value in sens if value > 0][:5]
    key_factors = sorted(ranked, key=lambda item: order_index.get(item[0], len(order_index)))
    if key_factors:
        sections.append(_table(
            ["Factor", "Net profit impact (CNY/month)"],
            [[name, _num(value)] for name, value in key_factors],
        ))
    else:
        sections.append(_table(
            ["Factor", "Net profit impact (CNY/month)"],
            [["None", "0.00"]],
        ))

    sections.append("## 8. Improvement Suggestions")
    if suggestions:
        sections.append(_table(
            ["No.", "Suggested area"],
            [[i + 1, text] for i, text in enumerate(suggestions)],
        ))
    else:
        sections.append(_table(["No.", "Suggested area"], [[0, "None"]]))

    return "\n\n".join(sections) + "\n"


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report as Markdown (headings and tables only) and the break-even image.

    Returns the path of the written .md file as a string.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, analysis_results))

    prediction = predict_daily_orders(project)
    plot_break_even_chart(project, results)
    scenarios = build_break_even_scenarios(project, results)
    markdown = _render_markdown(project, prediction, results, scenarios)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    path.write_text(markdown, encoding="utf-8")
    return str(path)
