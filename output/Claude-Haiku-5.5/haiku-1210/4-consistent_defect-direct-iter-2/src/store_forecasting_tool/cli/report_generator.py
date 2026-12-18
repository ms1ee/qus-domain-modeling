"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

import re
from pathlib import Path
from typing import List, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    NO_VALUE_CAP,
    SENSITIVITY_FACTORS,
    build_break_even_table,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
KEY_FACTOR_COUNT = 3


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _safe_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", name)


def _key_factors(ranking: List[Tuple[str, float]]) -> List[Tuple[str, float]]:
    """Top factors by impact, listed in the fixed parameter entry order."""
    top = ranking[:KEY_FACTOR_COUNT]
    order = {name: index for index, name in enumerate(SENSITIVITY_FACTORS)}
    return sorted(top, key=lambda item: order.get(item[0], len(order)))


def save_break_even_chart(project: Project, analysis_results: dict) -> Path:
    """Draw revenue and cost curves against monthly orders and mark the break-even point."""
    rows = build_break_even_table(project, analysis_results)
    orders = [row["monthly_orders"] for row in rows]
    revenue = [row["revenue"] for row in rows]
    total_cost = [row["total_cost"] for row in rows]

    figure, axis = plt.subplots(figsize=(8, 5))
    axis.plot(orders, revenue, label="Revenue", color="tab:blue")
    axis.plot(orders, total_cost, label="Total cost", color="tab:red")

    break_even = float(analysis_results["break_even_monthly_orders"])
    if break_even < NO_VALUE_CAP:
        price = float(analysis_results["avg_item_price"])
        axis.axvline(break_even, linestyle="--", color="gray", label="Break-even point")
        axis.scatter([break_even], [break_even * price], color="black", zorder=5)
        axis.annotate(
            f"{break_even:,.0f} orders/month",
            xy=(break_even, break_even * price),
            xytext=(10, 10),
            textcoords="offset points",
        )
    axis.set_title(f"Break-even Analysis: {project.name}")
    axis.set_xlabel("Monthly orders")
    axis.set_ylabel("Monthly amount")
    axis.grid(True, alpha=0.3)
    axis.legend()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    figure.tight_layout()
    figure.savefig(path, dpi=120)
    plt.close(figure)
    return path


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report in Markdown (text and tables only) and return its path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    ranking = [(str(name), float(value)) for name, value in results["sensitivity_analysis"]]
    key_factors = _key_factors(ranking)
    chart_path = save_break_even_chart(project, results)

    breakdown = results.get("fixed_cost_breakdown", {})
    break_even = float(results["break_even_monthly_orders"])
    break_even_text = f"{break_even:,.1f}" if break_even < NO_VALUE_CAP else "not reachable"
    break_even_daily_text = (
        f"{float(results['break_even_daily_orders']):,.1f}" if break_even < NO_VALUE_CAP else "not reachable"
    )
    break_even_revenue_text = (
        _money(float(results["break_even_monthly_revenue"])) if break_even < NO_VALUE_CAP else "not reachable"
    )

    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append("## 1. Project Overview")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| City | {project.city or '-'} |")
    lines.append(f"| Area | {project.area or '-'} |")
    lines.append(f"| Business district type | {project.business_circle_type or '-'} |")
    lines.append(f"| Longitude | {project.longitude:.6f} |")
    lines.append(f"| Latitude | {project.latitude:.6f} |")
    lines.append(f"| List price | {_money(project.avg_item_price)} |")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| Indicator | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average daily orders | {float(results['predicted_daily_orders']):,.1f} |")
    lines.append(f"| Customer unit price (after subsidy) | {_money(float(results['avg_item_price']))} |")
    lines.append(f"| Gross profit margin | {_pct(float(results['gross_profit_margin']))} |")
    lines.append(f"| Net profit (monthly) | {_money(float(results['net_profit']))} |")
    payback = float(results["payback_period_months"])
    lines.append(f"| Payback period (months) | {payback:.1f} |")
    lines.append("")

    lines.append("## 3. Cost Structure")
    lines.append("")
    lines.append("| Cost item | Type | Monthly amount |")
    lines.append("| --- | --- | --- |")
    lines.append(f"| Rent | Fixed | {_money(float(breakdown.get('rent', 0.0)))} |")
    lines.append(f"| Core labor | Fixed | {_money(float(breakdown.get('labor', 0.0)))} |")
    lines.append(f"| Marketing | Fixed | {_money(float(breakdown.get('marketing', 0.0)))} |")
    lines.append(f"| Equipment depreciation | Fixed | {_money(float(breakdown.get('depreciation', 0.0)))} |")
    lines.append(
        f"| Ingredients, packaging, commission and platform fees | Variable | "
        f"{_money(float(results['monthly_variable_costs']))} |"
    )
    lines.append("")
    lines.append(f"- Unit contribution per order: {_money(float(results['unit_contribution']))}")
    lines.append(f"- Variable cost per order: {_money(float(results['variable_cost_per_order']))}")
    lines.append(f"- Ingredient bulk discount applied: {_pct(float(results.get('ingredient_discount', 0.0)))}")
    lines.append(f"- Delivery fee reduction applied: {_pct(float(results.get('platform_fee_reduction', 0.0)))}")
    lines.append("")

    lines.append("## 4. Break-even Analysis")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Break-even monthly orders | {break_even_text} |")
    lines.append(f"| Break-even daily orders | {break_even_daily_text} |")
    lines.append(f"| Break-even monthly revenue | {break_even_revenue_text} |")
    lines.append(f"| Current monthly orders | {float(results['monthly_orders']):,.1f} |")
    lines.append("")

    lines.append("## 5. Sensitivity Analysis")
    lines.append("")
    lines.append("Impact = average absolute change in monthly net profit for a +/-10% change in the parameter.")
    lines.append("")
    lines.append("| Rank | Factor | Impact on monthly net profit |")
    lines.append("| --- | --- | --- |")
    for rank, (name, value) in enumerate(ranking, start=1):
        lines.append(f"| {rank} | {name} | {_money(value)} |")
    lines.append("")

    lines.append("## 6. Key Factors Affecting Profitability")
    lines.append("")
    for name, value in key_factors:
        lines.append(f"- {name}: impact {_money(value)} per month")
    lines.append("")

    lines.append("## 7. Optimization Suggestions")
    lines.append("")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")

    lines.append("## 8. Notes")
    lines.append("")
    lines.append(f"- Break-even chart saved at: {chart_path}")
    lines.append("- All monetary values are in the local currency of the project.")
    lines.append("")

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{_safe_name(project.name)}_feasibility_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
