"""Markdown feasibility report generation with a break-even chart."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import DAYS_PER_MONTH, perform_sensitivity_analysis  # noqa: E402
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validation import benchmark_value  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _fmt_payback(months: float) -> str:
    if not math.isfinite(months):
        return "Never (does not pay back)"
    return f"{months:.1f} months"


def _fmt_orders(orders: float) -> str:
    if not math.isfinite(orders):
        return "N/A (no positive contribution)"
    return f"{orders:.1f}"


def _verdict(results: Dict[str, Any]) -> str:
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    target = benchmark_value("payback_period_months")
    if net <= 0:
        return "Not feasible under current assumptions"
    if math.isfinite(payback) and payback <= target:
        return "Feasible"
    return "Feasible with caution (payback exceeds benchmark)"


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _render_break_even_chart(results: Dict[str, Any], path: Path) -> None:
    """Plot monthly net profit against average daily orders with break-even markers."""
    contribution_monthly = float(results["contribution_per_order"]) * DAYS_PER_MONTH
    fixed = float(results["fixed_costs_monthly"])
    current = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    finite_break_even = math.isfinite(break_even)

    upper = max(current * 1.6, break_even * 1.4 if finite_break_even else current * 2.0, 10.0)
    xs = [upper * index / 199.0 for index in range(200)]
    ys = [contribution_monthly * x - fixed for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, ys, color="#1f77b4", label="Monthly net profit")
    ax.axhline(0, color="gray", linewidth=1)
    if finite_break_even:
        ax.axvline(break_even, color="red", linestyle="--", label=f"Break-even: {break_even:.1f} orders/day")
    ax.axvline(current, color="green", linestyle=":", label=f"Forecast: {current:.1f} orders/day")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit")
    ax.set_title("Break-even analysis")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _build_markdown(
    project: Project, results: Dict[str, Any], prediction: Dict[str, Any], chart_name: str
) -> str:
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Report: {project.name}")
    add("")
    add(f"*Generated at {datetime.now():%Y-%m-%d %H:%M:%S}*")
    add("")

    add("## 1. Store Profile")
    add("")
    lines += _table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Area / region", project.area],
            ["Business circle type", project.business_circle_type],
            ["Coordinates (longitude, latitude)", f"{project.longitude:.6f}, {project.latitude:.6f}"],
        ],
    )
    add("")
    add("### Category composition")
    add("")
    lines += _table(
        ["Category", "Proportion"],
        [[name, f"{ratio:.1%}"] for name, ratio in project.categories.items()],
    )
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    lines += _table(
        ["KPI", "Value"],
        [
            ["Average daily orders", f"{results['predicted_daily_orders']:.1f}"],
            ["Customer unit price", f"{results['avg_item_price']:.2f}"],
            ["Gross profit margin", f"{results['gross_profit_margin']:.1%}"],
            ["Monthly net profit", f"{results['net_profit']:,.2f}"],
            ["Payback period", _fmt_payback(results["payback_period_months"])],
            ["Break-even daily orders", _fmt_orders(results["break_even_daily_orders"])],
            ["Verdict", _verdict(results)],
        ],
    )
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    lines += _table(
        ["Stage", "Value"],
        [
            ["Exposure (location-adjusted daily customers)", f"{prediction['exposure']:.1f}"],
            ["Location factor", f"{prediction['location_factor']:.2f}"],
            ["In-store conversion rate", f"{prediction['in_store_conversion_rate']:.2%}"],
            ["Category match score", f"{prediction['category_match_score']:.3f}"],
            ["Order conversion rate", f"{prediction['order_conversion_rate']:.2%}"],
            ["Platform subsidy rate", f"{prediction['platform_subsidy_rate']:.2%}"],
            ["Price elasticity coefficient", f"{prediction['price_elasticity_coefficient']:.2f}"],
            ["Subsidy demand uplift", f"{prediction['subsidy_demand_uplift']:.3f}"],
            ["Category influence factor", f"{prediction['category_influence_factor']:.2f}"],
        ],
    )
    add("")
    add("### Volume fluctuation curves (STL decomposition)")
    add("")
    lines += _table(
        ["Period type", "Average daily orders"],
        [
            [curve["periodType"], f"{curve['averageDailyOrders']:.1f}"]
            for curve in prediction["volume_fluctuation_curves"]
        ],
    )
    add("")

    add("## 4. Cost Structure")
    add("")
    add("### Fixed costs (monthly)")
    add("")
    lines += _table(
        ["Item", "Amount"],
        [[name.replace("_", " ").title(), f"{value:,.2f}"] for name, value in results["fixed_costs"].items()]
        + [["Total fixed costs", f"{results['fixed_costs_monthly']:,.2f}"]],
    )
    add("")
    add("### Variable costs (per order)")
    add("")
    lines += _table(
        ["Item", "Amount"],
        [[name.replace("_", " ").title(), f"{value:,.2f}"] for name, value in results["variable_costs_per_order"].items()]
        + [["Total variable cost", f"{results['variable_cost_per_order']:,.2f}"]],
    )
    add("")
    add(f"- Contribution per order: {results['contribution_per_order']:,.2f}")
    add(f"- Contribution margin ratio: {results['contribution_margin_ratio']:.1%}")
    add(f"- Monthly revenue: {results['monthly_revenue']:,.2f}")
    add(f"- Monthly gross profit: {results['monthly_gross_profit']:,.2f}")
    add(f"- Ingredient bulk discount applied: {results['ingredient_discount']:.1%}")
    add(f"- Delivery subsidy applied: {results['delivery_subsidy']:.1%}")
    for rule in results.get("applied_cost_rules", []):
        add(f"- Tiered rule: {rule}")
    add("")

    add("## 5. Break-even Analysis")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")
    lines += _table(
        ["Scenario", "Break-even daily orders", "Unit price", "Contribution per order"],
        [
            [
                scenario["scenario_name"],
                _fmt_orders(scenario["break_even_daily_orders"]),
                f"{scenario['unit_price']:.2f}",
                f"{scenario['contribution_per_order']:.2f}",
            ]
            for scenario in results["break_even_scenarios"]
        ],
    )
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    add("Impact is the swing in monthly net profit when each factor moves by +/-10%.")
    add("")
    lines += _table(
        ["Rank", "Factor", "Impact score (monthly net profit swing)"],
        [
            [index + 1, factor, f"{impact:,.2f}"]
            for index, (factor, impact) in enumerate(results["sensitivity_analysis"])
        ],
    )
    add("")

    add("## 7. Improvement Suggestions")
    add("")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        add(f"{index}. {suggestion}")
    add("")

    add("## 8. Methodology")
    add("")
    add("- Order forecast: exposure -> in-store conversion -> order conversion -> subsidy uplift -> category influence.")
    add("- Fluctuation curves: STL-style decomposition of a one-year synthetic daily order history.")
    add("- Payback uses cash profit (net profit plus depreciation); a non-payback result is reported as never.")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Generate the Markdown feasibility report and break-even chart.

    ``analysis_results`` is the output of ``analyze_costs_and_profits``; the
    sensitivity keys are computed when they are missing. Returns the path of
    the written ``.md`` file as a string.
    """
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_name = f"{project.name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    _render_break_even_chart(results, chart_path)

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    content = _build_markdown(project, results, prediction, chart_name)
    report_path.write_text(content, encoding="utf-8")
    return str(report_path)
