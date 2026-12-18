"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    NEVER_PAYBACK_MONTHS,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _payback_text(months: float) -> str:
    if months >= NEVER_PAYBACK_MONTHS:
        return "Never (does not pay back)"
    return f"{months:.1f} months"


def _break_even_text(orders: float) -> str:
    if not math.isfinite(orders):
        return "Not reachable"
    return f"{orders:.1f} orders/day"


def _generate_break_even_chart(project: Project, analysis_results: Dict[str, Any]) -> Path:
    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    fixed = float(analysis_results["monthly_fixed_costs"])
    contribution = float(analysis_results["contribution_per_order"])
    break_even = float(analysis_results["break_even_daily_orders"])

    variable_per_order = price - contribution
    anchor = orders * 2 if orders > 0 else 10.0
    if math.isfinite(break_even):
        anchor = max(anchor, break_even * 1.3)
    upper = max(anchor, 10.0)

    xs = [upper * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + x * DAYS_PER_MONTH * variable_per_order for x in xs]

    fig, ax = plt.subplots(figsize=(9, 6))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, cost, label="Monthly total cost", color="tab:orange")

    if math.isfinite(break_even):
        ax.axvline(break_even, linestyle="--", color="red", alpha=0.7)
        ax.scatter([break_even], [break_even * DAYS_PER_MONTH * price], color="red", zorder=5)
        ax.annotate(
            f"Break-even: {break_even:.1f}",
            (break_even, break_even * DAYS_PER_MONTH * price),
            textcoords="offset points",
            xytext=(10, -20),
        )

    scenarios = [("-20% volume", 0.8), ("Base forecast", 1.0), ("+20% volume", 1.2)]
    for label, factor in scenarios:
        x = orders * factor
        y = x * DAYS_PER_MONTH * price
        ax.scatter([x], [y], color="green", zorder=5)
        ax.annotate(label, (x, y), textcoords="offset points", xytext=(5, 8))

    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Amount per month")
    ax.set_title(f"Break-even analysis - {project.name}")
    ax.legend(loc="upper left")
    ax.grid(True, alpha=0.3)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return chart_path


def _build_markdown(project: Project, results: Dict[str, Any], chart_name: str) -> str:
    lines: List[str] = []
    add = lines.append

    add(f"# Store Feasibility Report: {project.name}")
    add("")
    add("## 1. Location Profile")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business circle type | {project.business_circle_type} |")
    add(f"| Longitude / Latitude | {project.longitude:.6f} / {project.latitude:.6f} |")
    add("")

    add("## 2. Category Composition")
    add("")
    add("| Category | Share |")
    add("| --- | --- |")
    total = sum(max(v, 0.0) for v in project.categories.values()) or 1.0
    for name, share in project.categories.items():
        add(f"| {name} | {max(share, 0.0) / total:.1%} |")
    add("")

    add("## 3. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("| --- | --- |")
    add(f"| Average daily orders | {results['predicted_daily_orders']:.1f} |")
    add(f"| Customer unit price (after subsidy) | {_money(results['avg_item_price'])} |")
    add(f"| Gross profit margin | {results['gross_profit_margin']:.1%} |")
    add(f"| Monthly net profit | {_money(results['net_profit'])} |")
    add(f"| Payback period | {_payback_text(results['payback_period_months'])} |")
    add("")

    add("## 4. Cost Structure")
    add("")
    add("### Fixed costs (monthly)")
    add("")
    add("| Item | Amount |")
    add("| --- | --- |")
    for item, amount in results["cost_structure"]["fixed"].items():
        add(f"| {item} | {_money(amount)} |")
    add("")
    add("### Variable costs (monthly)")
    add("")
    add("| Item | Amount |")
    add("| --- | --- |")
    for item, amount in results["cost_structure"]["variable"].items():
        add(f"| {item} | {_money(amount)} |")
    add("")

    add("## 5. Break-even Analysis")
    add("")
    add(f"- Break-even volume: {_break_even_text(results['break_even_daily_orders'])}")
    add(f"- Contribution per order: {_money(results['contribution_per_order'])}")
    add(f"- Monthly fixed costs: {_money(results['monthly_fixed_costs'])}")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 6. Category Contribution")
    add("")
    add("| Category | Share | Unit price | Unit contribution |")
    add("| --- | --- | --- | --- |")
    for name, info in results.get("category_contributions", {}).items():
        add(
            f"| {name} | {info['share']:.1%} | {_money(info['unit_price'])} | "
            f"{_money(info['unit_contribution'])} |"
        )
    add("")

    add("## 7. Sensitivity Ranking")
    add("")
    add("Net profit change for a +10% change in each factor (ranked by absolute impact).")
    add("")
    add("| Rank | Factor | Net profit change |")
    add("| --- | --- | --- |")
    for rank, (factor, value) in enumerate(results.get("sensitivity_analysis", []), start=1):
        add(f"| {rank} | {factor} | {value:+.2%} |")
    add("")

    add("## 8. Suggestions")
    add("")
    for suggestion in results.get("suggestions", []):
        add(f"- {suggestion}")
    add("")

    add("## 9. Assumptions")
    add("")
    add(f"- Subsidy rate: {project.subsidy_rate:.1%}; price elasticity: {project.price_elasticity}")
    add(f"- Category influence factor: {project.category_influence_factor}")
    add(f"- Depreciation over 36 months; {DAYS_PER_MONTH} operating days per month")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write a Markdown feasibility report and break-even chart; return the report path."""
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        sensitivity = perform_sensitivity_analysis(project, analysis_results)
        for key, value in sensitivity.items():
            results.setdefault(key, value)

    chart_path = _generate_break_even_chart(project, results)
    markdown = _build_markdown(project, results, chart_path.name)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
