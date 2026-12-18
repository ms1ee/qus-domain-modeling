"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import monthly_cost_breakdown, perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import PARAMETER_ORDER, Project  # noqa: E402
from ..core.validation import check_benchmarks  # noqa: E402
from ..paths import EVALUATION_DIR  # noqa: E402


def _money(value: float) -> str:
    if math.isinf(value):
        return "Not achievable"
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _months(value: float) -> str:
    if math.isinf(value):
        return "Never pays back"
    return f"{value:.1f} months"


def _orders(value: float) -> str:
    if math.isinf(value):
        return "Not achievable"
    return f"{value:.1f}"


def _key_factors(ranking: List[Tuple[str, float]]) -> List[Tuple[str, float]]:
    """Top sensitivity factors (at least three), listed in parameter entry order."""
    top = ranking[: max(3, min(5, len(ranking)))]
    order = {name: index for index, name in enumerate(PARAMETER_ORDER)}
    return sorted(top, key=lambda item: order.get(item[0], len(order)))


def save_break_even_chart(project: Project, results: Dict[str, Any]) -> Path:
    """Draw monthly revenue and total cost against daily order volume."""
    price = float(results["avg_item_price"])
    current = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    upper = max(current * 2.0, 10.0)
    if math.isfinite(break_even):
        upper = max(upper, break_even * 1.5)
    steps = 60
    volumes = [upper * i / steps for i in range(steps + 1)]
    revenue_curve = [monthly_cost_breakdown(project, v, price)["revenue"] for v in volumes]
    cost_curve = [monthly_cost_breakdown(project, v, price)["total_cost"] for v in volumes]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(volumes, revenue_curve, label="Monthly revenue", color="tab:blue")
    ax.plot(volumes, cost_curve, label="Monthly total cost", color="tab:red")
    if math.isfinite(break_even):
        ax.axvline(
            break_even,
            linestyle="--",
            color="gray",
            label=f"Break-even: {break_even:.1f} orders/day",
        )
    current_revenue = monthly_cost_breakdown(project, current, price)["revenue"]
    ax.scatter([current], [current_revenue], color="green", zorder=5,
               label=f"Forecast: {current:.1f} orders/day")

    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"{project.name} break-even analysis")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _build_markdown(
    project: Project,
    results: Dict[str, Any],
    breakdown: Dict[str, float],
    warnings: List[str],
) -> str:
    lines: List[str] = []
    add = lines.append
    daily = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    ranking: List[Tuple[str, float]] = list(results["sensitivity_analysis"])
    suggestions: List[str] = list(results["suggestions"])

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    add("")

    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("|---|---|")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Coordinates (longitude, latitude) | {project.longitude:.6f}, {project.latitude:.6f} |")
    add(f"| List item price | {project.avg_item_price:,.2f} |")
    add(f"| Platform subsidy rate | {_pct(project.platform_subsidy_rate)} |")
    add(f"| Price elasticity coefficient | {project.price_elasticity:.2f} |")
    add(f"| Category influence factor | {project.category_influence_factor:.2f} |")
    add("")

    add("## 2. Category Composition")
    add("")
    add("| Category | Proportion | Daily contribution |")
    add("|---|---|---|")
    contribution = results.get("contribution_by_category", {})
    for name, share in project.categories.items():
        daily_contribution = contribution.get(name, {}).get("daily_contribution", 0.0)
        add(f"| {name} | {_pct(share)} | {daily_contribution:,.2f} |")
    if not project.categories:
        add("| (none given) | - | - |")
    add("")

    add("## 3. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("|---|---|")
    add(f"| Average daily order volume | {daily:.1f} orders |")
    add(f"| Customer unit price | {float(results['avg_item_price']):,.2f} |")
    add(f"| Gross profit margin | {_pct(float(results['gross_profit_margin']))} |")
    add(f"| Net profit (monthly) | {float(results['net_profit']):,.2f} |")
    add(f"| Payback period | {_months(float(results['payback_period_months']))} |")
    add("")

    add("## 4. Monthly Cost Structure")
    add("")
    add("| Cost item | Monthly amount | Behaviour |")
    add("|---|---|---|")
    add(f"| Ingredients | {breakdown['ingredient_cost']:,.2f} | Variable |")
    add(f"| Packaging | {breakdown['packaging_cost']:,.2f} | Variable |")
    add(f"| Platform commission | {breakdown['commission_cost']:,.2f} | Variable |")
    add(f"| Platform service fee | {breakdown['platform_fee_cost']:,.2f} | Variable |")
    add(f"| Rent | {breakdown['rent']:,.2f} | Fixed |")
    add(f"| Core personnel salaries | {breakdown['labor_cost']:,.2f} | Fixed |")
    add(f"| Promotion and marketing | {breakdown['marketing_cost']:,.2f} | Fixed |")
    add(f"| Equipment depreciation | {breakdown['depreciation']:,.2f} | Fixed |")
    add(f"| **Total cost** | **{breakdown['total_cost']:,.2f}** | - |")
    add("")

    add("## 5. Break-even Analysis")
    add("")
    add("| Metric | Value |")
    add("|---|---|")
    add(f"| Forecast average daily orders | {daily:.1f} |")
    add(f"| Break-even average daily orders | {_orders(break_even)} |")
    if math.isfinite(break_even) and daily > 0:
        margin = (daily - break_even) / daily
        add(f"| Safety margin | {_pct(margin)} |")
    else:
        add("| Safety margin | Not achievable |")
    add(f"| Forecast monthly revenue | {float(results['monthly_revenue']):,.2f} |")
    add(f"| Break-even monthly revenue | {_money(float(results['break_even_monthly_revenue']))} |")
    add(f"| Contribution per order | {float(results['contribution_per_order']):,.2f} |")
    add(f"| Fixed costs per month | {float(results['fixed_costs_monthly']):,.2f} |")
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    add("Impact degree is the swing in monthly net profit when a parameter moves by +/-10%, "
        "relative to the base net profit magnitude.")
    add("")
    add("| Rank | Parameter | Impact degree |")
    add("|---|---|---|")
    for rank, (name, impact) in enumerate(ranking, start=1):
        add(f"| {rank} | {name} | {_pct(impact)} |")
    add("")

    add("## 7. Key Profitability Factors")
    add("")
    add("Listed in the order in which the parameters are entered.")
    add("")
    add("| No. | Parameter | Impact degree |")
    add("|---|---|---|")
    for index, (name, impact) in enumerate(_key_factors(ranking), start=1):
        add(f"| {index} | {name} | {_pct(impact)} |")
    add("")

    add("## 8. Benchmark and Consistency Checks")
    add("")
    if warnings:
        for warning in warnings:
            add(f"- {warning}")
    else:
        add("- All key metrics are within industry benchmark ranges.")
    add("")

    add("## 9. Improvement Suggestions")
    add("")
    for index, suggestion in enumerate(suggestions, start=1):
        add(f"{index}. {suggestion}")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the Markdown feasibility report and break-even chart.

    ``analysis_results`` is the ``analyze_costs_and_profits`` output, with or
    without the ``perform_sensitivity_analysis`` keys merged in. Returns the
    path of the written ``.md`` file.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    save_break_even_chart(project, results)

    breakdown = monthly_cost_breakdown(
        project,
        float(results["predicted_daily_orders"]),
        float(results["avg_item_price"]),
    )
    warnings = check_benchmarks(project)
    markdown = _build_markdown(project, results, breakdown, warnings)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    with open(report_path, "w", encoding="utf-8") as handle:
        handle.write(markdown)
    return str(report_path)
