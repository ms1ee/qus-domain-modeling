"""Markdown feasibility report generator with break-even and volume charts."""

from __future__ import annotations

import math
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..analysis.time_series import build_volume_curves  # noqa: E402
from ..config import EVALUATION_DIR  # noqa: E402

COST_LABELS = {
    "ingredient": "Ingredient",
    "packaging": "Packaging",
    "commission": "Commission",
    "platform_fee": "Platform fee",
    "rent": "Rent",
    "labor": "Core personnel salaries",
    "marketing": "Promotion",
    "depreciation": "Equipment depreciation",
}


def _pct(value: float) -> str:
    return f"{value:.1%}"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _months(value: float) -> str:
    return "Not paid back" if not math.isfinite(value) else f"{value:.1f} months"


def _orders(value: float) -> str:
    return "Not reachable" if not math.isfinite(value) else f"{value:.1f} orders/day"


def _draw_break_even_chart(project, results: dict, path) -> None:
    scenarios = results["break_even_scenarios"]
    xs = [item["daily_orders"] for item in scenarios]
    ys = [item["monthly_profit"] for item in scenarios]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, ys, marker="o", markersize=3, label="Monthly profit")
    ax.axhline(0, color="gray", linestyle="--", linewidth=1)
    break_even = results["break_even_daily_orders"]
    if math.isfinite(break_even):
        ax.axvline(break_even, color="red", linestyle=":", label=f"Break-even {break_even:.1f}/day")
    forecast = results["predicted_daily_orders"]
    ax.axvline(forecast, color="green", linestyle="-.", label=f"Forecast {forecast:.1f}/day")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly profit")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _draw_volume_chart(project, curves: dict, path) -> None:
    hours = list(range(24))
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for name, values in curves.items():
        ax.plot(hours, values, marker="o", markersize=3, label=name.capitalize())
    ax.set_xticks(hours)
    ax.set_xlabel("Hour of day")
    ax.set_ylabel("Orders per hour")
    ax.set_title(f"Order volume fluctuation: {project.name}")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _render_markdown(project, results: dict, chart_name: str, curve_name: str, curves: dict) -> str:
    lines: list[str] = []
    add = lines.append
    revenue = results["monthly_revenue"]

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"- Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    add("- Model: three-tier order forecast (exposure, in-store conversion, order conversion) "
        "with STL-style volume decomposition")
    add("")

    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    profile_rows = [
        ("City", project.city),
        ("Region", project.area),
        ("Business district type", project.business_circle_type),
        ("Latitude / Longitude", f"{project.latitude:.4f} / {project.longitude:.4f}"),
        ("Platform subsidy rate", _pct(project.platform_subsidy_rate)),
        ("Price elasticity", f"{project.price_elasticity:.2f}"),
        ("Category influence factor", f"{project.category_influence_factor:.2f}"),
    ]
    for label, value in profile_rows:
        add(f"| {label} | {value} |")
    add("")
    add("### Category composition")
    add("")
    add("| Category | Proportion |")
    add("| --- | --- |")
    for name, ratio in project.categories.items():
        add(f"| {name} | {_pct(ratio)} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("| --- | --- |")
    add(f"| Average daily orders | {results['predicted_daily_orders']:.1f} |")
    add(f"| Customer unit price | {_money(results['customer_unit_price'])} |")
    add(f"| Gross profit margin | {_pct(results['gross_profit_margin'])} |")
    add(f"| Monthly net profit | {_money(results['net_profit'])} |")
    add(f"| Payback period | {_months(results['payback_period_months'])} |")
    add(f"| Break-even volume | {_orders(results['break_even_daily_orders'])} |")
    add(f"| Margin of safety | {_pct(results['margin_of_safety'])} |")
    add("")

    add("## 3. Cost Structure")
    add("")
    add("| Cost item | Behavior | Monthly amount | Share of revenue |")
    add("| --- | --- | --- | --- |")
    for item, amount in results["cost_breakdown"].items():
        behavior = results["cost_behavior"].get(item, "fixed")
        share = amount / revenue if revenue > 0 else 0.0
        add(f"| {COST_LABELS.get(item, item)} | {behavior} | {_money(amount)} | {_pct(share)} |")
    add("")
    add(f"- Contribution per order: {_money(results['contribution_per_order'])}")
    add(f"- Variable cost rate: {_pct(results['variable_cost_rate'])} of revenue")
    add("")
    add("### Applied tiered cost rules")
    add("")
    rules = results.get("applied_tiered_rules", [])
    if rules:
        for rule in rules:
            add(f"- {rule}")
    else:
        add("- No tiered rule applies at the forecast volume.")
    add("")
    add("### Unit contribution by category")
    add("")
    add("| Category | Unit contribution |")
    add("| --- | --- |")
    for name, value in results["category_contributions"].items():
        add(f"| {name} | {_money(value)} |")
    add("")

    add("## 4. Order Volume Forecast")
    add("")
    add("Hourly order volume for an average day of each period type (STL-style decomposition).")
    add("")
    add("| Hour | Weekday | Weekend | Holiday |")
    add("| --- | --- | --- | --- |")
    for hour in range(24):
        add(f"| {hour:02d}:00 | {curves['weekday'][hour]:.2f} | "
            f"{curves['weekend'][hour]:.2f} | {curves['holiday'][hour]:.2f} |")
    add("")
    add(f"![Order volume fluctuation]({curve_name})")
    add("")

    add("## 5. Break-Even Analysis")
    add("")
    add(f"- Break-even volume: {_orders(results['break_even_daily_orders'])}")
    add(f"- Forecast volume: {results['predicted_daily_orders']:.1f} orders/day")
    add(f"- Margin of safety: {_pct(results['margin_of_safety'])}")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    add("Profit swing (percent of base net profit) when each factor changes by 10%.")
    add("")
    add("| Rank | Factor | Profit swing (%) |")
    add("| --- | --- | --- |")
    for rank, (factor, impact) in enumerate(results["sensitivity_analysis"], start=1):
        add(f"| {rank} | {factor} | {impact:+.2f} |")
    add("")

    add("## 7. Improvement Suggestions")
    add("")
    for index, text in enumerate(results["suggestions"], start=1):
        add(f"{index}. {text}")
    add("")

    add("## 8. Assumptions")
    add("")
    add("- The platform subsidy is borne by the store as a reduction of the customer unit price.")
    add(f"- Equipment depreciation is the initial investment spread over {36} months.")
    add("- Monthly figures assume 30 trading days; tiered rules are evaluated at the forecast volume.")
    add("")
    return "\n".join(lines)


def generate_md_report(project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart. Returns the .md path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_name = f"{project.name}_break_even_chart.png"
    curve_name = f"{project.name}_volume_curves.png"
    chart_path = EVALUATION_DIR / chart_name
    curve_path = EVALUATION_DIR / curve_name
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    curves = build_volume_curves(results["predicted_daily_orders"])["curves"]
    _draw_break_even_chart(project, results, chart_path)
    _draw_volume_chart(project, curves, curve_path)

    markdown = _render_markdown(project, results, chart_name, curve_name, curves)
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
