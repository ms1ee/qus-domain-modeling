"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import DAYS_PER_MONTH, contribution_by_category, perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

SCENARIO_MULTIPLIERS = (0.50, 0.75, 1.00, 1.25, 1.50)


def _finite(value: float) -> bool:
    return not (math.isinf(value) or math.isnan(value))


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _payback_text(value: float) -> str:
    return "Never (not paid back)" if not _finite(value) else f"{value:.1f} months"


def _break_even_text(value: float) -> str:
    return "Not reachable" if not _finite(value) else f"{value:.1f} orders/day"


def _scenario_rows(results: dict[str, Any]) -> list[dict[str, float]]:
    price = float(results["avg_item_price"])
    orders = float(results["predicted_daily_orders"])
    fixed = float(results["monthly_fixed_cost"])
    var_per_order = float(results["unit_variable_cost"])
    rows = []
    for multiplier in SCENARIO_MULTIPLIERS:
        volume = orders * multiplier
        revenue = volume * DAYS_PER_MONTH * price
        total_cost = fixed + volume * DAYS_PER_MONTH * var_per_order
        rows.append({"orderVolume": volume, "totalCost": total_cost,
                     "profit": revenue - total_cost})
    return rows


def _draw_break_even_chart(project: Project, results: dict[str, Any], path: Path) -> None:
    price = float(results["avg_item_price"])
    orders = float(results["predicted_daily_orders"])
    fixed = float(results["monthly_fixed_cost"])
    var_per_order = float(results["unit_variable_cost"])
    break_even = float(results["break_even_orders_per_day"])

    upper = max(orders * 2.0, 50.0)
    if _finite(break_even):
        upper = max(upper, break_even * 1.5)
    steps = 50
    xs = [upper * i / steps for i in range(steps + 1)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + x * DAYS_PER_MONTH * var_per_order for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue")
    ax.plot(xs, cost, label="Monthly total cost")
    ax.axvline(orders, linestyle="--", color="gray", label=f"Forecast ({orders:.1f}/day)")
    if _finite(break_even):
        ax.scatter([break_even], [break_even * DAYS_PER_MONTH * price],
                   color="red", zorder=5, label=f"Break-even ({break_even:.1f}/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"{project.name} - break-even analysis")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _verdict(results: dict[str, Any]) -> str:
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    if net <= 0 or not _finite(payback):
        return "Not feasible under current assumptions"
    if payback <= 36:
        return "Feasible"
    return "Feasible with caution (long payback period)"


def _build_markdown(project: Project, results: dict[str, Any], chart_name: str) -> str:
    lines: list[str] = []
    lines.append(f"# Store Feasibility Report: {project.name}")
    lines.append("")
    lines.append(f"- Generated at: {__import__('datetime').datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"- Verdict: **{_verdict(results)}**")
    lines.append("")

    lines.append("## 1. Location and Parameters")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| City | {project.city} |")
    lines.append(f"| Region | {project.area} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Coordinates (lon, lat) | {project.longitude}, {project.latitude} |")
    lines.append(f"| List price | {_money(project.avg_item_price)} |")
    lines.append(f"| Passing customers per day | {project.daily_customers:,.0f} |")
    lines.append(f"| Order conversion rate | {project.conversion_rate:.2%} |")
    lines.append(f"| Initial investment | {_money(project.initial_investment)} |")
    lines.append("")

    lines.append("## 2. Category Composition")
    lines.append("")
    lines.append("| Category | Share | Unit price | Unit contribution |")
    lines.append("| --- | --- | --- | --- |")
    for name, info in contribution_by_category(project, results).items():
        lines.append(f"| {name} | {info['share']:.2%} | {_money(info['unit_price'])} | "
                     f"{_money(info['unit_contribution'])} |")
    lines.append("")

    lines.append("## 3. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average daily order volume | {results['predicted_daily_orders']:.2f} |")
    lines.append(f"| Customer unit price (after subsidy) | {_money(results['avg_item_price'])} |")
    lines.append(f"| Gross profit margin | {results['gross_profit_margin']:.2%} |")
    lines.append(f"| Monthly net profit | {_money(results['net_profit'])} |")
    lines.append(f"| Payback period | {_payback_text(float(results['payback_period_months']))} |")
    lines.append("")

    lines.append("## 4. Order Volume Fluctuation")
    lines.append("")
    curve = results.get("fluctuation_curve", {})
    if curve:
        lines.append(f"Decomposition method: {curve.get('decomposition_method', 'n/a')}")
        lines.append("")
        lines.append("| Period | Daily orders |")
        lines.append("| --- | --- |")
        lines.append(f"| Weekday | {curve.get('weekday', 0):.2f} |")
        lines.append(f"| Weekend | {curve.get('weekend', 0):.2f} |")
        lines.append(f"| Holiday | {curve.get('holiday', 0):.2f} |")
        lines.append("")
    else:
        lines.append("No fluctuation curve available.")
        lines.append("")

    lines.append("## 5. Cost Structure (Monthly)")
    lines.append("")
    lines.append("| Item | Amount | Type |")
    lines.append("| --- | --- | --- |")
    cost_rows = [
        ("Ingredients", results["ingredient_cost"], "Variable"),
        ("Packaging", results["packaging_cost"], "Variable"),
        ("Commission", results["commission_cost"], "Variable"),
        ("Platform fee", results["platform_fee_cost"], "Variable"),
        ("Rent", project.monthly_rent, "Fixed"),
        ("Labor", project.monthly_labor_cost, "Fixed"),
        ("Marketing / promotion", project.monthly_marketing_cost, "Fixed"),
        ("Equipment depreciation", results["depreciation"], "Fixed"),
    ]
    for label, amount, kind in cost_rows:
        lines.append(f"| {label} | {_money(amount)} | {kind} |")
    lines.append("")
    if results.get("applied_tiered_rules"):
        lines.append("Applied tiered cost rules:")
        for rule in results["applied_tiered_rules"]:
            lines.append(f"- {rule}")
        lines.append("")

    lines.append("## 6. Break-even Analysis")
    lines.append("")
    lines.append(f"- Break-even order volume: {_break_even_text(float(results['break_even_orders_per_day']))}")
    lines.append(f"- Break-even monthly revenue: "
                 f"{_money(float(results['break_even_revenue'])) if _finite(float(results['break_even_revenue'])) else 'Not reachable'}")
    lines.append(f"- Unit contribution: {_money(results['unit_contribution'])}")
    lines.append(f"- Contribution margin ratio: {results['contribution_margin_ratio']:.2%}")
    lines.append("")
    lines.append("| Scenario | Order volume (per day) | Total cost (monthly) | Profit (monthly) |")
    lines.append("| --- | --- | --- | --- |")
    for multiplier, row in zip(SCENARIO_MULTIPLIERS, _scenario_rows(results)):
        lines.append(f"| {multiplier:.0%} of forecast | {row['orderVolume']:.2f} | "
                     f"{_money(row['totalCost'])} | {_money(row['profit'])} |")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")

    lines.append("## 7. Sensitivity Ranking")
    lines.append("")
    lines.append("| Rank | Factor | Impact on monthly net profit (+/-10%) |")
    lines.append("| --- | --- | --- |")
    for rank, (factor, impact) in enumerate(results.get("sensitivity_analysis", []), start=1):
        lines.append(f"| {rank} | {factor} | {_money(float(impact))} |")
    lines.append("")

    lines.append("## 8. Suggestions")
    lines.append("")
    for suggestion in results.get("suggestions", []):
        lines.append(f"- {suggestion}")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict[str, Any]) -> str:
    """Write the feasibility Markdown report and break-even chart.

    Returns the path of the written ``.md`` file as a string.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_name = f"{project.name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    _draw_break_even_chart(project, results, chart_path)

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    content = _build_markdown(project, results, chart_name)
    md_path.write_text(content, encoding="utf-8")
    return str(md_path)
