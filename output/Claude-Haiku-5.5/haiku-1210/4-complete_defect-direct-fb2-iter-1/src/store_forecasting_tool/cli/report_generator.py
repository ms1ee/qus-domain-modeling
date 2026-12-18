"""Feasibility report (Markdown) and break-even chart generation."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import quote

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.assumptions import get_assumptions  # noqa: E402
from ..analysis.cost_analyzer import (  # noqa: E402
    NEVER_BREAK_EVEN_ORDERS,
    NEVER_PAYBACK_MONTHS,
    monthly_breakdown,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _safe_stem(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", str(name).strip()).strip("_")
    return cleaned or "project"


def _money(value: float) -> str:
    return f"{value:,.2f} CNY"


def _payback_text(months: float) -> str:
    if months >= NEVER_PAYBACK_MONTHS:
        return "Not achieved within the model horizon"
    return f"{months:.1f} months"


def _break_even_text(orders: float) -> str:
    if orders >= NEVER_BREAK_EVEN_ORDERS:
        return "Not reachable"
    return f"{orders:.1f} orders/day"


def _draw_break_even_chart(project: Project, results: dict, path: Path) -> None:
    unit_price = float(results["avg_item_price"])
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    x_max = max(orders * 2.0, 100.0)
    if break_even < NEVER_BREAK_EVEN_ORDERS:
        x_max = max(x_max, break_even * 1.5)
    steps = 100
    xs = [x_max * i / steps for i in range(steps + 1)]

    revenue, total_cost, fixed_cost = [], [], []
    for x in xs:
        breakdown = monthly_breakdown(project, x, unit_price)
        revenue.append(breakdown["revenue"])
        total_cost.append(breakdown["total_costs"])
        fixed_cost.append(breakdown["fixed_costs"])

    current_revenue = monthly_breakdown(project, orders, unit_price)["revenue"]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue")
    ax.plot(xs, total_cost, label="Total monthly cost")
    ax.plot(xs, fixed_cost, linestyle="--", label="Fixed cost")
    ax.scatter([orders], [current_revenue], color="red", zorder=5, label="Current forecast")
    if break_even < NEVER_BREAK_EVEN_ORDERS:
        ax.axvline(break_even, color="green", linestyle=":", label=f"Break-even ~{break_even:.1f}/day")
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("CNY per month")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _build_markdown(project: Project, results: dict, prediction: dict, chart_name: str) -> str:
    assumptions = get_assumptions()
    orders = float(results["predicted_daily_orders"])
    unit_price = float(results["avg_item_price"])
    breakdown = monthly_breakdown(project, orders, unit_price)
    lines: list[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("## 1. Basic Information")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city or '-'} |")
    add(f"| Region | {project.area or '-'} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Longitude / Latitude | {project.longitude}, {project.latitude} |")
    add(f"| Initial investment | {_money(project.initial_investment)} |")
    add("")
    add("## 2. Key Performance Indicators")
    add("")
    add(f"- Average daily orders: **{orders:.1f}**")
    add(f"- Customer unit price (after subsidy): **{_money(unit_price)}**")
    add(f"- List price: {_money(float(project.avg_item_price))}")
    add(f"- Gross profit margin: **{float(results['gross_profit_margin']):.1%}**")
    add(f"- Monthly net profit: **{_money(float(results['net_profit']))}**")
    add(f"- Payback period: **{_payback_text(float(results['payback_period_months']))}**")
    add(f"- Break-even daily orders: **{_break_even_text(float(results['break_even_daily_orders']))}**")
    add("")
    add("## 3. Monthly Cost Structure")
    add("")
    add("| Item | Monthly amount (CNY) |")
    add("| --- | ---: |")
    add(f"| Revenue | {breakdown['revenue']:,.2f} |")
    add(f"| Ingredients and packaging | {breakdown['ingredient_packaging_cost']:,.2f} |")
    add(f"| Commission and platform fees | {breakdown['commission_platform_cost']:,.2f} |")
    add(f"| Rent | {breakdown['rent']:,.2f} |")
    add(f"| Core labor | {breakdown['labor']:,.2f} |")
    add(f"| Marketing | {breakdown['marketing']:,.2f} |")
    add(f"| Equipment depreciation | {breakdown['depreciation']:,.2f} |")
    add(f"| Net profit | {breakdown['net_profit']:,.2f} |")
    add("")
    add(f"Unit contribution per order: {_money(breakdown['unit_contribution'])}")
    add("")
    add("## 4. Order Volume Fluctuation")
    add("")
    add("| Period | Daily orders |")
    add("| --- | ---: |")
    curves = prediction["period_order_curves"]
    add(f"| Weekday | {curves['weekday']:.1f} |")
    add(f"| Weekend | {curves['weekend']:.1f} |")
    add(f"| Holiday | {curves['holiday']:.1f} |")
    add("")
    add("## 5. Break-even Analysis")
    add("")
    add(f"![Break-even chart]({quote(chart_name)})")
    add("")
    add("## 6. Sensitivity Ranking")
    add("")
    add("Net profit swing for a +/-10% change in each factor:")
    add("")
    add("| Rank | Factor | Net profit swing (CNY/month) |")
    add("| ---: | --- | ---: |")
    for rank, (factor, value) in enumerate(results.get("sensitivity_analysis", []), start=1):
        add(f"| {rank} | {factor} | {float(value):,.2f} |")
    add("")
    add("## 7. Suggestions")
    add("")
    for suggestion in results.get("suggestions", []):
        add(f"- {suggestion}")
    add("")
    add("## 8. Forecast Assumptions")
    add("")
    add(f"- Platform subsidy rate: {assumptions.subsidy_rate:.1%}")
    add(f"- Price elasticity coefficient: {assumptions.price_elasticity}")
    add(f"- Category influence factor: {assumptions.category_influence}")
    add(f"- Seasonal strength (STL): {prediction['seasonal_strength']:.2f}")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a Markdown feasibility report and break-even chart to EVALUATION_DIR.

    Returns:
        Path (string) of the written .md file.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_name = f"{project.name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    _draw_break_even_chart(project, results, chart_path)

    markdown = _build_markdown(project, results, prediction, chart_name)
    md_path = EVALUATION_DIR / f"{_safe_stem(project.name)}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
