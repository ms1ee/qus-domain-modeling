"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    benchmark_status,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.benchmarks import BENCHMARKS  # noqa: E402
from ..core.project_models import Project  # noqa: E402

# <task root>/evaluation/
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def create_break_even_chart(project: Project, results: Dict[str, Any]) -> str:
    """Draw revenue vs. total cost against daily orders and mark the break-even point."""
    price = float(results["customer_unit_price"])
    variable_per_order = float(results["variable_cost_per_order"])
    fixed_daily = float(results["fixed_cost_daily"])
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    max_x = max(break_even * 1.6, orders * 1.6, 10.0)
    xs = [max_x * i / 100.0 for i in range(101)]
    revenue = [x * price for x in xs]
    total_cost = [fixed_daily + x * variable_per_order for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Revenue", color="tab:blue")
    ax.plot(xs, total_cost, label="Total cost", color="tab:orange")
    ax.axvline(orders, linestyle="--", color="gray", label=f"Predicted orders ({orders:.1f})")
    if break_even < max_x:
        ax.scatter(
            [break_even],
            [break_even * price],
            color="red",
            zorder=5,
            label=f"Break-even ({break_even:.1f} orders/day)",
        )
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Daily amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.legend()
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return str(chart_path)


def _fmt_money(value: float) -> str:
    return f"{value:,.2f}"


def _scenario_rows(results: Dict[str, Any]) -> List[str]:
    price = float(results["customer_unit_price"])
    variable = float(results["variable_cost_per_order"])
    monthly_fixed = float(results["monthly_fixed_cost"])
    base_orders = float(results["predicted_daily_orders"])
    rows = [
        "| Volume scenario | Daily orders | Monthly revenue | Monthly net profit |",
        "| --- | ---: | ---: | ---: |",
    ]
    for factor in (0.50, 0.75, 1.00, 1.25, 1.50):
        orders = base_orders * factor
        revenue = orders * price * DAYS_PER_MONTH
        profit = revenue - orders * variable * DAYS_PER_MONTH - monthly_fixed
        rows.append(
            f"| {factor:.0%} of forecast | {orders:,.1f} | {_fmt_money(revenue)} | {_fmt_money(profit)} |"
        )
    return rows


def _render_markdown(
    project: Project,
    results: Dict[str, Any],
    predictions: Dict[str, Any],
    chart_file: str,
) -> str:
    lines: List[str] = []
    lines.append(f"# Feasibility Report: {project.name}")
    lines.append("")
    lines.append(f"_Generated at {datetime.now().isoformat(timespec='seconds')}_")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| City | {project.city} |")
    lines.append(f"| Region | {project.area} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Coordinates (lon, lat) | {project.longitude}, {project.latitude} |")
    for cat_name, ratio in project.categories.items():
        lines.append(f"| Category: {cat_name} | {float(ratio):.1%} |")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value |")
    lines.append("| --- | ---: |")
    lines.append(f"| Average daily orders | {results['predicted_daily_orders']:,.1f} |")
    lines.append(f"| List item price (CNY) | {_fmt_money(results['avg_item_price'])} |")
    lines.append(f"| Customer unit price after subsidy (CNY) | {_fmt_money(results['customer_unit_price'])} |")
    lines.append(f"| Gross profit margin | {results['gross_profit_margin']:.1%} |")
    lines.append(f"| Monthly net profit (CNY) | {_fmt_money(results['net_profit'])} |")
    lines.append(f"| Net profit margin | {results['net_profit_margin']:.1%} |")
    lines.append(f"| Payback period (months) | {results['payback_period_months']:.1f} |")
    lines.append("")

    lines.append("## 3. Forecast Chain")
    lines.append("")
    lines.append("| Stage | Value |")
    lines.append("| --- | ---: |")
    lines.append(f"| Exposure (people/day) | {predictions['exposure']:,.1f} |")
    lines.append(f"| Location factor | {predictions['location_factor']:.2f} |")
    lines.append(f"| Category match | {predictions['category_match']:.3f} |")
    lines.append(f"| In-store conversion rate | {predictions['in_store_conversion_rate']:.1%} |")
    lines.append(f"| Order conversion rate | {predictions['order_conversion_rate']:.1%} |")
    lines.append(f"| Category influence factor | {predictions['category_influence_factor']:.2f} |")
    lines.append("")

    lines.append("## 4. Cost Structure (Monthly)")
    lines.append("")
    lines.append("| Cost item | Amount (CNY) | Behavior |")
    lines.append("| --- | ---: | --- |")
    behavior = {
        "rent": "Fixed",
        "labor": "Fixed",
        "marketing": "Fixed",
        "depreciation": "Fixed",
        "ingredients": "Variable",
        "packaging": "Variable",
        "commission": "Variable",
        "platform_fee": "Variable",
    }
    for item, amount in results["cost_breakdown_monthly"].items():
        lines.append(f"| {item} | {_fmt_money(amount)} | {behavior.get(item, '')} |")
    lines.append(f"| Unit contribution per order (CNY) | {_fmt_money(results['unit_contribution'])} | |")
    lines.append(f"| Contribution margin ratio | {results['contribution_margin_ratio']:.1%} | |")
    lines.append("")
    if results.get("tier_rules_applied"):
        lines.append("Applied tier rules:")
        lines.append("")
        for rule in results["tier_rules_applied"]:
            lines.append(f"- {rule}")
        lines.append("")

    lines.append("## 5. Break-even Analysis")
    lines.append("")
    lines.append(f"- Break-even daily orders: **{results['break_even_daily_orders']:,.1f}**")
    lines.append(f"- Break-even daily revenue (CNY): **{_fmt_money(results['break_even_revenue_daily'])}**")
    lines.append("")
    lines.append(f"![Break-even chart]({Path(chart_file).name})")
    lines.append("")
    lines.extend(_scenario_rows(results))
    lines.append("")

    lines.append("## 6. Order Volume Curves")
    lines.append("")
    lines.append("| Period type | Average daily orders | Trend mean | Seasonal amplitude |")
    lines.append("| --- | ---: | ---: | ---: |")
    for curve in predictions.get("volume_curves", []):
        trend = curve.get("trend") or [0.0]
        seasonal = curve.get("seasonal") or [0.0]
        lines.append(
            f"| {curve['period_type']} | {curve['average_orders']:,.1f} | "
            f"{sum(trend) / len(trend):,.1f} | {max(seasonal) - min(seasonal):,.1f} |"
        )
    lines.append("")

    lines.append("## 7. Sensitivity Ranking")
    lines.append("")
    lines.append("Scores show the relative change in monthly net profit caused by a +10% change in each factor.")
    lines.append("")
    lines.append("| Rank | Factor | Sensitivity score |")
    lines.append("| ---: | --- | ---: |")
    for rank, (factor, score) in enumerate(results.get("sensitivity_analysis", []), start=1):
        lines.append(f"| {rank} | {factor} | {score:.4f} |")
    lines.append("")

    lines.append("## 8. Benchmark Comparison")
    lines.append("")
    lines.append("| Metric | Benchmark range | Status |")
    lines.append("| --- | --- | --- |")
    status = benchmark_status(results, project)
    for metric, description in status.items():
        bench = BENCHMARKS[metric]
        lines.append(
            f"| {metric} | {bench.min_value} - {bench.max_value} | {description} |"
        )
    lines.append("")

    lines.append("## 9. Suggestions")
    lines.append("")
    for idx, suggestion in enumerate(results.get("suggestions", []), start=1):
        lines.append(f"{idx}. {suggestion}")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Generate the feasibility report in Markdown and return the written file path.

    analysis_results may be the analyze_costs_and_profits dict, with or without the
    perform_sensitivity_analysis keys merged in. The break-even chart is written to
    EVALUATION_DIR / f"{project.name}_break_even_chart.png".
    """
    full: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in full or "suggestions" not in full:
        full.update(perform_sensitivity_analysis(project, analysis_results))

    predictions = predict_daily_orders(project)
    chart_path = create_break_even_chart(project, full)
    markdown = _render_markdown(project, full, predictions, chart_path)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
