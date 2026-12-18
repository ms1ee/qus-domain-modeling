"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import SENSITIVITY_PARAMETERS, perform_sensitivity_analysis  # noqa: E402
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.benchmarks import compare_with_benchmarks  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
DAYS_PER_MONTH = 30


def format_money(value: float) -> str:
    return "N/A" if not math.isfinite(value) else f"{value:,.2f}"


def format_percent(value: float) -> str:
    return "N/A" if not math.isfinite(value) else f"{value * 100:.2f}%"


def format_months(value: float) -> str:
    if not math.isfinite(value):
        return "Never (no positive cash flow)"
    return f"{value:.1f} months"


def format_orders(value: float) -> str:
    if not math.isfinite(value):
        return "Not reachable (contribution <= 0)"
    return f"{value:.1f}"


def _unit_price(analysis: Dict[str, Any]) -> float:
    """Customer unit price (after platform subsidy) used for revenue."""
    return float(analysis.get("customer_unit_price", analysis["avg_item_price"]))


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    def clean(cell: Any) -> str:
        return str(cell).replace("|", "/")

    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(clean(cell) for cell in row) + " |")
    return "\n".join(lines)


def _draw_break_even_chart(project: Project, analysis: Dict[str, Any], path: Path) -> None:
    scenarios = analysis["scenarios"]
    volumes = [item["order_volume"] for item in scenarios]
    revenues = [item["total_revenue"] for item in scenarios]
    costs = [item["total_cost"] for item in scenarios]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(volumes, revenues, color="tab:green", label="Total revenue (monthly)")
    ax.plot(volumes, costs, color="tab:red", label="Total cost (monthly)")

    break_even = float(analysis["break_even_daily_orders"])
    if math.isfinite(break_even):
        price = _unit_price(analysis)
        ax.axvline(break_even, linestyle="--", color="gray",
                   label=f"Break-even: {break_even:.1f} orders/day")
        ax.scatter([break_even], [break_even * price * DAYS_PER_MONTH], color="black", zorder=5)

    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _build_markdown(project: Project, analysis: Dict[str, Any], prediction: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append(f"# Store Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines.append(_table(["Item", "Value"], [
        ["Store name", project.name],
        ["City", project.city],
        ["Region", project.area],
        ["Business district type", project.business_circle_type],
        ["Longitude", f"{project.longitude:.6f}"],
        ["Latitude", f"{project.latitude:.6f}"],
    ]))
    lines.append("")

    lines.append("## 2. Category Composition")
    lines.append("")
    lines.append(_table(["Category", "Proportion"],
                        [[name, format_percent(ratio)] for name, ratio in project.categories.items()]))
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    lines.append(_table(["Metric", "Value"], [
        ["Location factor", f"{prediction['location_factor']:.2f}"],
        ["Exposure (location-adjusted customers per day)", f"{prediction['exposure']:.1f}"],
        ["Category match score", f"{prediction['category_match_score']:.3f}"],
        ["In-store conversion rate", format_percent(prediction["in_store_conversion_rate"])],
        ["Order conversion rate", format_percent(prediction["order_conversion_rate"])],
        ["Platform subsidy rate", format_percent(prediction["platform_subsidy_rate"])],
        ["Price elasticity coefficient", f"{prediction['price_elasticity']:.2f}"],
        ["Category influence factor", f"{prediction['category_influence_factor']:.2f}"],
        ["Base item price", format_money(prediction["base_item_price"])],
        ["Customer unit price after subsidy", format_money(prediction["customer_unit_price"])],
        ["Average daily orders", f"{prediction['average_daily_orders']:.1f}"],
    ]))
    lines.append("")
    lines.append(f"Decomposition method: {prediction['decomposition_method']}")
    lines.append("")
    curve_rows = []
    day_names = {
        "weekday": "Mon-Fri (Mon..Fri)",
        "weekend": "Sat-Sun",
        "holiday": "Holiday (Mon..Sun)",
    }
    for period, values in prediction["volume_curves"].items():
        curve_rows.append([day_names.get(period, period), ", ".join(f"{v:.1f}" for v in values)])
    lines.append(_table(["Period", "Daily order volume curve"], curve_rows))
    lines.append("")

    lines.append("## 4. Key Performance Indicators")
    lines.append("")
    lines.append(_table(["KPI", "Value"], [
        ["Average daily orders", f"{analysis['predicted_daily_orders']:.1f}"],
        ["Customer unit price", format_money(_unit_price(analysis))],
        ["Gross profit margin", format_percent(analysis["gross_profit_margin"])],
        ["Monthly revenue", format_money(analysis["monthly_revenue"])],
        ["Monthly net profit", format_money(analysis["net_profit"])],
        ["Net profit margin", format_percent(analysis["net_profit_margin"])],
        ["Payback period", format_months(analysis["payback_period_months"])],
        ["Unit contribution per order", format_money(analysis["unit_contribution"])],
        ["Contribution rate", format_percent(analysis["contribution_rate"])],
    ]))
    lines.append("")

    lines.append("## 5. Cost Structure")
    lines.append("")
    lines.append("### Fixed costs (monthly)")
    lines.append("")
    fixed_rows = [[key.replace("_", " ").capitalize(), format_money(value)]
                  for key, value in analysis["fixed_cost_breakdown"].items()]
    fixed_rows.append(["Total fixed costs", format_money(analysis["monthly_fixed_costs"])])
    lines.append(_table(["Item", "Amount"], fixed_rows))
    lines.append("")
    lines.append("### Variable costs (monthly)")
    lines.append("")
    variable_rows = [[key.replace("_", " ").capitalize(), format_money(value)]
                     for key, value in analysis["variable_cost_breakdown"].items()]
    variable_rows.append(["Total variable costs", format_money(analysis["monthly_variable_costs"])])
    lines.append(_table(["Item", "Amount"], variable_rows))
    lines.append("")
    lines.append("### Tiered cost rules applied")
    lines.append("")
    if analysis["applied_tiers"]:
        for tier in analysis["applied_tiers"]:
            lines.append(f"- {tier['description']} (discount {format_percent(tier['discount_rate'])})")
    else:
        lines.append("- None applied at the forecast volume.")
    lines.append("")

    lines.append("## 6. Category Contribution Margin")
    lines.append("")
    category_rows = [
        [name, format_percent(info["proportion"]), format_money(info["unit_price"]),
         format_money(info["unit_contribution"]), format_percent(info["contribution_rate"])]
        for name, info in analysis["category_contributions"].items()
    ]
    if category_rows:
        lines.append(_table(["Category", "Proportion", "Unit price", "Unit contribution",
                             "Contribution rate"], category_rows))
    else:
        lines.append("No category data available.")
    lines.append("")

    lines.append("## 7. Break-even Analysis")
    lines.append("")
    lines.append(_table(["Metric", "Value"], [
        ["Break-even daily orders", format_orders(analysis["break_even_daily_orders"])],
        ["Monthly fixed costs", format_money(analysis["monthly_fixed_costs"])],
        ["Unit contribution per order", format_money(analysis["unit_contribution"])],
    ]))
    lines.append("")
    scenario_rows = [
        [f"{item['order_volume']:.1f}", format_money(item["total_revenue"]),
         format_money(item["total_cost"]), format_money(item["total_revenue"] - item["total_cost"])]
        for item in analysis["scenarios"]
    ]
    lines.append(_table(["Daily orders", "Monthly revenue", "Monthly total cost", "Monthly profit"],
                        scenario_rows))
    lines.append("")

    lines.append("## 8. Sensitivity Ranking")
    lines.append("")
    ranking = [(str(name), float(value)) for name, value in analysis["sensitivity_analysis"]]
    lines.append(_table(["Rank", "Factor", "Impact on monthly net profit"],
                        [[index + 1, name, format_money(value)]
                         for index, (name, value) in enumerate(ranking)]))
    lines.append("")

    lines.append("## 9. Key Profitability Factors (in parameter entry order)")
    lines.append("")
    labels = [label for _, label in SENSITIVITY_PARAMETERS]
    rank_lookup = {name: index + 1 for index, (name, _) in enumerate(ranking)}
    key_factors = sorted(
        ranking[:5],
        key=lambda item: labels.index(item[0]) if item[0] in labels else len(labels),
    )
    for name, value in key_factors:
        lines.append(f"- {name} (rank {rank_lookup[name]}, impact {format_money(value)})")
    lines.append("")

    lines.append("## 10. Benchmark Comparison")
    lines.append("")
    benchmark_rows = []
    for row in compare_with_benchmarks(analysis, prediction):
        is_percent = row["metric"] not in ("payback_period_months",)
        actual = row["actual"]
        if not math.isfinite(actual):
            actual_text = "Never"
        elif is_percent:
            actual_text = format_percent(actual)
        else:
            actual_text = f"{actual:.1f}"
        benchmark_text = format_percent(row["benchmark"]) if is_percent else f"{row['benchmark']:.1f}"
        benchmark_rows.append([row["metric"], actual_text, benchmark_text, row["status"]])
    lines.append(_table(["Metric", "Actual", "Benchmark", "Status"], benchmark_rows))
    lines.append("")

    lines.append("## 11. Improvement Suggestions")
    lines.append("")
    for index, suggestion in enumerate(analysis["suggestions"], start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")

    lines.append("## 12. Conclusion")
    lines.append("")
    net = float(analysis["net_profit"])
    payback = float(analysis["payback_period_months"])
    if net > 0 and math.isfinite(payback) and payback <= 24:
        conclusion = ("The project is financially feasible at the forecast volume: monthly net "
                      f"profit is positive and the payback period is {payback:.1f} months.")
    elif net > 0:
        conclusion = ("The project is conditionally feasible: monthly net profit is positive, but "
                      "the payback period is long or unbounded. Review the improvement suggestions.")
    else:
        conclusion = ("The project is not feasible at the current parameters: monthly net profit is "
                      "negative. Increase the order volume toward the break-even point or reduce costs.")
    lines.append(conclusion)
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report (Markdown) and the break-even chart (PNG).

    ``analysis_results`` is the output of ``analyze_costs_and_profits``, optionally merged
    with the output of ``perform_sensitivity_analysis``. Returns the path of the .md file.
    """
    analysis = dict(analysis_results)
    if "sensitivity_analysis" not in analysis or "suggestions" not in analysis:
        analysis.update(perform_sensitivity_analysis(project, analysis))

    prediction = predict_daily_orders(project)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _draw_break_even_chart(project, analysis, chart_path)

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    content = _build_markdown(project, analysis, prediction)
    report_path.write_text(content, encoding="utf-8")
    return str(report_path)
