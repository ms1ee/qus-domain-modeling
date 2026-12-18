"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import List, Mapping

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
DAYS_PER_MONTH = 30
UNBOUNDED_LIMIT = 1e5


def _money(value: float) -> str:
    return f"{float(value):,.2f}"


def _pct(value: float) -> str:
    return f"{float(value) * 100:.2f}%"


def _payback_text(value: float) -> str:
    return "never within horizon" if float(value) >= 999.0 else f"{float(value):.1f} months"


def _draw_break_even_chart(project: Project, results: Mapping[str, object], path: Path) -> None:
    daily = float(results.get("predicted_daily_orders", 0.0))
    price = float(results.get("avg_item_price", project.avg_item_price))
    variable_rate = float(results.get("variable_cost_rate", 0.0))
    fixed = float(results.get("fixed_costs_monthly", 0.0))
    break_even = float(results.get("break_even_daily_orders", 0.0))

    candidates = [daily * 2.0, 10.0]
    if 0.0 < break_even < UNBOUNDED_LIMIT:
        candidates.append(break_even * 1.5)
    upper = max(candidates)

    x_values = [upper * i / 50.0 for i in range(51)]
    revenue = [orders * DAYS_PER_MONTH * price for orders in x_values]
    cost = [fixed + rev * variable_rate for rev in revenue]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(x_values, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(x_values, cost, label="Total monthly cost", color="tab:red")
    if 0.0 < break_even < UNBOUNDED_LIMIT:
        ax.axvline(break_even, linestyle="--", color="gray",
                   label=f"Break-even: {break_even:.1f} orders/day")
    ax.axvline(daily, linestyle=":", color="green",
               label=f"Predicted: {daily:.1f} orders/day")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _build_markdown(project: Project, results: Mapping[str, object], chart_name: str) -> str:
    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated: {datetime.now():%Y-%m-%d %H:%M}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| City | {project.city} |")
    lines.append(f"| Region | {project.area} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Longitude | {project.longitude} |")
    lines.append(f"| Latitude | {project.latitude} |")
    lines.append("")

    lines.append("## 2. Category Composition")
    lines.append("")
    lines.append("| Category | Share |")
    lines.append("| --- | --- |")
    for cat, share in project.categories.items():
        lines.append(f"| {cat} | {_pct(share)} |")
    lines.append("")

    lines.append("## 3. Key Inputs")
    lines.append("")
    lines.append("| Parameter | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average item price | {_money(project.avg_item_price)} |")
    lines.append(f"| Daily passing customers | {project.daily_customers:,.0f} |")
    lines.append(f"| Conversion rate | {_pct(project.conversion_rate)} |")
    lines.append(f"| Ingredient cost ratio | {_pct(project.ingredient_cost_ratio)} |")
    lines.append(f"| Packaging cost ratio | {_pct(project.packaging_cost_ratio)} |")
    lines.append(f"| Commission rate | {_pct(project.commission_rate)} |")
    lines.append(f"| Platform fee rate | {_pct(project.platform_fee_rate)} |")
    lines.append(f"| Platform subsidy rate | {_pct(project.subsidy_rate)} |")
    lines.append(f"| Price elasticity | {project.price_elasticity:.2f} |")
    lines.append(f"| Category influence factor | {project.category_influence:.2f} |")
    lines.append(f"| Initial investment | {_money(project.initial_investment)} |")
    lines.append("")

    lines.append("## 4. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average daily orders | {float(results.get('predicted_daily_orders', 0.0)):.1f} |")
    lines.append(f"| Customer unit price | {_money(results.get('avg_item_price', 0.0))} |")
    lines.append(f"| Gross profit margin | {_pct(results.get('gross_profit_margin', 0.0))} |")
    lines.append(f"| Contribution margin | {_pct(results.get('contribution_margin', 0.0))} |")
    lines.append(f"| Monthly revenue | {_money(results.get('monthly_revenue', 0.0))} |")
    lines.append(f"| Monthly net profit | {_money(results.get('net_profit', 0.0))} |")
    lines.append(f"| Payback period | {_payback_text(results.get('payback_period_months', 999.0))} |")
    lines.append("")

    lines.append("## 5. Cost Structure")
    lines.append("")
    breakdown = results.get("fixed_cost_breakdown", {})
    if isinstance(breakdown, Mapping) and breakdown:
        lines.append("| Fixed cost item | Monthly amount |")
        lines.append("| --- | --- |")
        for key, value in breakdown.items():
            lines.append(f"| {key} | {_money(value)} |")
        lines.append(f"| **Total fixed costs** | **{_money(results.get('fixed_costs_monthly', 0.0))}** |")
        lines.append("")
    lines.append(f"- Variable cost rate: {_pct(results.get('variable_cost_rate', 0.0))}")
    lines.append(f"- Contribution per order: {_money(results.get('contribution_per_order', 0.0))}")
    lines.append(f"- Ingredient bulk discount applied: {_pct(results.get('tier_ingredient_discount', 0.0))}")
    lines.append(f"- Commission reduction applied: {_pct(results.get('tier_commission_reduction', 0.0))}")
    lines.append("")

    lines.append("## 6. Break-even Analysis")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")
    be = float(results.get("break_even_daily_orders", 0.0))
    be_text = "not reachable (no positive unit contribution)" if be >= 999999.0 else f"{be:.1f} orders/day"
    lines.append(f"- Break-even daily orders: {be_text}")
    lines.append("")

    lines.append("## 7. Order Volume Fluctuation")
    lines.append("")
    prediction = results.get("prediction", {})
    period = prediction.get("period_orders") if isinstance(prediction, Mapping) else None
    if isinstance(period, Mapping):
        lines.append(f"- Weekday average: {float(period.get('weekday', 0.0)):.1f} orders/day")
        lines.append(f"- Weekend average: {float(period.get('weekend', 0.0)):.1f} orders/day")
        lines.append(f"- Holiday estimate: {float(period.get('holiday', 0.0)):.1f} orders/day")
    else:
        lines.append("Order fluctuation data not available.")
    lines.append("")

    lines.append("## 8. Sensitivity Ranking")
    lines.append("")
    ranking = results.get("sensitivity_analysis")
    if ranking:
        lines.append("| Rank | Factor | Elasticity of net profit |")
        lines.append("| --- | --- | --- |")
        for rank, (factor, value) in enumerate(ranking, start=1):
            lines.append(f"| {rank} | {factor} | {float(value):+.4f} |")
        lines.append("")
        lines.append("Key factors affecting profitability (top 3):")
        lines.append("")
        for factor, _ in list(ranking)[:3]:
            lines.append(f"- {factor}")
    else:
        lines.append("Sensitivity analysis was not included.")
    lines.append("")

    lines.append("## 9. Optimization Suggestions")
    lines.append("")
    suggestions = results.get("suggestions")
    if suggestions:
        for idx, text in enumerate(suggestions, start=1):
            lines.append(f"{idx}. {text}")
    else:
        lines.append("Suggestions were not included.")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Mapping[str, object]) -> str:
    """Write the Markdown feasibility report and break-even chart.

    Returns the path of the written .md file as a string.
    """
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _draw_break_even_chart(project, analysis_results, chart_path)

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    text = _build_markdown(project, analysis_results, chart_path.name)
    md_path.write_text(text, encoding="utf-8")
    return str(md_path)
