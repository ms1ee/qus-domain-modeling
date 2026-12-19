"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import estimate_monthly_net_profit, perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import Project  # noqa: E402

# <task root>/evaluation/ (sibling of src/)
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

VOLUME_SCENARIOS = (0.70, 0.85, 1.00, 1.15, 1.30)


def _format_payback(months: float) -> str:
    if not math.isfinite(months):
        return "Never (no payback under current assumptions)"
    return f"{months:.1f}"


def _format_orders(value: float) -> str:
    if not math.isfinite(value):
        return "Not reachable (non-positive contribution)"
    return f"{value:.1f}"


def _draw_break_even_chart(project: Project, analysis: Dict) -> Path:
    """Draw revenue vs. cost lines with break-even points and save as PNG."""
    price = float(analysis["avg_item_price"])
    variable = float(analysis["variable_cost_per_order"])
    fixed = float(analysis["fixed_daily_cost"])
    orders = float(analysis["predicted_daily_orders"])
    break_even = float(analysis["break_even_daily_orders"])

    max_x = max(orders * 2.0, 10.0)
    if math.isfinite(break_even):
        max_x = max(max_x, break_even * 1.5)
    xs = [max_x * i / 100.0 for i in range(101)]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, [fixed + variable * x for x in xs], color="black", linestyle="--", label="Total cost")

    colors = {0.9: "tab:orange", 1.0: "tab:blue", 1.1: "tab:green"}
    for scale, color in colors.items():
        unit_price = price * scale
        ax.plot(xs, [unit_price * x for x in xs], color=color, label=f"Revenue (unit price x{scale:.1f})")
        if unit_price > variable:
            point = fixed / (unit_price - variable)
            if point <= max_x:
                ax.scatter([point], [fixed + variable * point], color=color, zorder=5)
                ax.annotate(f"BE {point:.0f}", (point, fixed + variable * point),
                            textcoords="offset points", xytext=(5, 8), fontsize=8, color=color)

    ax.axvline(orders, color="red", linestyle=":", label=f"Predicted orders {orders:.0f}/day")
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Amount per day")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    output = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(output, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return output


def _table(headers: List[str], rows: List[List[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines.extend("| " + " | ".join(str(cell) for cell in row) + " |" for row in rows)
    return lines


def _build_markdown(project: Project, a: Dict, chart_name: str) -> str:
    details = a.get("prediction_details", {})
    fluctuation = details.get("fluctuation", {})
    curves = fluctuation.get("curves", {})
    factors = fluctuation.get("factors", {})
    cost = a.get("cost_structure", {})
    lines: List[str] = []

    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    mix = ", ".join(f"{name} {ratio:.0%}" for name, ratio in project.categories.items())
    lines.extend(_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business circle type", project.business_circle_type],
            ["Coordinates (lon, lat)", f"{project.longitude:.5f}, {project.latitude:.5f}"],
            ["Category mix", mix],
            ["Average list price", f"{project.avg_item_price:,.2f}"],
        ],
    ))
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.extend(_table(
        ["KPI", "Value"],
        [
            ["Average daily orders", f"{a['predicted_daily_orders']:.1f}"],
            ["Customer unit price (after subsidy)", f"{a['avg_item_price']:,.2f}"],
            ["Gross profit margin", f"{a['gross_profit_margin']:.2%}"],
            ["Monthly revenue", f"{a['monthly_revenue']:,.2f}"],
            ["Net profit (monthly)", f"{a['net_profit']:,.2f}"],
            ["Net profit margin", f"{a['net_profit_margin']:.2%}"],
            ["Payback period (months)", _format_payback(a["payback_period_months"])],
        ],
    ))
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    if details:
        lines.extend(_table(
            ["Stage", "Value"],
            [
                ["Location factor (exposure)", f"{details['location_factor']:.2f}"],
                ["Exposed customers per day", f"{details['exposure']:.1f}"],
                ["Category match score", f"{details['category_match']:.2f}"],
                ["In-store conversion rate", f"{details['instore_conversion_rate']:.2%}"],
                ["In-store visitors per day", f"{details['in_store_visitors']:.1f}"],
                ["Platform subsidy rate", f"{details['subsidy_rate']:.1%}"],
                ["Price elasticity", f"{details['price_elasticity']:.2f}"],
                ["Subsidy demand multiplier", f"{details['subsidy_demand_multiplier']:.4f}"],
                ["Order conversion rate", f"{details['order_conversion_rate']:.2%}"],
            ],
        ))
        lines.append("")
    if curves:
        lines.append("Order volume fluctuation by day type:")
        lines.append("")
        lines.extend(_table(
            ["Day type", "Index", "Daily orders", "Peak hour orders (19:00)"],
            [
                [
                    period,
                    f"{factors.get(period, 1.0):.3f}",
                    f"{curves[period]['daily_orders']:.1f}",
                    f"{dict(curves[period]['hourly']).get('19:00', 0.0):.1f}",
                ]
                for period in ("weekday", "weekend", "holiday") if period in curves
            ],
        ))
        lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    fixed_rows = [[k.replace("_", " ").title(), f"{v:,.2f}"] for k, v in cost.get("fixed_monthly", {}).items()]
    fixed_rows.append(["Total fixed (monthly)", f"{a['fixed_monthly_cost']:,.2f}"])
    lines.extend(_table(["Fixed cost item", "Monthly amount"], fixed_rows))
    lines.append("")
    var_rows = [[k.replace("_", " ").title(), f"{v:,.2f}"] for k, v in cost.get("variable_monthly", {}).items()]
    lines.extend(_table(["Variable cost item", "Monthly amount"], var_rows))
    lines.append("")

    lines.append("## 5. Contribution Margin Analysis")
    lines.append("")
    lines.extend(_table(
        ["Metric", "Value"],
        [
            ["Variable cost per order", f"{a['variable_cost_per_order']:,.2f}"],
            ["Contribution per order", f"{a['contribution_per_order']:,.2f}"],
            ["Contribution margin ratio", f"{a['contribution_margin_ratio']:.2%}"],
        ],
    ))
    lines.append("")
    lines.extend(_table(
        ["Category", "Unit contribution (allocated)"],
        [[name, f"{value:,.2f}"] for name, value in a.get("category_unit_contribution", {}).items()],
    ))
    lines.append("")

    lines.append("## 6. Break-even Analysis")
    lines.append("")
    lines.append(f"- Fixed daily cost: {a['fixed_daily_cost']:,.2f}")
    lines.append(f"- Break-even daily orders: {_format_orders(a['break_even_daily_orders'])}")
    lines.append(f"- Margin of safety: {a['margin_of_safety']:.1%}")
    lines.append("")
    scenario_rows = []
    for factor in VOLUME_SCENARIOS:
        volume = a["predicted_daily_orders"] * factor
        profit = estimate_monthly_net_profit(project, volume)
        scenario_rows.append([f"{factor:.0%}", f"{volume:.1f}", f"{profit:,.2f}"])
    lines.append("Order volume scenarios:")
    lines.append("")
    lines.extend(_table(["Volume vs. forecast", "Daily orders", "Monthly net profit"], scenario_rows))
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")

    lines.append("## 7. Sensitivity Ranking")
    lines.append("")
    lines.append("Impact of a +10% change in each factor on monthly net profit:")
    lines.append("")
    lines.extend(_table(
        ["Rank", "Factor", "Impact on net profit"],
        [[str(i + 1), name, f"{impact:+.2%}"] for i, (name, impact) in enumerate(a.get("sensitivity_analysis", []))],
    ))
    lines.append("")

    lines.append("## 8. Suggestions")
    lines.append("")
    for suggestion in a.get("suggestions", []):
        lines.append(f"- {suggestion}")
    lines.append("")

    lines.append("## 9. Assumptions")
    lines.append("")
    scenario = a.get("scenario", {})
    lines.append(f"- Platform subsidy rate: {scenario.get('subsidy_rate', 0.0):.1%}; customer unit price is reduced by the subsidy.")
    lines.append(f"- Price elasticity coefficient: {scenario.get('price_elasticity', 0.0):.2f}.")
    lines.append(f"- Category influence factor: {scenario.get('category_influence', 1.0):.2f}.")
    lines.append("- Depreciation is straight-line on the initial investment; fixed costs are spread over 30 operating days.")
    lines.append("- Time series fluctuation is derived from a synthetic history consistent with the baseline orders.")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a Markdown feasibility report and break-even chart.

    Returns the path of the written .md file.
    """
    merged = dict(analysis_results)
    if "sensitivity_analysis" not in merged or "suggestions" not in merged:
        merged.update(perform_sensitivity_analysis(project, merged))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = _draw_break_even_chart(project, merged)
    markdown = _build_markdown(project, merged, chart_path.name)

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
