"""Markdown feasibility report with break-even and fluctuation charts."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.benchmarks import get_benchmark, meets_benchmark  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    if math.isinf(value):
        return "n/a"
    return f"{value:.2%}"


def _months(value: float) -> str:
    if math.isinf(value):
        return "Never (no positive net profit)"
    return f"{value:.1f} months"


def _plot_break_even(results: Dict, path: Path) -> None:
    price = results["avg_item_price"]
    fixed = results["monthly_fixed_costs"]
    var_ratio = results["variable_cost_ratio"]
    predicted = results["predicted_daily_orders"]
    break_even = results["break_even_daily_orders"]
    finite_be = math.isfinite(break_even)

    max_x = max(predicted * 2.0, (break_even if finite_be else predicted) * 1.5, 10.0)
    xs = [max_x * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    total_cost = [fixed + r * var_ratio for r in revenue]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, total_cost, label="Total monthly cost", color="tab:orange")
    ax.plot(xs, [fixed] * len(xs), linestyle=":", label="Fixed costs", color="gray")
    if finite_be:
        be_revenue = break_even * DAYS_PER_MONTH * price
        ax.axvline(break_even, color="red", linestyle="--", label=f"Break-even: {break_even:.1f} orders/day")
        ax.scatter([break_even], [be_revenue], color="red", zorder=5)
    ax.scatter([predicted], [predicted * DAYS_PER_MONTH * price], color="green", zorder=5, label="Forecast")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title("Cost-Volume-Profit (Break-Even) Analysis")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_fluctuation(prediction: Dict, path: Path) -> None:
    curves = prediction["fluctuation_curves"]
    labels, values = [], []
    for period in ("weekday", "weekend", "holiday"):
        for point in curves[period]["points"]:
            labels.append(f"{period}\n{point['label']}")
            values.append(point["orders"])
    fig, ax = plt.subplots(figsize=(9, 5))
    colors = ["tab:blue"] * 5 + ["tab:green"] * 2 + ["tab:red"]
    ax.bar(labels, values, color=colors[: len(values)])
    ax.axhline(prediction["predicted_daily_orders"], color="black", linestyle="--", label="Average daily orders")
    ax.set_ylabel("Orders per day")
    ax.set_title("Order Volume Fluctuation by Time Period (STL-based)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _render_markdown(project, results: Dict, prediction: Dict, chart_name: str, fluct_name: str) -> str:
    cr = results["cost_ratios"]
    lines = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("## 1. Project Overview")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city} |")
    add(f"| Area (region) | {project.area} |")
    add(f"| Business circle type | {project.business_circle_type} |")
    add(f"| Longitude / Latitude | {project.longitude:.6f} / {project.latitude:.6f} |")
    add("")
    add("### Category composition")
    add("")
    add("| Category | Proportion |")
    add("| --- | --- |")
    for cat_name, ratio in project.categories.items():
        add(f"| {cat_name} | {ratio:.1%} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("| --- | --- |")
    add(f"| Average daily orders | {results['predicted_daily_orders']:.1f} |")
    add(f"| Customer unit price (after subsidy) | {_money(results['avg_item_price'])} |")
    add(f"| Monthly revenue | {_money(results['monthly_revenue'])} |")
    add(f"| Gross profit margin | {_pct(results['gross_profit_margin'])} |")
    add(f"| Monthly net profit | {_money(results['net_profit'])} |")
    add(f"| Net profit margin | {_pct(results['net_profit_margin'])} |")
    add(f"| Payback period | {_months(results['payback_period_months'])} |")
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    add(f"- Platform subsidy rate: {prediction['platform_subsidy_rate']:.1%}")
    add(f"- Price elasticity coefficient: {prediction['price_elasticity']:.2f}")
    add(f"- Category influence factor: {prediction['category_influence_factor']:.2f}")
    add("")
    add("| Stage | Conversion / Factor | Basis | Output |")
    add("| --- | --- | --- | --- |")
    for stage in prediction["conversion_chain"]:
        add(f"| {stage['stageName']} | {stage['conversionRate']:.4f} | {stage['basis']} | {stage['value']:.2f} |")
    add("")
    add("### Fluctuation curves (STL decomposition)")
    add("")
    add("| Period | Label | Orders per day |")
    add("| --- | --- | --- |")
    for period in ("weekday", "weekend", "holiday"):
        for point in prediction["fluctuation_curves"][period]["points"]:
            add(f"| {period} | {point['label']} | {point['orders']:.2f} |")
    add("")

    add("## 4. Cost Structure")
    add("")
    add("| Fixed cost item | Monthly amount |")
    add("| --- | --- |")
    for item, amount in results["fixed_cost_breakdown"].items():
        add(f"| {item.replace('_', ' ').capitalize()} | {_money(amount)} |")
    add(f"| **Total fixed costs** | **{_money(results['monthly_fixed_costs'])}** |")
    add("")
    add("| Variable cost item | Monthly amount |")
    add("| --- | --- |")
    for item, amount in results["variable_cost_breakdown"].items():
        add(f"| {item.replace('_', ' ').capitalize()} | {_money(amount)} |")
    add(f"| **Total variable costs** | **{_money(results['monthly_variable_costs'])}** |")
    add("")
    add(f"- Ingredient bulk-purchasing discount applied: {results['ingredient_discount']:.1%}")
    add(f"- Delivery subsidy discount applied: {results['delivery_discount']:.1%}")
    add(f"- Unit contribution per order: {_money(results['unit_contribution'])}")
    add(f"- Contribution margin ratio: {_pct(results['contribution_margin_ratio'])}")
    add("")

    add("## 5. Break-Even (Cost-Volume-Profit) Analysis")
    add("")
    be = results["break_even_daily_orders"]
    be_text = "n/a (no positive contribution)" if math.isinf(be) else f"{be:.1f} orders per day"
    be_rev = results["break_even_revenue"]
    be_rev_text = "n/a" if math.isinf(be_rev) else _money(be_rev)
    add(f"- Break-even volume: {be_text}")
    add(f"- Break-even monthly revenue: {be_rev_text}")
    add(f"- Forecast average daily orders: {results['predicted_daily_orders']:.1f}")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    base_net = results["net_profit"]
    add("Impact is the average absolute change in monthly net profit for a +/-10% change in each driver.")
    add("")
    add("| Rank | Factor | Impact on monthly net profit | Share of base net profit |")
    add("| --- | --- | --- | --- |")
    ranking = results.get("sensitivity_analysis", [])
    for rank, (factor, impact) in enumerate(ranking, start=1):
        share = "n/a" if abs(base_net) < 1e-9 else f"{impact / abs(base_net):.1%}"
        add(f"| {rank} | {factor} | {_money(impact)} | {share} |")
    add("")
    add("### Key factors affecting profitability")
    add("")
    for factor, impact in ranking[:3]:
        add(f"- **{factor}**: a 10% change shifts monthly net profit by about {_money(impact)}.")
    add("")

    add("## 7. Benchmark Comparison")
    add("")
    add("| Metric | Value | Benchmark | Status |")
    add("| --- | --- | --- | --- |")
    comparisons = [
        ("gross_profit_margin", results["gross_profit_margin"]),
        ("net_profit_margin", results["net_profit_margin"]),
        ("conversion_rate", project.conversion_rate),
        ("ingredient_cost_ratio", cr["ingredient_cost_ratio"]),
        ("packaging_cost_ratio", cr["packaging_cost_ratio"]),
        ("platform_fee_rate", cr["platform_fee_rate"]),
        ("rent_to_revenue", cr["rent_to_revenue"]),
        ("labor_to_revenue", cr["labor_to_revenue"]),
        ("payback_months", results["payback_period_months"]),
    ]
    for metric, value in comparisons:
        bench = get_benchmark(metric)
        status = "Meets benchmark" if meets_benchmark(metric, value) else "Misses benchmark"
        shown = _months(value) if metric == "payback_months" and math.isinf(value) else (
            f"{value:.1f}" if metric == "payback_months" else _pct(value)
        )
        bench_text = f"{bench.benchmarkValue:g}" if metric == "payback_months" else f"{bench.benchmarkValue:.0%}"
        add(f"| {metric} | {shown} | {bench_text} | {status} |")
    add("")

    add("## 8. Improvement Suggestions")
    add("")
    for index, suggestion in enumerate(results.get("suggestions", []), start=1):
        add(f"{index}. {suggestion}")
    add("")

    add("## 9. Visualizations")
    add("")
    add(f"![Order volume fluctuation]({fluct_name})")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")
    return "\n".join(lines)


def generate_md_report(project, analysis_results) -> str:
    """Write the feasibility report (Markdown) plus charts. Returns the .md file path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, analysis_results))
    if "cost_ratios" not in results:
        results = dict(analyze_costs_and_profits(project, predict_daily_orders(project)), **results)

    prediction = predict_daily_orders(project)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fluct_path = EVALUATION_DIR / f"{project.name}_order_fluctuation_chart.png"
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    _plot_break_even(results, chart_path)
    _plot_fluctuation(prediction, fluct_path)

    markdown = _render_markdown(project, results, prediction, chart_path.name, fluct_path.name)
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
