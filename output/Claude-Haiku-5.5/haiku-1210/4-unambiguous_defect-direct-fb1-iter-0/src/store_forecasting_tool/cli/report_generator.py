"""Feasibility report generation: Markdown report and break-even chart."""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    compute_financials,
    extract_cost_params,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR: Path = Path(__file__).resolve().parents[3] / "evaluation"
CHART_POINTS = 60
OPERATING_DAYS_PER_MONTH = 30


def _money(value: float) -> str:
    if not math.isfinite(value):
        return "N/A"
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    if not math.isfinite(value):
        return "N/A"
    return f"{value:.2f}%"


def _orders(value: float) -> str:
    if not math.isfinite(value):
        return "Not reached"
    return f"{value:.1f}"


def _payback_text(value: float) -> str:
    if not math.isfinite(value):
        return "Never pays back under current assumptions"
    return f"{value:.1f} months"


def _readable(name: str) -> str:
    return name.replace("_", " ").capitalize()


def _render_break_even_chart(project: Project, results: dict, path: Path) -> None:
    params = extract_cost_params(project)
    price = float(results["avg_item_price"])
    base = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    upper = max(base * 2.0, 10.0)
    if math.isfinite(break_even):
        upper = max(upper, break_even * 1.5)

    xs = [upper * i / CHART_POINTS for i in range(CHART_POINTS + 1)]
    revenues: list[float] = []
    costs: list[float] = []
    for x in xs:
        fin = compute_financials(x, price, params)
        revenues.append(fin["monthly_revenue"])
        costs.append(fin["monthly_revenue"] - fin["net_profit"])

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenues, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, costs, label="Total monthly cost", color="tab:red")

    if math.isfinite(break_even):
        be_revenue = break_even * OPERATING_DAYS_PER_MONTH * price
        ax.axvline(break_even, linestyle="--", color="gray", label="Break-even point")
        ax.scatter([break_even], [be_revenue], color="black", zorder=5)
        ax.annotate(
            f"{break_even:.1f} orders/day",
            xy=(break_even, be_revenue),
            xytext=(10, 10),
            textcoords="offset points",
        )

    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _build_markdown(project: Project, results: dict, chart_name: str) -> str:
    lines: list[str] = []
    add = lines.append

    add(f"# Store Feasibility Report: {project.name}")
    add("")
    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Coordinates (longitude, latitude) | {project.longitude:.4f}, {project.latitude:.4f} |")
    add(f"| Daily customer flow | {project.daily_customers:,.0f} |")
    add(f"| Initial investment | {_money(project.initial_investment)} |")
    add("")

    add("## 2. Category Composition")
    add("")
    add("| Category | Share |")
    add("| --- | --- |")
    for category, share in sorted(project.categories.items(), key=lambda item: item[1], reverse=True):
        add(f"| {category} | {share * 100:.1f}% |")
    add("")

    add("## 3. Key Performance Indicators")
    add("")
    add("| Indicator | Value |")
    add("| --- | --- |")
    add(f"| Average daily orders | {results['predicted_daily_orders']:.1f} |")
    add(f"| Customer unit price | {_money(results['avg_item_price'])} |")
    add(f"| Gross profit margin | {_pct(results['gross_profit_margin'])} |")
    add(f"| Monthly revenue | {_money(results['monthly_revenue'])} |")
    add(f"| Monthly net profit | {_money(results['net_profit'])} |")
    add(f"| Payback period | {_payback_text(results['payback_period_months'])} |")
    add("")

    add("## 4. Cost Structure")
    add("")
    add("| Cost item | Type | Monthly amount |")
    add("| --- | --- | --- |")
    add(f"| Ingredients | Variable | {_money(results['monthly_ingredient_cost'])} |")
    add(f"| Packaging | Variable | {_money(results['monthly_packaging_cost'])} |")
    add(f"| Platform commission | Variable | {_money(results['monthly_commission'])} |")
    add(f"| Platform fees | Variable | {_money(results['monthly_platform_fee'])} |")
    add(f"| Rent | Fixed | {_money(results['monthly_rent'])} |")
    add(f"| Core labor | Fixed | {_money(results['monthly_labor_cost'])} |")
    add(f"| Marketing | Fixed | {_money(results['monthly_marketing_cost'])} |")
    add(f"| Equipment depreciation | Fixed | {_money(results['monthly_depreciation'])} |")
    add("")
    add(f"Unit contribution per order: {_money(results['unit_contribution'])} "
        f"(contribution margin {results['contribution_margin_ratio'] * 100:.1f}%).")
    add("")

    add("## 5. Break-even Analysis")
    add("")
    add(f"- Break-even daily orders: {_orders(results['break_even_daily_orders'])}")
    add(f"- Break-even monthly revenue: {_money(results['break_even_monthly_revenue'])}")
    add(f"- Order safety margin: {results['order_safety_margin']:.1f}%")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    add("Impact on monthly net profit of a +10% change in each factor (ranked by absolute impact).")
    add("")
    add("| Rank | Factor | Net profit impact |")
    add("| --- | --- | --- |")
    for rank, (factor, impact) in enumerate(results.get("sensitivity_analysis", []), start=1):
        add(f"| {rank} | {_readable(factor)} | {impact:+,.2f} |")
    add("")

    add("## 7. Key Factors Affecting Profitability")
    add("")
    top_factors = results.get("sensitivity_analysis", [])[:3]
    for factor, impact in top_factors:
        direction = "increases" if impact > 0 else "decreases"
        add(f"- {_readable(factor)}: a +10% change {direction} monthly net profit by "
            f"{abs(impact):,.2f}.")
    add("")

    add("## 8. Recommendations")
    add("")
    for index, suggestion in enumerate(results.get("suggestions", []), start=1):
        add(f"{index}. {suggestion}")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a Markdown feasibility report and break-even chart.

    The report and the chart are written to EVALUATION_DIR. Returns the path
    of the written .md file as a string.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_name = f"{project.name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    _render_break_even_chart(project, results, chart_path)

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    markdown = _build_markdown(project, results, chart_name)
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
