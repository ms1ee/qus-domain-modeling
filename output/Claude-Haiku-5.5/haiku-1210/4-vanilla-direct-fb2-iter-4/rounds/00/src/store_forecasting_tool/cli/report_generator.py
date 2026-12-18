"""Markdown feasibility report and matplotlib chart generation."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.constants import (  # noqa: E402
    BENCHMARKS,
    MAX_PAYBACK_MONTHS,
    OPERATING_DAYS_PER_MONTH,
    WEEKDAY_NAMES,
)

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _payback_text(value: float) -> str:
    if math.isfinite(value):
        return f"{value:.1f} months"
    return "Never (no positive monthly net profit)"


def _break_even_text(value: float) -> str:
    if math.isfinite(value):
        return f"{value:.1f} orders/day"
    return "Not reachable (non-positive contribution margin)"


def _plot_break_even(results: Dict, chart_path: Path) -> None:
    orders = float(results["predicted_daily_orders"])
    price = float(results["avg_item_price"])
    fixed = float(results["monthly_fixed_costs"])
    contribution = float(results["contribution_margin_per_order"])
    break_even = float(results["break_even_daily_orders"])

    max_x = max(orders * 2.0, break_even * 2.0 if math.isfinite(break_even) else 0.0, 50.0)
    xs = [max_x * i / 100.0 for i in range(101)]
    revenue = [x * price * OPERATING_DAYS_PER_MONTH for x in xs]
    total_cost = [fixed + x * (price - contribution) * OPERATING_DAYS_PER_MONTH for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, total_cost, label="Monthly total cost", color="tab:orange")
    if math.isfinite(break_even):
        ax.scatter([break_even], [break_even * price * OPERATING_DAYS_PER_MONTH],
                   color="red", zorder=5,
                   label=f"Break-even ({break_even:.1f} orders/day)")
    ax.axvline(orders, linestyle="--", color="gray",
               label=f"Predicted orders ({orders:.1f}/day)")
    ax.set_title("Cost-Volume-Profit (Break-even) Analysis")
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Monthly amount (currency)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)


def _plot_fluctuation(prediction: Dict, chart_path: Path) -> None:
    dates = prediction["sample_dates"]
    orders = prediction["sample_daily_orders"]
    weekly = prediction["weekly_profile"]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 8))
    ax1.plot(range(len(orders)), orders, marker="o", color="tab:green")
    step = max(1, len(dates) // 7)
    ax1.set_xticks(list(range(0, len(dates), step)))
    ax1.set_xticklabels([dates[i][5:] for i in range(0, len(dates), step)], rotation=45)
    ax1.set_title("Daily Order Fluctuation (first 4 weeks)")
    ax1.set_ylabel("Orders/day")
    ax1.grid(True, alpha=0.3)

    ax2.bar(WEEKDAY_NAMES, weekly, color="tab:purple")
    ax2.set_title("Average Orders by Day of Week (STL seasonal-trend)")
    ax2.set_ylabel("Orders/day")
    ax2.grid(True, axis="y", alpha=0.3)

    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)


def _verdict(results: Dict) -> str:
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    if net > 0 and math.isfinite(payback) and payback <= MAX_PAYBACK_MONTHS:
        return ("FEASIBLE - the store is profitable and recovers its investment within "
                f"{MAX_PAYBACK_MONTHS} months.")
    if net > 0:
        return ("CONDITIONALLY FEASIBLE - the store is profitable, but the payback period "
                "is longer than the benchmark.")
    return "NOT FEASIBLE under current assumptions - monthly net profit is not positive."


def _build_markdown(project, prediction: Dict, results: Dict,
                    chart_name: str, fluct_name: str) -> str:
    lines = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("## 1. Store Overview")
    add("")
    add("| Item | Value |")
    add("|---|---|")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Coordinates (lon, lat) | {project.longitude:.4f}, {project.latitude:.4f} |")
    add("")
    add("Category composition:")
    add("")
    add("| Category | Share |")
    add("|---|---|")
    for name, ratio in project.categories.items():
        add(f"| {name} | {ratio:.1%} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| Indicator | Value |")
    add("|---|---|")
    add(f"| Average daily orders | {results['predicted_daily_orders']:.1f} |")
    add(f"| Customer unit price (after subsidy) | {_money(results['avg_item_price'])} |")
    add(f"| Gross profit margin | {results['gross_profit_margin']:.1%} |")
    add(f"| Monthly net profit | {_money(results['net_profit'])} |")
    add(f"| Payback period | {_payback_text(results['payback_period_months'])} |")
    add(f"| Break-even orders | {_break_even_text(results['break_even_daily_orders'])} |")
    add("")
    add("### Order prediction chain")
    add("")
    add("| Stage | Value |")
    add("|---|---|")
    add(f"| Exposure factor (location) | {prediction['exposure_factor']:.2f} |")
    add(f"| Exposed customers/day | {prediction['exposed_customers']:.1f} |")
    add(f"| Category match score | {prediction['category_match_score']:.2f} |")
    add(f"| In-store conversion rate | {prediction['in_store_conversion_rate']:.1%} |")
    add(f"| Order conversion rate | {prediction['order_conversion_rate']:.1%} |")
    add(f"| Platform subsidy rate | {prediction['platform_subsidy_rate']:.1%} |")
    add(f"| Price elasticity | {prediction['price_elasticity']:.2f} |")
    add(f"| Category influence factor | {prediction['category_influence_factor']:.2f} |")
    add("")

    add("## 3. Order Volume Fluctuation")
    add("")
    curves = prediction["fluctuation_curves"]
    add("| Period type | Average orders/day |")
    add("|---|---|")
    add(f"| Weekday | {curves['weekday']:.1f} |")
    add(f"| Weekend | {curves['weekend']:.1f} |")
    add(f"| Holiday | {curves['holiday']:.1f} |")
    add("")
    add(f"![Order fluctuation chart]({fluct_name})")
    add("")

    add("## 4. Break-even Analysis")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")
    add("| Cost item | Monthly amount |")
    add("|---|---|")
    add(f"| Monthly revenue | {_money(results['monthly_revenue'])} |")
    add(f"| Monthly variable costs | {_money(results['monthly_variable_costs'])} |")
    add(f"| Monthly fixed costs | {_money(results['monthly_fixed_costs'])} |")
    add(f"| Contribution margin per order | {_money(results['contribution_margin_per_order'])} |")
    add("")
    tiers = results.get("applied_tiers", [])
    if tiers:
        add("Applied tiered cost structures:")
        for tier in tiers:
            add(f"- {tier}")
        add("")

    add("## 5. Sensitivity Ranking")
    add("")
    add("Change in monthly net profit when each factor rises by 10%, ranked by degree of impact:")
    add("")
    add("| Rank | Factor | Impact on monthly net profit |")
    add("|---|---|---|")
    sensitivity = results.get("sensitivity_analysis", [])
    for rank, (factor, impact) in enumerate(sensitivity, start=1):
        add(f"| {rank} | {factor} | {_money(impact)} |")
    add("")

    add("## 6. Key Profit Drivers")
    add("")
    for factor, impact in sensitivity[:3]:
        direction = "increases" if impact > 0 else "decreases"
        add(f"- **{factor}**: a 10% rise {direction} monthly net profit by {_money(abs(impact))}.")
    add("")

    add("## 7. Optimization Suggestions")
    add("")
    for idx, suggestion in enumerate(results.get("suggestions", []), start=1):
        add(f"{idx}. {suggestion}")
    add("")

    add("## 8. Feasibility Conclusion")
    add("")
    add(_verdict(results))
    add("")
    return "\n".join(lines)


def generate_md_report(project, analysis_results: dict) -> str:
    """Generate the feasibility report and charts.

    ``analysis_results`` may already contain the sensitivity keys; if not, they
    are computed and merged. Returns the path (as string) of the written
    Markdown file. The break-even chart is written to
    ``EVALUATION_DIR / f"{project.name}_break_even_chart.png"``.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fluct_path = EVALUATION_DIR / f"{project.name}_order_fluctuation.png"
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    _plot_break_even(results, chart_path)
    _plot_fluctuation(prediction, fluct_path)

    markdown = _build_markdown(project, prediction, results,
                               chart_path.name, fluct_path.name)
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
