"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Dict, List, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import DAYS_PER_MONTH, perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import TASK_ROOT, Project  # noqa: E402

EVALUATION_DIR = TASK_ROOT / "evaluation"


def _chart_stem(name: str) -> str:
    return re.sub(r"[\\/]", "_", name)


def _fmt_payback(value: float) -> str:
    return f"{value:.1f}" if math.isfinite(value) else "never (no payback)"


def _fmt_num(value: float) -> str:
    return f"{value:.1f}" if math.isfinite(value) else "n/a"


def _render_break_even_chart(project: Project, results: Dict) -> Path:
    orders = float(results["predicted_daily_orders"])
    price = float(results["avg_item_price"])
    fixed = float(results["monthly_fixed_cost"])
    contribution = float(results["contribution_per_order"])
    break_even = float(results["break_even_daily_orders"])
    variable_per_order = price - contribution

    candidates = [orders * 2.0, 10.0]
    if math.isfinite(break_even):
        candidates.append(break_even * 1.5)
    max_x = max(candidates)
    xs = [max_x * i / 100.0 for i in range(101)]
    revenue_line = [x * DAYS_PER_MONTH * price for x in xs]
    cost_line = [fixed + x * DAYS_PER_MONTH * variable_per_order for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue_line, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, cost_line, label="Monthly total cost", color="tab:red")

    scenarios: List[Tuple[str, float]] = [
        ("-20% volume", orders * 0.8),
        ("Base forecast", orders),
        ("+20% volume", orders * 1.2),
    ]
    for label, x in scenarios:
        rev = x * DAYS_PER_MONTH * price
        cost = fixed + x * DAYS_PER_MONTH * variable_per_order
        ax.scatter([x], [rev], zorder=5, color="black")
        ax.annotate(
            f"{label}\nnet {rev - cost:,.0f}",
            (x, rev),
            textcoords="offset points",
            xytext=(5, 8),
            fontsize=8,
        )

    if math.isfinite(break_even):
        ax.axvline(break_even, linestyle="--", color="gray")
        ax.annotate(
            f"Break-even {break_even:.1f} orders/day",
            (break_even, 0),
            textcoords="offset points",
            xytext=(5, 10),
            fontsize=8,
            color="gray",
        )

    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend(loc="upper left")
    ax.grid(alpha=0.3)
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{_chart_stem(project.name)}_break_even_chart.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _build_markdown(project: Project, results: Dict, chart_name: str) -> str:
    orders = float(results["predicted_daily_orders"])
    be = float(results["break_even_daily_orders"])
    margin_of_safety = (orders - be) / orders if orders > 0 and math.isfinite(be) else float("nan")
    ranking = list(results.get("sensitivity_analysis", []))
    suggestions = list(results.get("suggestions", []))
    fixed = results["fixed_cost_breakdown"]
    variable = results["variable_cost_breakdown"]

    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append("## 1. Store Profile")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| City | {project.city} |")
    lines.append(f"| Region | {project.area} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Coordinates (lon, lat) | {project.longitude}, {project.latitude} |")
    lines.append(f"| Daily passing customers | {project.daily_customers:,.0f} |")
    lines.append(f"| List average item price (CNY) | {project.avg_item_price:.2f} |")
    lines.append(f"| Initial investment (CNY) | {project.initial_investment:,.0f} |")
    lines.append("")
    if project.categories:
        lines.append("Category composition:")
        lines.append("")
        lines.append("| Category | Share |")
        lines.append("| --- | --- |")
        for cname, ratio in project.categories.items():
            lines.append(f"| {cname} | {ratio:.1%} |")
        lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| Indicator | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average daily orders | {orders:.1f} |")
    lines.append(f"| Customer unit price after subsidy (CNY) | {float(results['avg_item_price']):.2f} |")
    lines.append(f"| Gross profit margin | {float(results['gross_profit_margin']):.2%} |")
    lines.append(f"| Monthly net profit (CNY) | {float(results['net_profit']):,.2f} |")
    lines.append(f"| Payback period (months) | {_fmt_payback(float(results['payback_period_months']))} |")
    lines.append(f"| Monthly revenue (CNY) | {float(results['monthly_revenue']):,.2f} |")
    lines.append("")

    lines.append("## 3. Cost Structure")
    lines.append("")
    lines.append("| Type | Cost item | Monthly amount (CNY) |")
    lines.append("| --- | --- | --- |")
    for key, value in fixed.items():
        lines.append(f"| Fixed | {key} | {float(value):,.2f} |")
    for key, value in variable.items():
        lines.append(f"| Variable | {key} | {float(value):,.2f} |")
    lines.append("")
    lines.append(
        f"Contribution per order (CNY): {float(results['contribution_per_order']):.2f}. "
        f"Bulk ingredient discount applied: {results.get('bulk_discount_applied', False)}. "
        f"Delivery fee subsidy applied: {results.get('delivery_subsidy_applied', False)}."
    )
    lines.append("")

    lines.append("## 4. Break-even Analysis")
    lines.append("")
    lines.append(f"- Break-even average daily orders: {_fmt_num(be)}")
    if math.isfinite(margin_of_safety):
        lines.append(f"- Margin of safety: {margin_of_safety:.1%}")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")

    lines.append("## 5. Sensitivity Ranking")
    lines.append("")
    lines.append("Impact on monthly net profit of a 10% change in each driver (CNY swing):")
    lines.append("")
    lines.append("| Rank | Factor | Net profit swing (CNY) |")
    lines.append("| --- | --- | --- |")
    for rank, (name, swing) in enumerate(ranking, start=1):
        lines.append(f"| {rank} | {name} | {float(swing):,.2f} |")
    lines.append("")

    lines.append("## 6. Key Factors Affecting Profitability")
    lines.append("")
    for name, swing in ranking[:3]:
        lines.append(f"- **{name}**: swing of {float(swing):,.2f} CNY per month")
    lines.append("")

    lines.append("## 7. Recommendations")
    lines.append("")
    for index, text in enumerate(suggestions, start=1):
        lines.append(f"{index}. {text}")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart to EVALUATION_DIR.

    Returns the path of the written .md file.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    chart_path = _render_break_even_chart(project, results)
    markdown = _build_markdown(project, results, chart_path.name)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{_chart_stem(project.name)}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
