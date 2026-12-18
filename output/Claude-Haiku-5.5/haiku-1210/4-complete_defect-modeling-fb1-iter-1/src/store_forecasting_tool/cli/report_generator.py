"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    NO_PAYBACK,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validation import consistency_warnings, evaluate_benchmarks  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def generate_md_report(project: Project, analysis_results: Mapping[str, Any]) -> str:
    """Write the feasibility report (Markdown) and break-even chart; return the .md path."""
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _draw_break_even_chart(results, chart_path)

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    text = _build_markdown(project, results, prediction, chart_path.name)
    report_path.write_text(text, encoding="utf-8")
    return str(report_path)


def _draw_break_even_chart(results: Mapping[str, Any], chart_path: Path) -> None:
    price = float(results["avg_item_price"])
    fixed = float(results["monthly_fixed_costs"])
    var_ratio = float(results["variable_cost_ratio"])
    predicted = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    upper = max(predicted * 2.0, break_even * 1.5 if break_even > 0 else 0.0, 10.0)
    steps = 100
    xs = [upper * i / steps for i in range(steps + 1)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    total_cost = [fixed + r * var_ratio for r in revenue]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, total_cost, label="Monthly total cost", color="tab:orange")
    if break_even > 0:
        ax.axvline(break_even, color="red", linestyle="--",
                   label=f"Break-even: {break_even:.1f} orders/day")
    for factor in (0.7, 1.0, 1.3):
        orders = predicted * factor
        rev = orders * DAYS_PER_MONTH * price
        cost = fixed + rev * var_ratio
        ax.scatter([orders], [rev], color="green" if rev >= cost else "grey", zorder=3)
        ax.annotate(f"{int(factor * 100)}% scenario", (orders, rev),
                    textcoords="offset points", xytext=(5, 5))
    ax.set_title("Break-even analysis under different order volume scenarios")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("CNY per month")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)


def _verdict(results: Mapping[str, Any]) -> str:
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    if net > 0 and 0 <= payback <= 36:
        return "Feasible"
    if net > 0:
        return "Feasible with caution (payback longer than 36 months)"
    return "Not feasible under current assumptions"


def _fmt_payback(value: float) -> str:
    return f"{value:.1f} months" if value >= 0 else "Not recoverable under current assumptions"


def _build_markdown(project: Project, results: Mapping[str, Any],
                    prediction: Mapping[str, Any], chart_name: str) -> str:
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}")
    add("")
    add(f"**Verdict:** {_verdict(results)}")
    add("")

    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("|---|---|")
    categories = ", ".join(f"{name} {ratio:.0%}" for name, ratio in project.categories.items())
    for item, value in (
        ("City", project.city),
        ("Region", project.area),
        ("Business district type", project.business_circle_type),
        ("Longitude", f"{project.longitude}"),
        ("Latitude", f"{project.latitude}"),
        ("Category composition", categories),
    ):
        add(f"| {item} | {value} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("|---|---|")
    add(f"| Average daily orders | {results['predicted_daily_orders']:.2f} |")
    add(f"| Customer unit price (after subsidy) | {results['avg_item_price']:.2f} CNY |")
    add(f"| Gross profit margin | {results['gross_profit_margin']:.2%} |")
    add(f"| Net profit (monthly) | {results['net_profit']:,.2f} CNY |")
    add(f"| Payback period | {_fmt_payback(float(results['payback_period_months']))} |")
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    add("| Stage | Value |")
    add("|---|---|")
    add(f"| Exposure (location factor {prediction['location_factor']:.2f}) | {prediction['exposure']:.1f} |")
    add(f"| In-store conversion rate | {prediction['in_store_conversion_rate']:.2%} |")
    add(f"| Order conversion rate | {prediction['order_conversion_rate']:.2%} |")
    add(f"| Platform subsidy rate | {prediction['subsidy_rate']:.2%} |")
    add(f"| Price elasticity coefficient | {prediction['price_elasticity']:.2f} |")
    add("")
    add("Daily order fluctuation curves (CNY-independent order counts):")
    add("")
    add("| Period | Daily orders |")
    add("|---|---|")
    for period, values in prediction["fluctuation_curves"].items():
        add(f"| {period} | {', '.join(f'{v:.1f}' for v in values)} |")
    add("")

    add("## 4. Cost Structure")
    add("")
    add("| Cost item | Type | Monthly amount (CNY) |")
    add("|---|---|---|")
    for name, item in results["cost_breakdown"].items():
        add(f"| {name} | {item['type']} | {item['amount']:,.2f} |")
    add("")
    add(f"- Ingredient tier: {results['ingredient_tier']}")
    add(f"- Delivery tier: {results['delivery_tier']}")
    add(f"- Monthly revenue: {results['monthly_revenue']:,.2f} CNY")
    add(f"- Variable cost ratio: {results['variable_cost_ratio']:.2%}")
    add(f"- Unit contribution per order: {results['unit_contribution']:.2f} CNY")
    add("")

    add("## 5. Break-even Analysis")
    add("")
    be_orders = float(results["break_even_daily_orders"])
    be_revenue = float(results["break_even_revenue"])
    add("| Metric | Value |")
    add("|---|---|")
    add(f"| Break-even daily orders | {be_orders:.2f} |" if be_orders >= 0 else "| Break-even daily orders | Not reachable |")
    add(f"| Break-even monthly revenue | {be_revenue:,.2f} CNY |" if be_revenue >= 0 else "| Break-even monthly revenue | Not reachable |")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    add("Impact on monthly net profit of a 10% change in each factor (ranked by absolute impact):")
    add("")
    add("| Rank | Factor | Net profit impact (CNY) |")
    add("|---|---|---|")
    for rank, (factor, impact) in enumerate(results["sensitivity_analysis"], start=1):
        add(f"| {rank} | {factor} | {float(impact):+,.2f} |")
    add("")

    add("## 7. Benchmark Comparison")
    add("")
    add("| Metric | Value | Industry benchmark | Status |")
    add("|---|---|---|---|")
    metrics = {
        "gross_profit_margin": results["gross_profit_margin"],
        "net_profit_margin": results["net_profit_margin"],
        "ingredient_cost_ratio": results["ingredient_cost_ratio"],
        "packaging_cost_ratio": results["packaging_cost_ratio"],
        "labor_cost_ratio": results["labor_cost_ratio"],
        "rent_cost_ratio": results["rent_cost_ratio"],
        "payback_period_months": results["payback_period_months"],
    }
    for row in evaluate_benchmarks(metrics):
        value = row["value"]
        shown = f"{value:.2f}" if row["metric"] == "payback_period_months" else f"{value:.2%}"
        if row["metric"] == "payback_period_months" and value < 0:
            shown = "n/a"
        industry = (f"{row['industry_value']:.1f} months" if row["metric"] == "payback_period_months"
                    else f"{row['industry_value']:.0%}")
        add(f"| {row['metric']} | {shown} | {industry} | {row['status']} |")
    add("")

    add("## 8. Data Consistency Warnings")
    add("")
    warnings = consistency_warnings(project)
    if warnings:
        for warning in warnings:
            add(f"- {warning}")
    else:
        add("- No consistency warnings.")
    add("")

    add("## 9. Suggestions")
    add("")
    for suggestion in results["suggestions"]:
        add(f"- {suggestion}")
    add("")

    return "\n".join(lines)
