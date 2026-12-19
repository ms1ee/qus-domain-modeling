"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import format_metric, get_cost_breakdown, perform_sensitivity_analysis  # noqa: E402
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
DAYS_PER_MONTH = 30


def _money(value: float) -> str:
    if value is None or math.isnan(value):
        return "N/A"
    if math.isinf(value):
        return "not reached"
    return f"{value:,.2f}"


def _create_break_even_chart(project: Project, breakdown: Dict, path: Path) -> Path:
    fixed = breakdown["fixed_monthly_cost"]
    unit_var = breakdown["unit_variable_cost"]
    price = breakdown["unit_price"]
    daily = breakdown["daily_orders"]
    break_even = breakdown["break_even_daily_orders"]
    finite_be = not math.isinf(break_even)

    max_x = max(daily * 2.0, break_even * 2.0 if finite_be else 0.0, 20.0)
    xs = [max_x * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + x * DAYS_PER_MONTH * unit_var for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, color="tab:green", label="Revenue")
    ax.plot(xs, cost, color="tab:red", label="Total cost")
    if finite_be:
        ax.axvline(break_even, linestyle="--", color="gray")
        ax.scatter([break_even], [break_even * DAYS_PER_MONTH * price], color="black", zorder=5,
                   label=f"Break-even: {break_even:.1f} orders/day")
    ax.axvline(daily, linestyle=":", color="tab:blue", label=f"Forecast: {daily:.1f} orders/day")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a feasibility report in Markdown and the break-even chart; return the report path."""
    merged = dict(analysis_results)
    if "sensitivity_analysis" not in merged or "suggestions" not in merged:
        merged.update(perform_sensitivity_analysis(project, merged))

    prediction = predict_daily_orders(project)
    daily = float(merged["predicted_daily_orders"])
    price = float(merged["avg_item_price"])
    breakdown = get_cost_breakdown(project, daily, price)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _create_break_even_chart(project, breakdown, chart_path)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    payback = merged["payback_period_months"]
    sensitivity: List = merged["sensitivity_analysis"]
    suggestions: List[str] = merged["suggestions"]
    be = breakdown["break_even_daily_orders"]
    safety = (daily - be) / daily if daily > 0 and not math.isinf(be) else float("nan")
    periods = prediction["period_orders"]

    lines: List[str] = []
    lines.append(f"# Feasibility Report: {project.name}")
    lines.append("")
    lines.append("## 1. Project Overview")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| City | {project.city or 'N/A'} |")
    lines.append(f"| Region | {project.area or 'N/A'} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Coordinates (lon, lat) | {project.longitude:.4f}, {project.latitude:.4f} |")
    lines.append(f"| Initial investment | {_money(project.initial_investment)} |")
    lines.append("")
    lines.append("### Category composition")
    lines.append("")
    if project.categories:
        lines.append("| Category | Share |")
        lines.append("| --- | --- |")
        for name, ratio in project.categories.items():
            lines.append(f"| {name} | {ratio:.1%} |")
    else:
        lines.append("No category composition supplied.")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average daily orders | {daily:,.1f} |")
    lines.append(f"| Customer unit price (after subsidy) | {_money(price)} |")
    lines.append(f"| Gross profit margin | {format_metric(merged['gross_profit_margin'], 'pct')} |")
    lines.append(f"| Monthly net profit | {_money(merged['net_profit'])} |")
    lines.append(f"| Net profit margin | {format_metric(breakdown['net_profit_margin'], 'pct')} |")
    lines.append(f"| Payback period | {format_metric(payback, 'months')} |")
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    lines.append("Conversion chain: exposure -> in-store conversion -> order conversion.")
    lines.append("")
    lines.append("| Stage | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Location factor | {prediction['location_factor']:.2f} |")
    lines.append(f"| Exposed customers per day | {prediction['exposure_customers']:,.1f} |")
    lines.append(f"| Category match factor | {prediction['category_match']:.3f} |")
    lines.append(f"| In-store conversion rate | {prediction['in_store_conversion']:.1%} |")
    lines.append(f"| Order conversion rate | {prediction['order_conversion']:.1%} |")
    lines.append(f"| Platform subsidy rate | {prediction['platform_subsidy_rate']:.1%} |")
    lines.append(f"| Price elasticity | {prediction['price_elasticity']:.2f} |")
    lines.append("")
    lines.append("| Period | Average daily orders |")
    lines.append("| --- | --- |")
    lines.append(f"| Weekday | {periods['weekday']:,.1f} |")
    lines.append(f"| Weekend | {periods['weekend']:,.1f} |")
    lines.append(f"| Holiday | {periods['holiday']:,.1f} |")
    lines.append("")
    lines.append("| Day | Orders |")
    lines.append("| --- | --- |")
    for day, value in prediction["weekly_curve"].items():
        lines.append(f"| {day} | {value:,.1f} |")
    lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    lines.append("| Item | Type | Monthly amount |")
    lines.append("| --- | --- | --- |")
    cost_rows = [
        ("Ingredients", "Variable", breakdown["ingredient_cost"]),
        ("Packaging", "Variable", breakdown["packaging_cost"]),
        ("Commission", "Variable", breakdown["commission_cost"]),
        ("Platform fee", "Variable", breakdown["platform_fee_cost"]),
        ("Rent", "Fixed", breakdown["rent"]),
        ("Core labor", "Fixed", breakdown["labor"]),
        ("Marketing and promotion", "Fixed", breakdown["marketing"]),
        ("Equipment depreciation", "Fixed", breakdown["depreciation"]),
    ]
    for item, kind, amount in cost_rows:
        lines.append(f"| {item} | {kind} | {_money(amount)} |")
    lines.append("")
    lines.append(f"- Monthly revenue: {_money(breakdown['monthly_revenue'])}")
    lines.append(f"- Unit contribution per order: {_money(breakdown['contribution_per_order'])}")
    lines.append(f"- Ingredient tier discount applied: {breakdown['ingredient_discount']:.0%}")
    lines.append(f"- Platform fee reduction applied: {breakdown['platform_fee_reduction']:.0%}")
    lines.append("")
    if breakdown["category_monthly_contribution"]:
        lines.append("### Contribution by category")
        lines.append("")
        lines.append("| Category | Monthly contribution |")
        lines.append("| --- | --- |")
        for name, value in breakdown["category_monthly_contribution"].items():
            lines.append(f"| {name} | {_money(value)} |")
        lines.append("")

    lines.append("## 5. Break-even Analysis")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_path.name})")
    lines.append("")
    lines.append(f"- Break-even average daily orders: {format_metric(be, 'pct').replace('%', '') if False else _money(be)}")
    lines.append(f"- Forecast average daily orders: {daily:,.1f}")
    if math.isnan(safety):
        lines.append("- Margin of safety: N/A")
    else:
        lines.append(f"- Margin of safety: {safety:.1%}")
    lines.append("")

    lines.append("## 6. Sensitivity Ranking and Key Factors")
    lines.append("")
    lines.append("Impact on monthly net profit of a +10% change in each driver:")
    lines.append("")
    lines.append("| Rank | Factor | Impact on net profit |")
    lines.append("| --- | --- | --- |")
    for rank, (factor, impact) in enumerate(sensitivity, start=1):
        lines.append(f"| {rank} | {factor} | {impact:+,.2f} |")
    lines.append("")
    top = sensitivity[:3]
    if top:
        lines.append("Key factors affecting profitability: " + ", ".join(name for name, _ in top) + ".")
        lines.append("")

    lines.append("## 7. Suggestions")
    lines.append("")
    for index, text in enumerate(suggestions, start=1):
        lines.append(f"{index}. {text}")
    lines.append("")

    md_path.write_text("\n".join(lines), encoding="utf-8")
    return str(md_path)
