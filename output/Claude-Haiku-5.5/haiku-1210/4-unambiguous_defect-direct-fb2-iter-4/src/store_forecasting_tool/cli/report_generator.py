"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402

# cli/ -> store_forecasting_tool/ -> src/ -> task root
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    if not math.isfinite(value):
        return "N/A"
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    if not math.isfinite(value):
        return "N/A"
    return f"{value * 100:.2f}%"


def _months(value: float) -> str:
    if not math.isfinite(value):
        return "Never (no positive cash flow)"
    return f"{value:.1f} months"


def _draw_break_even_chart(project: Project, results: dict) -> Path:
    price = float(results["avg_item_price"])
    fixed = float(results["fixed_cost_monthly"])
    var_ratio = float(results["variable_cost_ratio"])
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    upper = max(orders * 2.0, 10.0)
    if math.isfinite(break_even):
        upper = max(upper, break_even * 1.5)
    upper = min(upper, 1_000_000.0)

    steps = 60
    xs = [upper * i / steps for i in range(steps + 1)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + x * DAYS_PER_MONTH * price * var_ratio for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Revenue", color="tab:green")
    ax.plot(xs, cost, label="Total cost", color="tab:red")
    ax.axvline(orders, linestyle="--", color="gray", label=f"Forecast ({orders:.1f} orders/day)")
    if math.isfinite(break_even):
        ax.scatter(
            [break_even],
            [break_even * DAYS_PER_MONTH * price],
            color="black",
            zorder=5,
            label=f"Break-even ({break_even:.1f} orders/day)",
        )
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _build_markdown(project: Project, results: dict, prediction: dict, chart_name: str) -> str:
    lines: list[str] = []
    add = lines.append

    add(f"# Store Feasibility Report: {project.name}")
    add("")
    add("## 1. Store Overview")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business circle type | {project.business_circle_type} |")
    add(f"| Longitude / Latitude | {project.longitude} / {project.latitude} |")
    add(f"| Daily customers (exposure base) | {project.daily_customers:g} |")
    add(f"| Initial investment | {_money(float(project.initial_investment))} |")
    add("")

    add("## 2. Category Composition")
    add("")
    add("| Category | Share |")
    add("| --- | --- |")
    for category, share in project.categories.items():
        add(f"| {category} | {_pct(float(share))} |")
    add("")

    add("## 3. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("| --- | --- |")
    add(f"| Average daily order volume | {results['predicted_daily_orders']:.2f} |")
    add(f"| Customer unit price (after subsidy) | {_money(results['avg_item_price'])} |")
    add(f"| Gross profit margin | {_pct(results['gross_profit_margin'])} |")
    add(f"| Monthly net profit | {_money(results['net_profit'])} |")
    add(f"| Net profit margin | {_pct(results['net_profit_margin'])} |")
    add(f"| Payback period | {_months(results['payback_period_months'])} |")
    add("")

    add("## 4. Order Volume Forecast")
    add("")
    add("| Stage | Value |")
    add("| --- | --- |")
    add(f"| Exposure customers (location factor {prediction['location_factor']:.2f}) | {prediction['exposure_customers']:.1f} |")
    add(f"| In-store conversion rate | {_pct(prediction['in_store_conversion_rate'])} |")
    add(f"| Platform subsidy rate | {_pct(prediction['platform_subsidy_rate'])} |")
    add(f"| Demand uplift (elasticity {prediction['price_elasticity']:.2f}) | {prediction['demand_uplift']:.4f} |")
    add(f"| Order conversion rate | {_pct(prediction['order_conversion_rate'])} |")
    add(f"| Category influence factor | {prediction['category_influence_factor']:.2f} |")
    add("")
    curves = prediction["fluctuation_curves"]
    add("Fluctuation curves (average daily orders):")
    add("")
    add("| Period | Average daily orders |")
    add("| --- | --- |")
    add(f"| Weekday | {curves['weekday']:.2f} |")
    add(f"| Weekend | {curves['weekend']:.2f} |")
    add(f"| Holiday | {curves['holiday']:.2f} |")
    add("")

    add("## 5. Cost Structure (monthly)")
    add("")
    add("| Item | Amount (CNY) |")
    add("| --- | --- |")
    add(f"| Revenue | {_money(results['monthly_revenue'])} |")
    add(f"| Ingredients (variable) | {_money(results['ingredient_cost'])} |")
    add(f"| Packaging (variable) | {_money(results['packaging_cost'])} |")
    add(f"| Delivery commission (variable) | {_money(results['commission_cost'])} |")
    add(f"| Platform fee (variable) | {_money(results['platform_fee_cost'])} |")
    add(f"| Rent (fixed) | {_money(project.monthly_rent)} |")
    add(f"| Core labour (fixed) | {_money(project.monthly_labor_cost)} |")
    add(f"| Marketing (fixed) | {_money(project.monthly_marketing_cost)} |")
    add(f"| Equipment depreciation (fixed) | {_money(results['depreciation_monthly'])} |")
    add(f"| Contribution margin | {_money(results['contribution_margin'])} |")
    add("")
    if results.get("tier_notes"):
        add("Tiered cost structures applied:")
        add("")
        for note in results["tier_notes"]:
            add(f"- {note}")
        add("")
    add("Unit contribution by category (CNY per order):")
    add("")
    add("| Category | Unit contribution |")
    add("| --- | --- |")
    for category, value in results.get("category_unit_contribution", {}).items():
        add(f"| {category} | {_money(value)} |")
    add("")

    add("## 6. Break-even Analysis")
    add("")
    add(f"- Break-even average daily orders: {_fmt_orders(results['break_even_daily_orders'])}")
    add(f"- Forecast average daily orders: {results['predicted_daily_orders']:.2f}")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 7. Sensitivity Ranking")
    add("")
    add("Monthly net profit swing for a +/-10% change in each factor (CNY):")
    add("")
    add("| Rank | Factor | Swing |")
    add("| --- | --- | --- |")
    for rank, (factor, swing) in enumerate(results.get("sensitivity_analysis", []), start=1):
        add(f"| {rank} | {factor} | {_money(float(swing))} |")
    add("")

    add("## 8. Improvement Suggestions")
    add("")
    for index, suggestion in enumerate(results.get("suggestions", []), start=1):
        add(f"{index}. {suggestion}")
    add("")
    return "\n".join(lines)


def _fmt_orders(value: float) -> str:
    if not math.isfinite(value):
        return "N/A (contribution per order is not positive)"
    return f"{value:.2f}"


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart.

    ``analysis_results`` is the dict returned by analyze_costs_and_profits, optionally
    merged with the keys returned by perform_sensitivity_analysis. Returns the path of
    the written .md file as a string.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        extra = perform_sensitivity_analysis(project, results)
        for key, value in extra.items():
            if key not in results:
                results[key] = value

    prediction = predict_daily_orders(project)
    chart_path = _draw_break_even_chart(project, results)
    markdown = _build_markdown(project, results, prediction, chart_path.name)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
