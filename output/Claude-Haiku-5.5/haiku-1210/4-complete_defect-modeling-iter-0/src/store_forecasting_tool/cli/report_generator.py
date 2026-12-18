"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    LABOR_SHARE_BENCHMARK,
    RENT_SHARE_BENCHMARK,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

SCENARIO_FACTORS = (0.7, 1.0, 1.3)


def draw_break_even_chart(project: Project, results: dict, chart_path: Path) -> Path:
    """Draw revenue vs. total cost lines with break-even and scenario markers."""
    price = float(results["avg_item_price"])
    unit_contribution = float(results["unit_contribution"])
    fixed_monthly = float(results["fixed_monthly_cost"])
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    max_orders = max(orders * 2.0, break_even * 1.5 if break_even > 0 else 0.0, 100.0)
    xs = [max_orders * i / 100.0 for i in range(101)]
    revenue = [price * x * DAYS_PER_MONTH for x in xs]
    total_cost = [fixed_monthly + (price - unit_contribution) * x * DAYS_PER_MONTH for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue")
    ax.plot(xs, total_cost, label="Monthly total cost")
    for factor in SCENARIO_FACTORS:
        scenario_orders = orders * factor
        scenario_revenue = price * scenario_orders * DAYS_PER_MONTH
        ax.scatter([scenario_orders], [scenario_revenue], zorder=5)
        ax.annotate(
            f"{factor:.0%} scenario",
            (scenario_orders, scenario_revenue),
            textcoords="offset points",
            xytext=(5, 8),
            fontsize=8,
        )
    if break_even > 0:
        ax.axvline(break_even, linestyle="--", color="gray", label=f"Break-even {break_even:.1f} orders/day")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis - {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _fmt_payback(months: float) -> str:
    if months < 0:
        return "Not recovered (net profit <= 0)"
    return f"{months:.2f} months"


def _share(amount: float, revenue: float) -> str:
    return f"{amount / revenue:.1%}" if revenue > 0 else "n/a"


def _build_markdown(project: Project, results: dict, chart_name: str) -> str:
    lines = []
    add = lines.append
    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}")
    add("")
    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business circle type | {project.business_circle_type} |")
    add(f"| Coordinates (lat, lon) | {project.latitude}, {project.longitude} |")
    add(f"| Daily passing customers | {project.daily_customers:,.0f} |")
    add(f"| Platform subsidy rate | {project.subsidy_rate:.1%} |")
    add(f"| Price elasticity coefficient | {project.price_elasticity} |")
    add(f"| Category influence factor | {project.category_influence} |")
    add("")
    add("### Category composition")
    add("")
    add("| Category | Proportion |")
    add("| --- | --- |")
    for cat_name, proportion in project.categories.items():
        add(f"| {cat_name} | {proportion:.1%} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("| --- | --- |")
    add(f"| Average daily order volume | {results['predicted_daily_orders']:.2f} |")
    add(f"| Customer unit price | {results['avg_item_price']:.2f} |")
    add(f"| Gross profit margin | {results['gross_profit_margin']:.2%} |")
    add(f"| Monthly net profit | {results['net_profit']:,.2f} |")
    add(f"| Payback period | {_fmt_payback(results['payback_period_months'])} |")
    add("")

    add("## 3. Cost Structure")
    add("")
    add("| Cost item | Behavior | Monthly amount | Share of revenue |")
    add("| --- | --- | --- | --- |")
    revenue = results["monthly_revenue"]
    for item, info in results.get("cost_breakdown", {}).items():
        amount = info["monthly_amount"]
        add(f"| {item.replace('_', ' ').capitalize()} | {info['behavior']} | {amount:,.2f} | {_share(amount, revenue)} |")
    add("")
    add(f"- Monthly revenue: {revenue:,.2f}")
    add(f"- Unit contribution per order: {results['unit_contribution']:.2f} ({results['contribution_margin_ratio']:.2%} of price)")
    add(f"- Fixed monthly cost: {results['fixed_monthly_cost']:,.2f}")
    add(f"- Ingredient bulk discount applied: {results['ingredient_discount_rate']:.1%}")
    add(f"- Delivery subsidy rebate applied: {results['delivery_rebate_rate']:.1%}")
    add("")

    add("## 4. Break-even Analysis")
    add("")
    be = results["break_even_daily_orders"]
    if be > 0:
        add(f"Break-even volume: **{be:.2f} orders/day** against a forecast of {results['predicted_daily_orders']:.2f} orders/day.")
    else:
        add("Break-even volume is not reachable with the current unit contribution.")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 5. Sensitivity Ranking")
    add("")
    add("Impact on monthly net profit of a +/-10% change in each factor (ranked by absolute swing).")
    add("")
    add("| Rank | Factor | Net profit swing |")
    add("| --- | --- | --- |")
    for rank, (factor, swing) in enumerate(results.get("sensitivity_analysis", []), start=1):
        add(f"| {rank} | {factor} | {swing:,.2f} |")
    add("")

    add("## 6. Benchmark and Consistency Checks")
    add("")
    warnings = project.consistency_warnings()
    if warnings:
        for warning in warnings:
            add(f"- {warning}")
    else:
        add("- All critical metrics are within industry benchmarks.")
    add("")

    add("## 7. Suggestions")
    add("")
    for suggestion in results.get("suggestions", []):
        add(f"- {suggestion}")
    add("")

    add("## 8. Conclusion")
    add("")
    if results["net_profit"] > 0 and results["predicted_daily_orders"] >= max(be, 0):
        verdict = "The store is feasible under the current assumptions."
    elif results["net_profit"] > 0:
        verdict = "The store is profitable but volume is below the break-even reference; monitor closely."
    else:
        verdict = "The store is not feasible under the current assumptions; revise parameters before investing."
    add(verdict)
    add("")
    return "\n".join(lines)


def generate_md_report(project, analysis_results) -> str:
    """Write the feasibility Markdown report and break-even chart; return the .md file path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    draw_break_even_chart(project, results, chart_path)

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    content = _build_markdown(project, results, chart_path.name)
    md_path.write_text(content, encoding="utf-8")
    return str(md_path)
