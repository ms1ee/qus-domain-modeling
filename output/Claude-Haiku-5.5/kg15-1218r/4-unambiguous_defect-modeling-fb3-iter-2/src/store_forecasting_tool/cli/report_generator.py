"""Feasibility report (Markdown) and break-even chart generation."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    NO_PAYBACK,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project  # noqa: E402
from ..core.validation import BENCHMARKS  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    return f"{float(value):,.2f}"


def _payback_text(months: float) -> str:
    if float(months) == NO_PAYBACK:
        return "Never (no payback under current assumptions)"
    return f"{float(months):.1f} months"


def _break_even_text(value: float) -> str:
    if float(value) == NO_PAYBACK:
        return "Not available (non-positive unit contribution)"
    return f"{float(value):.1f} orders/day"


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _draw_break_even_chart(project: Project, results: dict, path: Path) -> None:
    price = float(results["avg_item_price"])
    unit_contribution = float(results["unit_contribution"])
    fixed_daily = float(results["monthly_fixed_costs"]) / DAYS_PER_MONTH
    variable_per_order = price - unit_contribution
    predicted = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    upper = max(predicted * 2.0, 10.0)
    if break_even > 0:
        upper = max(upper, break_even * 2.0)
    orders = np.linspace(0.0, upper, 100)
    revenue = orders * price
    cost = fixed_daily + orders * variable_per_order

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(orders, revenue, label="Daily revenue", color="tab:green")
    ax.plot(orders, cost, label="Daily total cost", color="tab:red")
    if break_even > 0:
        ax.axvline(break_even, linestyle="--", color="gray",
                   label=f"Break-even ({break_even:.1f} orders/day)")
        ax.scatter([break_even], [break_even * price], color="black", zorder=5)
    ax.scatter([predicted], [predicted * price], color="tab:blue", zorder=6,
               label=f"Forecast ({predicted:.1f} orders/day)")
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Daily amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _conclusion(results: dict) -> str:
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    if net <= 0 or payback == NO_PAYBACK:
        return ("NOT FEASIBLE under current parameters: the store does not generate a positive "
                "monthly net profit. Revise the cost structure or the volume assumptions.")
    if payback > 36:
        return (f"MARGINALLY FEASIBLE: the store is profitable, but the payback period of "
                f"{payback:.1f} months exceeds 36 months.")
    return (f"FEASIBLE: the store is profitable with a payback period of {payback:.1f} months.")


def _build_markdown(project: Project, results: dict, chart_name: str) -> str:
    lines: list[str] = []
    lines.append(f"# Feasibility Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {datetime.now().isoformat(timespec='seconds')}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines.extend(_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Longitude", f"{project.longitude}"],
            ["Latitude", f"{project.latitude}"],
            ["Average item price (CNY)", _money(project.avg_item_price)],
            ["Daily passing customers", f"{float(project.daily_customers):,.0f}"],
            ["In-store conversion rate (base)", f"{float(project.conversion_rate):.2%}"],
        ],
    ))
    lines.append("")

    lines.append("## 2. Category Composition")
    lines.append("")
    lines.extend(_table(
        ["Category", "Proportion"],
        [[name, f"{share:.2%}"] for name, share in project.category_proportions().items()],
    ))
    lines.append("")

    lines.append("## 3. Key Performance Indicators")
    lines.append("")
    lines.extend(_table(
        ["KPI", "Value"],
        [
            ["Average daily orders", f"{float(results['predicted_daily_orders']):.1f}"],
            ["Customer unit price (CNY)", _money(results["avg_item_price"])],
            ["Gross profit margin", f"{float(results['gross_profit_margin']):.2%}"],
            ["Monthly net profit (CNY)", _money(results["net_profit"])],
            ["Payback period", _payback_text(results["payback_period_months"])],
            ["Break-even daily orders", _break_even_text(results["break_even_daily_orders"])],
        ],
    ))
    lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    lines.append(f"- Monthly revenue: {_money(results['monthly_revenue'])} CNY")
    lines.append(f"- Monthly variable costs: {_money(results['monthly_variable_costs'])} CNY")
    lines.append(f"- Monthly fixed costs: {_money(results['monthly_fixed_costs'])} CNY")
    lines.append(f"- Unit contribution: {_money(results['unit_contribution'])} CNY per order")
    lines.append(f"- Ingredient bulk discount applied: {float(results['ingredient_discount']):.0%}")
    lines.append(f"- Platform fee subsidy applied: {float(results['platform_fee_discount']):.0%}")
    lines.append("")
    lines.extend(_table(
        ["Fixed cost item", "Monthly amount (CNY)"],
        [[key.replace("_", " ").capitalize(), _money(value)]
         for key, value in results["fixed_cost_breakdown"].items()],
    ))
    lines.append("")
    lines.extend(_table(
        ["Category", "Unit contribution (CNY)"],
        [[name, _money(value)] for name, value in results["category_contributions"].items()],
    ))
    lines.append("")

    lines.append("## 5. Break-even Analysis")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    lines.append("Impact is the change of monthly net profit (CNY) when the factor increases by 10%.")
    lines.append("")
    sensitivity = results.get("sensitivity_analysis", [])
    lines.extend(_table(
        ["Rank", "Factor", "Impact on monthly net profit (CNY)"],
        [[rank, name, f"{float(impact):,.2f}"]
         for rank, (name, impact) in enumerate(sensitivity, start=1)],
    ))
    lines.append("")

    lines.append("## 7. Improvement Suggestions")
    lines.append("")
    for index, suggestion in enumerate(results.get("suggestions", []), start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")

    lines.append("## 8. Feasibility Conclusion")
    lines.append("")
    lines.append(_conclusion(results))
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart.

    ``analysis_results`` is the ``analyze_costs_and_profits`` dictionary, with or
    without the ``perform_sensitivity_analysis`` keys merged in. Returns the path
    of the written ``.md`` file.
    """
    if "sensitivity_analysis" in analysis_results and "suggestions" in analysis_results:
        merged = dict(analysis_results)
    else:
        merged = {**analysis_results, **perform_sensitivity_analysis(project, analysis_results)}
    merged["sensitivity_analysis"] = [
        (str(name), float(impact)) for name, impact in merged["sensitivity_analysis"]
    ]

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _draw_break_even_chart(project, merged, chart_path)

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    content = _build_markdown(project, merged, chart_path.name)
    report_path.write_text(content, encoding="utf-8")
    return str(report_path)
