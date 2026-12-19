"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    compute_monthly_metrics,
    perform_sensitivity_analysis,
)
from ..core.benchmarks import (  # noqa: E402
    DAYS_PER_MONTH,
    MAX_PAYBACK_MONTHS,
    NO_BREAK_EVEN_ORDERS,
)
from ..core.project_models import Project  # noqa: E402

# cli/report_generator.py -> parents[0]=cli, [1]=store_forecasting_tool, [2]=src, [3]=task root
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _fmt_money(value: float) -> str:
    return f"{value:,.2f}"


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def _draw_break_even_chart(project: Project, results: Dict[str, Any]) -> Path:
    """Draw revenue, total cost and net profit against daily order volume."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    daily = float(results.get("predicted_daily_orders", 0.0))
    base_metrics = compute_monthly_metrics(project, daily)
    break_even = float(base_metrics["break_even_daily_orders"])

    anchor = break_even if break_even < NO_BREAK_EVEN_ORDERS else daily
    max_orders = max(daily * 2.0, anchor * 1.5, 10.0)
    steps = 100
    xs = [max_orders * i / steps for i in range(steps + 1)]
    revenues: List[float] = []
    costs: List[float] = []
    profits: List[float] = []
    for x in xs:
        m = compute_monthly_metrics(project, x)
        revenues.append(m["monthly_revenue"])
        costs.append(m["monthly_revenue"] - m["net_profit"])
        profits.append(m["net_profit"])

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenues, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, costs, label="Monthly total cost", color="tab:orange")
    ax.plot(xs, profits, label="Monthly net profit", color="tab:green", linestyle="--")
    ax.axhline(0.0, color="grey", linewidth=0.8)
    ax.axvline(daily, color="purple", linestyle=":", label=f"Predicted orders ({daily:.0f}/day)")
    if break_even < NO_BREAK_EVEN_ORDERS:
        be_revenue = break_even * DAYS_PER_MONTH * base_metrics["unit_economics"]["price"]
        ax.scatter([break_even], [be_revenue], color="red", zorder=5,
                   label=f"Break-even ({break_even:.0f}/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="best", fontsize=8)
    fig.tight_layout()

    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _verdict(results: Dict[str, Any]) -> str:
    net = float(results.get("net_profit", 0.0))
    payback = float(results.get("payback_period_months", MAX_PAYBACK_MONTHS))
    if net > 0 and payback <= 24:
        return "Feasible: the store is profitable and pays back within 24 months."
    if net > 0:
        return "Feasible with caution: the store is profitable but payback exceeds 24 months."
    return "Not feasible under current assumptions: the store is loss-making."


def _build_markdown(project: Project, results: Dict[str, Any], chart_name: str) -> str:
    lines: List[str] = []
    payback = float(results.get("payback_period_months", MAX_PAYBACK_MONTHS))
    payback_text = (
        "Not paid back within the model horizon"
        if payback >= MAX_PAYBACK_MONTHS
        else f"{payback:.1f} months"
    )
    break_even = float(results.get("break_even_daily_orders", NO_BREAK_EVEN_ORDERS))
    break_even_text = (
        "No break-even (contribution per order is not positive)"
        if break_even >= NO_BREAK_EVEN_ORDERS
        else f"{break_even:.1f} orders/day"
    )

    lines.append(f"# Feasibility Report: {project.name}")
    lines.append("")
    lines.append("## 1. Store Profile")
    lines.extend(_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Area", project.area],
            ["Business circle type", project.business_circle_type],
            ["Longitude", f"{project.longitude:.6f}"],
            ["Latitude", f"{project.latitude:.6f}"],
        ],
    ))
    lines.append("")

    lines.append("## 2. Key Input Parameters")
    lines.extend(_table(
        ["Parameter", "Value"],
        [
            ["Average item price (list)", _fmt_money(project.avg_item_price)],
            ["Daily customer flow", f"{project.daily_customers:,.0f}"],
            ["Conversion rate", f"{project.conversion_rate:.1%}"],
            ["Platform subsidy rate", f"{project.subsidy_rate:.1%}"],
            ["Price elasticity", f"{project.price_elasticity:.2f}"],
            ["Category influence factor", f"{project.category_influence_factor:.2f}"],
            ["Ingredient cost ratio", f"{project.ingredient_cost_ratio:.1%}"],
            ["Packaging cost ratio", f"{project.packaging_cost_ratio:.1%}"],
            ["Commission rate", f"{project.commission_rate:.1%}"],
            ["Platform fee rate", f"{project.platform_fee_rate:.1%}"],
            ["Monthly rent", _fmt_money(project.monthly_rent)],
            ["Monthly labor cost", _fmt_money(project.monthly_labor_cost)],
            ["Monthly marketing cost", _fmt_money(project.monthly_marketing_cost)],
            ["Initial investment", _fmt_money(project.initial_investment)],
        ],
    ))
    lines.append("")

    lines.append("## 3. Category Composition")
    total = sum(project.categories.values()) or 1.0
    lines.extend(_table(
        ["Category", "Proportion"],
        [[k, f"{v / total:.1%}"] for k, v in project.categories.items()],
    ))
    lines.append("")
    lines.append(f"- Category match score: {float(results.get('category_match', 0.0)):.2f}")
    lines.append(f"- Location factor: {float(results.get('location_factor', 1.0)):.2f}")
    lines.append("")

    lines.append("## 4. Key Performance Indicators")
    lines.extend(_table(
        ["KPI", "Value"],
        [
            ["Average daily orders", f"{float(results.get('predicted_daily_orders', 0.0)):.1f}"],
            ["Customer unit price (after subsidy)", _fmt_money(float(results.get("avg_item_price", 0.0)))],
            ["Gross profit margin", f"{float(results.get('gross_profit_margin', 0.0)):.1%}"],
            ["Monthly net profit (CNY)", _fmt_money(float(results.get("net_profit", 0.0)))],
            ["Payback period", payback_text],
            ["Break-even daily orders", break_even_text],
        ],
    ))
    lines.append("")

    lines.append("## 5. Order Volume Fluctuation")
    periods = results.get("period_order_volumes", {})
    lines.extend(_table(
        ["Period", "Expected daily orders"],
        [
            ["Weekday", f"{float(periods.get('weekday', 0.0)):.1f}"],
            ["Weekend", f"{float(periods.get('weekend', 0.0)):.1f}"],
            ["Holiday", f"{float(periods.get('holiday', 0.0)):.1f}"],
        ],
    ))
    lines.append("")

    lines.append("## 6. Cost Structure")
    fixed = results.get("fixed_cost_breakdown", {})
    lines.extend(_table(
        ["Fixed cost item (monthly)", "Amount (CNY)"],
        [[k.capitalize(), _fmt_money(float(v))] for k, v in fixed.items()],
    ))
    lines.append("")
    per_order = results.get("cost_breakdown_per_order", {})
    lines.extend(_table(
        ["Variable item (per order)", "Amount (CNY)"],
        [[k.replace("_", " ").capitalize(), _fmt_money(float(v))] for k, v in per_order.items()],
    ))
    lines.append("")
    lines.append(f"- Contribution per order: {_fmt_money(float(results.get('contribution_per_order', 0.0)))}")
    lines.append(f"- Contribution margin: {float(results.get('contribution_margin', 0.0)):.1%}")
    lines.append("")

    lines.append("## 7. Break-even Analysis")
    lines.append(f"- Break-even point: {break_even_text}")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")

    lines.append("## 8. Sensitivity Ranking")
    lines.append("Impact = percentage change in monthly net profit per 1% change in the factor.")
    lines.append("")
    sensitivity = results.get("sensitivity_analysis", [])
    lines.extend(_table(
        ["Rank", "Factor", "Impact on net profit"],
        [[str(i + 1), name, f"{float(value):+.3f}"] for i, (name, value) in enumerate(sensitivity)],
    ))
    lines.append("")

    lines.append("## 9. Suggestions")
    for i, text in enumerate(results.get("suggestions", []), start=1):
        lines.append(f"{i}. {text}")
    lines.append("")

    lines.append("## 10. Conclusion")
    lines.append(_verdict(results))
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a Markdown feasibility report and break-even chart.

    analysis_results may be the analyze_costs_and_profits dict, with or without
    the perform_sensitivity_analysis keys merged in.
    Returns the path of the written .md file.
    """
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = _draw_break_even_chart(project, results)
    markdown = _build_markdown(project, results, chart_path.name)

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
