"""Markdown feasibility reports and break-even charts."""

from __future__ import annotations

import math
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    analyze_costs_and_profits,
    break_even_scenarios,
    compute_cost_structure,
    describe_payback,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.validation import BENCHMARKS, check_benchmark  # noqa: E402

# cli/ -> store_forecasting_tool/ -> src/ -> task root
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _safe_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", str(name))


def _orders(results: Dict) -> float:
    if "predicted_daily_orders" in results:
        return float(results["predicted_daily_orders"])
    return float(results.get("average_daily_orders", 0.0))


def _draw_break_even_chart(project, results: Dict) -> Path:
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    orders = _orders(results)
    break_even = float(results.get("break_even_daily_orders", float("inf")))

    max_orders = max(orders * 1.8, 10.0)
    if not math.isinf(break_even):
        max_orders = max(max_orders, break_even * 1.3)
    xs = np.linspace(0.0, max_orders, 60)

    revenue = []
    total_cost = []
    for x in xs:
        cost = compute_cost_structure(project, float(x))
        revenue.append(cost["monthly_revenue"])
        total_cost.append(cost["monthly_revenue"] - cost["monthly_net_profit"])

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue")
    ax.plot(xs, total_cost, label="Total monthly cost")
    ax.axvline(orders, color="green", linestyle="--", label=f"Predicted volume ({orders:.0f} orders/day)")
    if not math.isinf(break_even):
        ax.axvline(break_even, color="red", linestyle=":", label=f"Break-even ({break_even:.0f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Amount per month")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()

    chart_path = EVALUATION_DIR / f"{_safe_name(project.name)}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _benchmark_rows(project) -> List[str]:
    rows = [
        "| Metric | Value | Typical range | Industry standard |",
        "|---|---|---|---|",
    ]
    values = {
        "conversion_rate": project.conversion_rate,
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": project.platform_fee_rate,
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity_coefficient": project.price_elasticity_coefficient,
    }
    for metric, value in values.items():
        bench = BENCHMARKS[metric]
        rows.append(
            f"| {metric} | {value:g} | {bench.min_value:g} - {bench.max_value:g} | {bench.industry_standard:g} |"
        )
    return rows


def _build_markdown(project, results: Dict, prediction: Dict, chart_name: str) -> str:
    orders = _orders(results)
    payback = float(results.get("payback_period_months", float("inf")))
    break_even = float(results.get("break_even_daily_orders", float("inf")))
    be_text = "not reachable" if math.isinf(break_even) else f"{break_even:.1f}"
    scenarios = break_even_scenarios(project, orders)
    sensitivity = results.get("sensitivity_analysis", [])
    suggestions = results.get("suggestions", [])

    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"_Generated at {datetime.now():%Y-%m-%d %H:%M:%S}_")
    lines.append("")
    lines.append("## 1. Store Overview")
    lines.append("")
    lines.append(f"- City: {project.city}")
    lines.append(f"- Region: {project.area}")
    lines.append(f"- Business district type: {project.business_circle_type}")
    lines.append(f"- Coordinates: ({project.latitude:.6f}, {project.longitude:.6f})")
    lines.append("")
    lines.append("### Category composition")
    lines.append("")
    lines.append("| Category | Proportion |")
    lines.append("|---|---|")
    for category, ratio in project.categories.items():
        lines.append(f"| {category} | {ratio:.1%} |")
    lines.append("")
    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value | Unit |")
    lines.append("|---|---|---|")
    lines.append(f"| Average daily orders | {orders:.1f} | orders/day |")
    lines.append(f"| Customer unit price | {results['customer_unit_price']:.2f} | per order |")
    lines.append(f"| Gross profit margin | {results['gross_profit_margin']:.1%} | % of revenue |")
    lines.append(f"| Monthly revenue | {results['monthly_revenue']:,.2f} | per month |")
    lines.append(f"| Net profit | {results['net_profit']:,.2f} | per month |")
    lines.append(f"| Payback period | {describe_payback(payback)} | months |")
    lines.append(f"| Break-even order volume | {be_text} | orders/day |")
    lines.append("")
    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    lines.append(f"- Location factor: {prediction.get('location_factor', 1.0):.2f}")
    lines.append(f"- Exposure: {prediction.get('exposure', 0.0):.1f} customers/day")
    lines.append(f"- In-store conversion rate: {prediction.get('in_store_conversion_rate', 0.0):.1%}")
    lines.append(f"- Order conversion rate: {prediction.get('order_conversion_rate', 0.0):.1%}")
    lines.append(f"- Platform subsidy rate: {prediction.get('subsidy_rate', 0.0):.1%}")
    lines.append(f"- Price elasticity coefficient: {prediction.get('price_elasticity_coefficient', 0.0):g}")
    lines.append(f"- Category influence factor: {prediction.get('category_influence_factor', 1.0):g}")
    lines.append("")
    curves = prediction.get("demand_curves", {})
    if curves:
        lines.append("### Demand fluctuation curves (STL-style decomposition)")
        lines.append("")
        lines.append("| Period | Expected daily orders | Trend | Seasonal | Residual |")
        lines.append("|---|---|---|---|---|")
        for period, curve in curves.items():
            lines.append(
                f"| {period} | {curve['expectedDailyOrders']:.1f} | {curve['trendComponent']:.1f} | "
                f"{curve['seasonalComponent']:.2f} | {curve['residualComponent']:.2f} |"
            )
        lines.append("")
    lines.append("## 4. Cost Structure")
    lines.append("")
    lines.append("| Item | Type | Monthly amount |")
    lines.append("|---|---|---|")
    lines.append(f"| Rent | Fixed | {project.monthly_rent:,.2f} |")
    lines.append(f"| Core personnel salaries | Fixed | {project.monthly_labor_cost:,.2f} |")
    lines.append(f"| Promotional expenses | Fixed | {project.monthly_marketing_cost:,.2f} |")
    lines.append(f"| Equipment depreciation | Fixed | {results.get('monthly_fixed_cost', 0.0) - project.monthly_rent - project.monthly_labor_cost - project.monthly_marketing_cost:,.2f} |")
    lines.append(f"| Ingredients + packaging | Variable | {results['monthly_revenue'] * (results['variable_cost_ratio'] - project.commission_rate - max(0.0, project.platform_fee_rate - results['platform_fee_rebate'])):,.2f} |")
    lines.append(f"| Commissions + platform fees | Variable | {results['monthly_revenue'] * (project.commission_rate + max(0.0, project.platform_fee_rate - results['platform_fee_rebate'])):,.2f} |")
    lines.append("")
    lines.append(f"- Ingredient bulk-purchase discount applied: {results['ingredient_discount']:.1%}")
    lines.append(f"- Delivery subsidy platform fee rebate applied: {results['platform_fee_rebate']:.1%}")
    lines.append(f"- Contribution per order: {results['contribution_per_order']:.2f}")
    lines.append("")
    lines.append("## 5. Break-even Analysis")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")
    lines.append("| Scenario | Daily orders | Monthly revenue | Monthly net profit | Profitable |")
    lines.append("|---|---|---|---|---|")
    for row in scenarios:
        lines.append(
            f"| {row['scenario']} | {row['daily_orders']:.1f} | {row['monthly_revenue']:,.2f} | "
            f"{row['monthly_net_profit']:,.2f} | {'Yes' if row['profitable'] else 'No'} |"
        )
    lines.append("")
    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    lines.append("Net profit swing when each factor changes by +/-10% (ranked by absolute impact).")
    lines.append("")
    lines.append("| Rank | Factor | Net profit swing |")
    lines.append("|---|---|---|")
    for rank, (factor, impact) in enumerate(sensitivity, start=1):
        lines.append(f"| {rank} | {factor} | {impact:,.2f} |")
    lines.append("")
    lines.append("## 7. Benchmark Comparison")
    lines.append("")
    lines.extend(_benchmark_rows(project))
    lines.append("")
    lines.append("## 8. Suggestions")
    lines.append("")
    for suggestion in suggestions:
        lines.append(f"- {suggestion}")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project, analysis_results) -> str:
    """Write a Markdown feasibility report and break-even chart; return the .md file path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))
    if "customer_unit_price" not in results or "monthly_revenue" not in results:
        results.update(analyze_costs_and_profits(project, results))

    prediction = predict_daily_orders(project)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    chart_path = _draw_break_even_chart(project, results)
    content = _build_markdown(project, results, prediction, chart_path.name)

    md_path = EVALUATION_DIR / f"{_safe_name(project.name)}_feasibility_report.md"
    md_path.write_text(content, encoding="utf-8")
    return str(md_path)
