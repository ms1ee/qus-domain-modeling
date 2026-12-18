"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    BREAK_EVEN_CAP_ORDERS,
    build_params,
    compute_financials,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.paths import EVALUATION_DIR  # noqa: E402
from ..core.project_models import Project  # noqa: E402

__all__ = ["EVALUATION_DIR", "generate_md_report", "save_break_even_chart"]


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _table(headers: list[str], rows: list[list[object]]) -> list[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    lines.append("")
    return lines


def save_break_even_chart(project: Project, analysis_results: dict) -> Path:
    """Plot revenue and total cost against daily order volume and mark the break-even point."""
    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    breakeven = float(analysis_results["break_even_daily_orders"])
    feasible = bool(analysis_results["break_even_feasible"])

    x_max = max(orders * 2.0, breakeven * 1.5 if feasible else 0.0, 20.0)
    xs = [x_max * i / 100.0 for i in range(101)]
    revenues: list[float] = []
    total_costs: list[float] = []
    for x in xs:
        fin = compute_financials(build_params(project, x, price))
        revenues.append(fin["monthly_revenue"])
        total_costs.append(fin["monthly_revenue"] - fin["net_profit"])

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenues, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, total_costs, label="Monthly total cost", color="tab:red")
    if feasible and breakeven < BREAK_EVEN_CAP_ORDERS:
        fin_be = compute_financials(build_params(project, breakeven, price))
        ax.axvline(breakeven, linestyle="--", color="gray", label=f"Break-even ({breakeven:.1f} orders/day)")
        ax.scatter([breakeven], [fin_be["monthly_revenue"]], color="black", zorder=5)
    ax.axvline(orders, linestyle=":", color="green", label=f"Predicted ({orders:.1f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"{project.name} Break-even Analysis")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and the break-even chart.

    ``analysis_results`` is the ``analyze_costs_and_profits`` dict, with or
    without the ``perform_sensitivity_analysis`` keys merged in.
    Returns the path of the written ``.md`` file as a string.
    """
    merged = dict(analysis_results)
    if "sensitivity_analysis" not in merged or "suggestions" not in merged:
        merged.update(perform_sensitivity_analysis(project, merged))
    prediction = merged.get("prediction") or predict_daily_orders(project)

    chart_path = save_break_even_chart(project, merged)
    chart_name = chart_path.name

    categories = project.normalized_categories()
    rev = merged["monthly_revenue"]
    fixed_break = merged["fixed_cost_breakdown"]
    var_break = merged["variable_cost_breakdown"]

    lines: list[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines += _table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Coordinates (longitude, latitude)", f"{project.longitude:.6f}, {project.latitude:.6f}"],
            ["Initial investment", _money(project.initial_investment)],
        ],
    )

    lines.append("## 2. Category Composition")
    lines.append("")
    lines += _table(
        ["Category", "Share"],
        [[name, f"{share:.1%}"] for name, share in categories.items()] or [["(none)", "-"]],
    )

    lines.append("## 3. Key Performance Indicators")
    lines.append("")
    payback_text = (
        f"{merged['payback_period_months']:.1f}"
        if merged["payback_within_horizon"]
        else f"Not reached (capped at {merged['payback_period_months']:.0f})"
    )
    be_text = (
        f"{merged['break_even_daily_orders']:.1f}"
        if merged["break_even_feasible"]
        else "Not achievable at current unit economics"
    )
    lines += _table(
        ["KPI", "Value"],
        [
            ["Average daily orders", f"{merged['predicted_daily_orders']:.1f}"],
            ["Customer unit price (after subsidy)", _money(merged["avg_item_price"])],
            ["List price", _money(merged["list_price"])],
            ["Monthly revenue", _money(rev)],
            ["Gross profit margin", f"{merged['gross_profit_margin']:.1%}"],
            ["Monthly net profit", _money(merged["net_profit"])],
            ["Annual net profit", _money(merged["annual_net_profit"])],
            ["Net margin", f"{merged['net_margin']:.1%}"],
            ["Payback period (months)", payback_text],
        ],
    )

    lines.append("## 4. Order Volume Forecast")
    lines.append("")
    lines.append(
        "Three-tier conversion chain: exposure (location) -> in-store conversion (category match) "
        "-> order conversion (price sensitivity and subsidy elasticity)."
    )
    lines.append("")
    lines += _table(
        ["Stage", "Value"],
        [
            ["Exposure (customers x location factor)", f"{prediction['exposure']:.1f}"],
            ["Location factor", f"{prediction['location_factor']:.2f}"],
            ["Category diversity index", f"{prediction['category_diversity']:.2f}"],
            ["In-store conversion rate", f"{prediction['in_store_conversion']:.1%}"],
            ["Price factor", f"{prediction['price_factor']:.3f}"],
            ["Platform subsidy rate", f"{prediction['subsidy_rate']:.1%}"],
            ["Price elasticity coefficient", f"{prediction['price_elasticity']:.2f}"],
            ["Subsidy demand uplift", f"{prediction['subsidy_uplift']:.3f}"],
            ["Order conversion rate", f"{prediction['order_conversion']:.1%}"],
            ["Base daily orders", f"{prediction['base_daily_orders']:.1f}"],
            ["Category influence factor", f"{prediction['category_influence_factor']:.2f}"],
            ["Predicted average daily orders", f"{prediction['predicted_daily_orders']:.1f}"],
        ],
    )
    lines.append("### Daily Fluctuation Curve (orders per day)")
    lines.append("")
    lines += _table(
        ["Period", "Orders per day"],
        [
            ["Weekday", f"{prediction['weekday_orders']:.1f}"],
            ["Weekend", f"{prediction['weekend_orders']:.1f}"],
            ["Holiday", f"{prediction['holiday_orders']:.1f}"],
        ],
    )

    lines.append("## 5. Cost Structure")
    lines.append("")
    cost_rows: list[list[object]] = []
    for name, value in fixed_break.items():
        cost_rows.append([f"Fixed: {name}", _money(value)])
    cost_rows.append(["Total fixed costs", _money(merged["fixed_costs_monthly"])])
    for name, value in var_break.items():
        cost_rows.append([f"Variable: {name}", _money(value)])
    cost_rows.append(["Total variable costs", _money(merged["variable_costs_monthly"])])
    cost_rows.append(["Delivery subsidy rebate (tiered)", _money(merged["rebate_monthly"])])
    lines += _table(["Cost item (monthly)", "Amount"], cost_rows)
    lines += _table(
        ["Unit economics", "Value"],
        [
            ["Variable cost ratio", f"{merged['variable_cost_ratio']:.1%}"],
            ["Contribution per order", _money(merged["contribution_per_order"])],
        ],
    )

    lines.append("## 6. Break-even Analysis")
    lines.append("")
    lines.append(f"- Break-even average daily orders: {be_text}")
    lines.append(f"- Margin of safety above break-even: {merged['margin_of_safety']:.1%}")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")

    lines.append("## 7. Sensitivity Ranking and Key Profit Factors")
    lines.append("")
    lines.append(
        "Elasticity = % change in monthly net profit per 1% change in the factor "
        "(factors are perturbed by +/-10%)."
    )
    lines.append("")
    sensitivity = merged.get("sensitivity_analysis", [])
    lines += _table(
        ["Rank", "Factor", "Elasticity", "Direction"],
        [
            [rank, name, f"{value:+.4f}", "Positive" if value > 0 else ("Negative" if value < 0 else "Neutral")]
            for rank, (name, value) in enumerate(sensitivity, start=1)
        ]
        or [["-", "(none)", "-", "-"]],
    )

    lines.append("## 8. Optimization Suggestions")
    lines.append("")
    for index, text in enumerate(merged.get("suggestions", []), start=1):
        lines.append(f"{index}. {text}")
    lines.append("")

    lines.append("---")
    lines.append("Generated by the Satellite Store Business Planning and Forecasting System.")
    lines.append("")

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
