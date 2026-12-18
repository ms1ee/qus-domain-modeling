"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    NEVER_PAYBACK_MONTHS,
    NO_BREAK_EVEN_ORDERS,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _format_payback(months: float) -> str:
    if months >= NEVER_PAYBACK_MONTHS:
        return "Never pays back within the evaluation horizon"
    return f"{months:.1f} months"


def _draw_break_even_chart(project: Project, results: dict, path: Path) -> None:
    scenarios = results["scenarios"]
    orders = [item[0] for item in scenarios]
    profits = [item[1] for item in scenarios]

    figure, axis = plt.subplots(figsize=(8, 5))
    axis.plot(orders, profits, marker="o", color="#1f77b4", label="Monthly net profit")
    axis.axhline(0, color="grey", linestyle="--", linewidth=1)

    break_even = float(results["break_even_daily_orders"])
    if break_even < NO_BREAK_EVEN_ORDERS:
        axis.axvline(break_even, color="red", linestyle=":", label=f"Break-even ({break_even:.1f} orders/day)")

    axis.scatter(
        [float(results["predicted_daily_orders"])],
        [float(results["net_profit"])],
        color="green",
        zorder=5,
        label="Forecast",
    )
    axis.set_xlabel("Average daily orders")
    axis.set_ylabel("Monthly net profit (CNY)")
    axis.set_title(f"{project.name} break-even analysis")
    axis.grid(alpha=0.3)
    axis.legend()
    figure.tight_layout()
    figure.savefig(path, dpi=120)
    plt.close(figure)


def _verdict(results: dict) -> str:
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    if net > 0 and payback <= 36:
        return "FEASIBLE: the store is profitable and pays back its investment within 36 months."
    if net > 0:
        return "CONDITIONALLY FEASIBLE: the store is profitable, but the payback period is long."
    return "NOT FEASIBLE under current assumptions: the store is loss-making."


def _render_markdown(project: Project, results: dict, forecast: dict, chart_name: str) -> str:
    fixed = results["fixed_costs"]
    variable = results["variable_cost_per_order"]
    lines: list[str] = []
    lines.append(f"# Feasibility Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at {datetime.now():%Y-%m-%d %H:%M:%S}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| City | {project.city} |")
    lines.append(f"| Region / area | {project.area} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Location (lat, lon) | {project.latitude:.5f}, {project.longitude:.5f} |")
    lines.append(f"| List price (CNY) | {project.avg_item_price:.2f} |")
    lines.append(f"| Platform subsidy rate | {project.platform_subsidy_rate:.1%} |")
    lines.append(f"| Price elasticity | {project.price_elasticity:.2f} |")
    lines.append(f"| Category influence factor | {project.category_influence_factor:.2f} |")
    lines.append("")
    lines.append("Category composition:")
    lines.append("")
    for name, share in project.normalized_categories().items():
        lines.append(f"- {name}: {share:.1%}")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value | Unit |")
    lines.append("| --- | --- | --- |")
    lines.append(f"| Average daily orders | {results['predicted_daily_orders']:.2f} | orders/day |")
    lines.append(f"| Customer unit price (after subsidy) | {results['avg_item_price']:.2f} | CNY |")
    lines.append(f"| Gross profit margin | {results['gross_profit_margin']:.1%} | % |")
    lines.append(f"| Unit contribution | {results['unit_contribution']:.2f} | CNY/order |")
    lines.append(f"| Net profit | {results['net_profit']:,.2f} | CNY/month |")
    lines.append(f"| Annual net profit | {results['annual_net_profit']:,.2f} | CNY/year |")
    lines.append(f"| Payback period | {_format_payback(results['payback_period_months'])} | months |")
    lines.append(f"| Break-even daily orders | {results['break_even_daily_orders']:.2f} | orders/day |")
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    lines.append("| Tier | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Exposure (daily customers) | {forecast['exposure']:.2f} |")
    lines.append(f"| In-store conversion rate | {forecast['in_store_conversion_rate']:.2%} |")
    lines.append(f"| Order conversion rate | {forecast['order_conversion_rate']:.2%} |")
    lines.append("")
    lines.append("| Period | Orders per day |")
    lines.append("| --- | --- |")
    lines.append(f"| Weekday | {forecast['weekday_orders']:.2f} |")
    lines.append(f"| Weekend | {forecast['weekend_orders']:.2f} |")
    lines.append(f"| Holiday | {forecast['holiday_orders']:.2f} |")
    lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    lines.append("Fixed costs (CNY/month):")
    lines.append("")
    lines.append("| Item | Amount |")
    lines.append("| --- | --- |")
    for key, label in (
        ("rent", "Rent"),
        ("core_labor", "Core personnel salaries"),
        ("marketing", "Promotion"),
        ("depreciation", "Equipment depreciation"),
    ):
        lines.append(f"| {label} | {fixed[key]:,.2f} |")
    lines.append("")
    lines.append("Variable costs (CNY per order):")
    lines.append("")
    lines.append("| Item | Amount |")
    lines.append("| --- | --- |")
    for key, label in (
        ("ingredient", "Ingredients"),
        ("packaging", "Packaging"),
        ("commission", "Platform commission"),
        ("platform_fee", "Platform service fee"),
    ):
        lines.append(f"| {label} | {variable[key]:.2f} |")
    lines.append("")
    lines.append("Applied tiered cost rules:")
    lines.append("")
    if results["applied_tiered_rules"]:
        for rule in results["applied_tiered_rules"]:
            lines.append(f"- {rule}")
    else:
        lines.append("- None of the tiered cost thresholds is reached at the forecast volume.")
    lines.append("")

    lines.append("## 5. Break-even Analysis")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")
    lines.append("| Average daily orders | Monthly net profit (CNY) |")
    lines.append("| --- | --- |")
    for orders, profit in results["scenarios"]:
        lines.append(f"| {orders:.2f} | {profit:,.2f} |")
    lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    lines.append(f"Monthly net profit swing for a ±{10}% change in each factor:")
    lines.append("")
    lines.append("| Rank | Factor | Profit swing (CNY/month) |")
    lines.append("| --- | --- | --- |")
    for rank, (factor, swing) in enumerate(results["sensitivity_analysis"], start=1):
        lines.append(f"| {rank} | {factor} | {swing:,.2f} |")
    lines.append("")

    lines.append("## 7. Improvement Suggestions")
    lines.append("")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")

    lines.append("## 8. Conclusion")
    lines.append("")
    lines.append(_verdict(results))
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart; return the .md path.

    ``analysis_results`` is the dict from analyze_costs_and_profits, optionally
    already merged with the perform_sensitivity_analysis keys.
    """
    results = dict(analysis_results)
    if "suggestions" not in results or "sensitivity_analysis" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    forecast = predict_daily_orders(project)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    chart_name = f"{project.name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    _draw_break_even_chart(project, results, chart_path)

    content = _render_markdown(project, results, forecast, chart_name)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(content, encoding="utf-8")
    return str(report_path)
