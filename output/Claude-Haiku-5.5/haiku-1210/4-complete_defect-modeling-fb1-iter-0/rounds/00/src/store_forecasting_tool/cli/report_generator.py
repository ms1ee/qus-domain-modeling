"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    NEVER_BREAK_EVEN,
    NEVER_PAYBACK_MONTHS,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project  # noqa: E402
from ..core.validation import BENCHMARK_RANGES, INDUSTRY_BENCHMARKS  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _with_sensitivity(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(analysis_results)
    if "sensitivity_analysis" not in merged or "suggestions" not in merged:
        merged.update(perform_sensitivity_analysis(project, analysis_results))
    return merged


def _draw_break_even_chart(project: Project, results: Dict[str, Any], path: Path) -> None:
    price = results["avg_item_price"]
    unit_variable = results["unit_variable_cost"]
    fixed_daily = results["monthly_fixed_costs"] / DAYS_PER_MONTH
    orders = results["predicted_daily_orders"]
    break_even = results["break_even_daily_orders"]

    reference = break_even if break_even < NEVER_BREAK_EVEN else orders
    x_max = max(orders, reference) * 1.8 + 1.0
    xs = [x_max * i / 100.0 for i in range(101)]
    revenue = [x * price for x in xs]
    cost = [fixed_daily + x * unit_variable for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Revenue")
    ax.plot(xs, cost, label="Total cost")
    if break_even < NEVER_BREAK_EVEN:
        ax.axvline(break_even, color="red", linestyle="--",
                   label=f"Break-even ({break_even:.1f} orders/day)")
        ax.scatter([break_even], [break_even * price], color="red", zorder=5)
    ax.scatter([orders], [orders * price], color="green", zorder=5,
               label=f"Forecast ({orders:.1f} orders/day)")
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Daily amount")
    ax.set_title(f"Break-even analysis - {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _build_markdown(project: Project, results: Dict[str, Any], chart_name: str) -> str:
    feasible = (
        results["net_profit"] > 0
        and results["payback_period_months"] <= 36
        and results["predicted_daily_orders"] >= results["break_even_daily_orders"]
    )
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Coordinates | {project.latitude}, {project.longitude} |")
    add("")
    add("### Category composition")
    add("")
    add("| Category | Proportion |")
    add("| --- | --- |")
    for name, ratio in project.categories.items():
        add(f"| {name} | {ratio:.2%} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("| --- | --- |")
    add(f"| Average daily order volume | {results['predicted_daily_orders']:.2f} |")
    add(f"| Customer unit price (after subsidy) | {_money(results['avg_item_price'])} |")
    add(f"| Gross profit margin | {results['gross_profit_margin']:.2%} |")
    add(f"| Monthly net profit | {_money(results['net_profit'])} |")
    payback = results["payback_period_months"]
    payback_text = "never pays back" if payback >= NEVER_PAYBACK_MONTHS else f"{payback:.1f} months"
    add(f"| Payback period | {payback_text} |")
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    add(f"- Subsidy rate: {results['subsidy_rate']:.2%}")
    add(f"- Price elasticity coefficient: {results['price_elasticity']:.2f}")
    add(f"- Category influence factor: {results['category_influence_factor']:.2f}")
    add("")
    add("| Day type | Multiplier | Peak hour | Peak orders |")
    add("| --- | --- | --- | --- |")
    for day_type, curve in results.get("demand_curves", {}).items():
        if not curve:
            continue
        peak_hour = max(range(len(curve)), key=lambda h: curve[h])
        multiplier = results.get("day_type_multipliers", {}).get(day_type, 0.0)
        add(f"| {day_type} | {multiplier:.3f} | {peak_hour:02d}:00 | {curve[peak_hour]:.2f} |")
    add("")

    add("## 4. Cost Structure")
    add("")
    add("| Item | Type | Monthly amount |")
    add("| --- | --- | --- |")
    behaviour = {
        "ingredient": "variable", "packaging": "variable", "commission": "variable",
        "platform_fee": "variable", "rent": "fixed", "labor": "fixed",
        "marketing": "fixed", "depreciation": "fixed",
    }
    for item, amount in results["cost_breakdown"].items():
        add(f"| {item} | {behaviour.get(item, '')} | {_money(amount)} |")
    add("")
    add(f"- Unit contribution: {_money(results['unit_contribution'])}")
    add(f"- Contribution margin ratio: {results['contribution_margin_ratio']:.2%}")
    add("")
    add("### Category contribution (monthly)")
    add("")
    add("| Category | Contribution |")
    add("| --- | --- |")
    for name, amount in results.get("category_contribution", {}).items():
        add(f"| {name} | {_money(amount)} |")
    add("")

    add("### Benchmark comparison")
    add("")
    add("| Metric | Project value | Industry range | Status |")
    add("| --- | --- | --- | --- |")
    for metric, (low, high) in BENCHMARK_RANGES.items():
        value = getattr(project, metric)
        status = "within range" if low <= value <= high else "outside range"
        add(f"| {metric} | {value:.4f} | {low:.2f}-{high:.2f} "
            f"(benchmark {INDUSTRY_BENCHMARKS[metric].value:.2f}) | {status} |")
    add("")

    add("## 5. Break-even Analysis")
    add("")
    be = results["break_even_daily_orders"]
    be_text = "not reachable (non-positive unit contribution)" if be >= NEVER_BREAK_EVEN else f"{be:.2f} orders/day"
    add(f"- Break-even daily orders: {be_text}")
    add(f"- Forecast daily orders: {results['predicted_daily_orders']:.2f}")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    add("Impact is the relative change in monthly net profit when each factor rises by 10%.")
    add("")
    add("| Rank | Factor | Impact |")
    add("| --- | --- | --- |")
    for rank, (name, impact) in enumerate(results.get("sensitivity_analysis", []), start=1):
        add(f"| {rank} | {name} | {impact:.2%} |")
    add("")

    add("## 7. Suggestions")
    add("")
    for suggestion in results.get("suggestions", []):
        add(f"- {suggestion}")
    add("")

    add("## 8. Conclusion")
    add("")
    if feasible:
        add("**FEASIBLE**: positive net profit, payback within 36 months, and forecast volume above break-even.")
    else:
        add("**NEEDS REVIEW**: at least one of net profit > 0, payback <= 36 months, or forecast volume "
            "above break-even is not met.")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Generate a Markdown feasibility report and break-even chart.

    The chart is written to ``EVALUATION_DIR / f"{project.name}_break_even_chart.png"``.
    Returns the path of the written ``.md`` file as a string.
    """
    results = _with_sensitivity(project, analysis_results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    chart_name = f"{project.name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    _draw_break_even_chart(project, results, chart_path)

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(_build_markdown(project, results, chart_name), encoding="utf-8")
    return str(report_path)
