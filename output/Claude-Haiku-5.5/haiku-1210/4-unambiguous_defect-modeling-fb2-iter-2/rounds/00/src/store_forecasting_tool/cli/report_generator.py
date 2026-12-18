"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    NOT_PAID_BACK,
    PAYBACK_BENCHMARK_MONTHS,
    build_financial_model,
    perform_sensitivity_analysis,
    _payback_months,
)
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
CHART_PRICE_SCENARIOS = (("Price -10%", 0.9), ("Base price", 1.0), ("Price +10%", 1.1))


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart; return the .md path."""
    results: dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    daily = float(results["predicted_daily_orders"])
    model = build_financial_model(project, daily, price=project.avg_item_price)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_name = f"{project.name}_break_even_chart.png"
    _draw_break_even_chart(project, daily, model, EVALUATION_DIR / chart_name)

    markdown = _render_markdown(project, results, model, chart_name)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)


def _draw_break_even_chart(project: Project, daily: float, model: dict[str, Any], path: Path) -> None:
    fixed = model["monthly_fixed_costs"]
    ratio = model["variable_cost_ratio"]
    base_price = project.avg_item_price
    break_even = model["break_even_daily_orders"]

    max_orders = max(daily * 2.0, break_even * 1.5 if break_even > 0 else 0.0, 10.0)
    steps = 100
    xs = [max_orders * i / steps for i in range(steps + 1)]

    fig, ax = plt.subplots(figsize=(8, 5))
    for label, multiplier in CHART_PRICE_SCENARIOS:
        price = base_price * multiplier
        contribution = price * (1.0 - ratio)
        ys = [x * DAYS_PER_MONTH * contribution - fixed for x in xs]
        ax.plot(xs, ys, label=f"{label} (unit price {price:.2f})")

    forecast_contribution = base_price * (1.0 - ratio)
    forecast_profit = daily * DAYS_PER_MONTH * forecast_contribution - fixed
    ax.axhline(0, color="gray", linewidth=0.8)
    if break_even > 0:
        ax.axvline(break_even, color="red", linestyle="--",
                   label=f"Break-even: {break_even:.1f} orders/day")
    ax.scatter([daily], [forecast_profit], color="black", zorder=5,
               label=f"Forecast: {daily:.1f} orders/day")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _feasibility_verdict(net_profit: float, payback: float) -> str:
    if net_profit > 0 and 0 <= payback <= PAYBACK_BENCHMARK_MONTHS:
        return "Feasible"
    if net_profit > 0:
        return "Marginal: profitable, but payback exceeds the target or is undefined"
    return "Not feasible under current assumptions"


def _payback_text(payback: float) -> str:
    if payback < 0:
        return "Not paid back under current assumptions"
    return f"{payback:.1f} months"


def _render_markdown(project: Project, results: dict[str, Any], model: dict[str, Any], chart_name: str) -> str:
    daily = float(results["predicted_daily_orders"])
    customer_price = float(results.get("avg_item_price", project.avg_item_price))
    payback = float(results.get("payback_period_months", _payback_months(project, model)))
    break_even = model["break_even_daily_orders"]
    margin_of_safety = (daily - break_even) / daily if break_even > 0 and daily > 0 else 0.0
    sensitivity = results.get("sensitivity_analysis", [])
    suggestions = results.get("suggestions", [])
    verdict = _feasibility_verdict(model["net_profit"], payback)

    lines: list[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"_Generated at {datetime.now().isoformat(timespec='seconds')}_")
    add("")
    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city} |")
    add(f"| Area (region) | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Coordinates (lat, lon) | {project.latitude:.6f}, {project.longitude:.6f} |")
    add(f"| List item price | {project.avg_item_price:.2f} |")
    add("")
    add("### Category mix")
    add("")
    add("| Category | Proportion |")
    add("| --- | --- |")
    for category, share in project.categories.items():
        add(f"| {category} | {share:.1%} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value | Unit |")
    add("| --- | --- | --- |")
    add(f"| Average daily orders | {daily:.2f} | orders/day |")
    add(f"| Customer unit price (after platform subsidy) | {customer_price:.2f} | currency units |")
    add(f"| Gross profit margin | {model['gross_profit_margin']:.1%} | % |")
    add(f"| Monthly net profit | {model['net_profit']:,.2f} | currency units/month |")
    add(f"| Payback period | {_payback_text(payback)} | months |")
    add("")

    add("## 3. Cost Structure")
    add("")
    add("### Fixed costs (monthly)")
    add("")
    add("| Item | Amount |")
    add("| --- | --- |")
    for item, amount in model["fixed_cost_items"].items():
        add(f"| {item} | {amount:,.2f} |")
    add("")
    add("### Variable costs (monthly)")
    add("")
    add("| Item | Amount |")
    add("| --- | --- |")
    for item, amount in model["variable_cost_items"].items():
        add(f"| {item} | {amount:,.2f} |")
    add("")
    add("### Tiered cost structure")
    add("")
    if model["tiered_discounts_applied"]:
        for description in model["tiered_discounts_applied"]:
            add(f"- {description}")
    else:
        add("- No tiered discount is triggered at the forecast volume.")
    add("")

    add("## 4. Break-even Analysis")
    add("")
    add("| Metric | Value |")
    add("| --- | --- |")
    add(f"| Break-even order volume | {break_even:.2f} orders/day |" if break_even > 0
        else "| Break-even order volume | Not reachable (non-positive contribution) |")
    add(f"| Break-even monthly revenue | {model['break_even_monthly_revenue']:,.2f} |"
        if model["break_even_monthly_revenue"] > 0
        else "| Break-even monthly revenue | Not reachable |")
    add(f"| Unit contribution | {model['unit_contribution']:.2f} |")
    add(f"| Contribution margin ratio | {model['contribution_margin_ratio']:.1%} |")
    add(f"| Margin of safety | {margin_of_safety:.1%} |")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 5. Sensitivity Ranking")
    add("")
    add("A +/-10% change in each driver, ranked by the swing in monthly net profit.")
    add("")
    add("| Rank | Factor | Net profit swing |")
    add("| --- | --- | --- |")
    for rank, (factor, score) in enumerate(sensitivity, start=1):
        add(f"| {rank} | {factor} | {score:,.2f} |")
    add("")

    add("## 6. Key Factors Affecting Profitability")
    add("")
    for factor, score in sensitivity[:3]:
        add(f"- **{factor}**: swing of {score:,.2f} in monthly net profit for a 10% change")
    add("")

    add("## 7. Improvement Suggestions")
    add("")
    if suggestions:
        for index, suggestion in enumerate(suggestions, start=1):
            add(f"{index}. {suggestion}")
    else:
        add("No improvement suggestions were generated.")
    add("")

    add("## 8. Feasibility Conclusion")
    add("")
    add(f"**Verdict: {verdict}.**")
    add("")
    add(
        f"At a forecast of {daily:.1f} orders per day, the store generates a monthly net profit of "
        f"{model['net_profit']:,.2f} with a payback period of {_payback_text(payback).lower()}."
    )
    add("")
    return "\n".join(lines)
