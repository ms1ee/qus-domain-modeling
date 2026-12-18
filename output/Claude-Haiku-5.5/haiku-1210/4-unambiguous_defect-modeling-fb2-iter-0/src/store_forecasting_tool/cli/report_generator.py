"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import List

from ..analysis.cost_analyzer import perform_sensitivity_analysis
from ..core.project_models import Project

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _finite(value: object) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(float(value))


def _format_payback(months: float) -> str:
    if not _finite(months):
        return "Never (no payback at current volume)"
    return f"{float(months):.1f} months"


def _format_break_even(orders: float) -> str:
    if not _finite(orders):
        return "Not reachable (non-positive contribution)"
    return f"{float(orders):.1f} orders/day"


def save_break_even_chart(project: Project, analysis_results: dict) -> Path:
    """Draw revenue and cost lines against order volume and save as PNG in EVALUATION_DIR."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    variable = float(analysis_results["variable_cost_per_order"])
    fixed = float(analysis_results["daily_fixed_cost"])
    break_even = float(analysis_results["break_even_orders"])

    max_x = max(orders * 1.6, 10.0)
    if _finite(break_even):
        max_x = max(max_x, break_even * 1.5)
    steps = 100
    xs = [max_x * i / steps for i in range(steps + 1)]
    revenue = [x * price for x in xs]
    cost = [fixed + x * variable for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, color="tab:green", label="Daily revenue")
    ax.plot(xs, cost, color="tab:red", label="Daily total cost")
    ax.axvline(orders, color="tab:blue", linestyle="--", label=f"Predicted orders ({orders:.1f})")
    if _finite(break_even):
        ax.axvline(break_even, color="black", linestyle=":", label=f"Break-even ({break_even:.1f})")
        ax.scatter([break_even], [break_even * price], color="black", zorder=5)
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("CNY per day")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _build_markdown(project: Project, results: dict, chart_name: str) -> str:
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Report: {project.name}")
    add("")
    add(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    add("")

    add("## 1. Project Overview")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Location (lat, lon) | {project.latitude:.6f}, {project.longitude:.6f} |")
    add(f"| Initial investment | {project.initial_investment:,.2f} CNY |")
    add("")
    add("Category composition:")
    add("")
    for cat_name, share in project.categories.items():
        add(f"- {cat_name}: {share:.1%}")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("| --- | --- |")
    add(f"| Average daily order volume | {results['predicted_daily_orders']:.1f} orders |")
    add(f"| Customer unit price (after subsidy) | {results['avg_item_price']:.2f} CNY |")
    add(f"| Gross profit margin | {results['gross_profit_margin']:.1%} |")
    add(f"| Net profit (monthly) | {results['net_profit']:,.2f} CNY |")
    add(f"| Payback period | {_format_payback(results['payback_period_months'])} |")
    add("")

    add("## 3. Cost Structure and Contribution Margin")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| Daily revenue | {results['daily_revenue']:,.2f} CNY |")
    add(f"| Daily variable cost | {results['daily_variable_cost']:,.2f} CNY |")
    add(f"| Daily fixed cost | {results['daily_fixed_cost']:,.2f} CNY |")
    add(f"| Monthly rent | {project.monthly_rent:,.2f} CNY |")
    add(f"| Monthly labor cost | {project.monthly_labor_cost:,.2f} CNY |")
    add(f"| Monthly marketing cost | {project.monthly_marketing_cost:,.2f} CNY |")
    add(f"| Monthly equipment depreciation | {results['depreciation_monthly']:,.2f} CNY |")
    add(f"| Ingredient cost per order | {results['ingredient_cost_per_order']:.2f} CNY |")
    add(f"| Packaging cost per order | {results['packaging_cost_per_order']:.2f} CNY |")
    add(f"| Commission per order | {results['commission_per_order']:.2f} CNY |")
    add(f"| Platform fee per order | {results['platform_fee_per_order']:.2f} CNY |")
    add(f"| Contribution per order | {results['contribution_per_order']:.2f} CNY |")
    add(f"| Contribution margin ratio | {results['contribution_margin_ratio']:.1%} |")
    add(f"| Ingredient bulk discount applied | {results['ingredient_discount']:.0%} |")
    add(f"| Platform fee rebate applied | {results['platform_rebate']:.0%} |")
    add("")
    add("Category contributions:")
    add("")
    add("| Category | Share | Daily contribution (CNY) |")
    add("| --- | --- | --- |")
    for cat_name, info in results.get("category_contributions", {}).items():
        add(f"| {cat_name} | {info['share']:.1%} | {info['daily_contribution']:,.2f} |")
    add("")

    add("## 4. Break-even Analysis")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| Break-even order volume | {_format_break_even(results['break_even_orders'])} |")
    be_rev = results["break_even_revenue"]
    be_rev_text = f"{float(be_rev):,.2f} CNY/day" if _finite(be_rev) else "Not reachable"
    add(f"| Break-even daily revenue | {be_rev_text} |")
    add(f"| Margin of safety | {results['margin_of_safety']:.1%} |")
    add("")
    add("Scenario analysis:")
    add("")
    add("| Scenario | Daily orders | Daily revenue (CNY) | Daily cost (CNY) | Daily profit (CNY) |")
    add("| --- | --- | --- | --- | --- |")
    for sc in results.get("scenarios", []):
        add(
            f"| {sc['scenario']} | {sc['daily_orders']:.1f} | {sc['daily_revenue']:,.2f} | "
            f"{sc['daily_cost']:,.2f} | {sc['daily_profit']:,.2f} |"
        )
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 5. Sensitivity Ranking")
    add("")
    add("Impact is the relative change in monthly net profit for a +10% change in each factor.")
    add("")
    add("| Rank | Factor | Impact on net profit |")
    add("| --- | --- | --- |")
    for rank, (factor, impact) in enumerate(results.get("sensitivity_analysis", []), start=1):
        add(f"| {rank} | {factor} | {float(impact):+.2%} |")
    add("")

    add("## 6. Key Profitability Factors")
    add("")
    top_factors = results.get("sensitivity_analysis", [])[:3]
    if top_factors:
        for factor, impact in top_factors:
            add(f"- {factor} (impact {float(impact):+.2%})")
    else:
        add("- No sensitivity data available.")
    add("")

    add("## 7. Improvement Suggestions")
    add("")
    for index, suggestion in enumerate(results.get("suggestions", []), start=1):
        add(f"{index}. {suggestion}")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Generate a Markdown feasibility report and break-even chart.

    ``analysis_results`` is the output of ``analyze_costs_and_profits``, with or
    without the ``perform_sensitivity_analysis`` keys merged in. Returns the
    path of the written ``.md`` file as a string.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    chart_path = save_break_even_chart(project, results)
    markdown = _build_markdown(project, results, chart_path.name)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
