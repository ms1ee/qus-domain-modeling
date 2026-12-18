"""Markdown feasibility reports and break-even charts."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    PAYBACK_BENCHMARK_MONTHS,
    build_break_even_curve,
    perform_sensitivity_analysis,
    scenario_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validation import validate_project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value:.2%}"


def _orders(value: float) -> str:
    if not math.isfinite(value):
        return "not reachable"
    return f"{value:,.1f}"


def _payback(value: float) -> str:
    if not math.isfinite(value):
        return "never (does not pay back)"
    return f"{value:.1f} months"


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |"]
    lines.append("|" + "|".join(["---"] * len(headers)) + "|")
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def create_break_even_chart(
    project: Project, analysis_results: Dict[str, Any], output_path: Path
) -> Path:
    """Draw revenue vs. cost curves, the break-even point and scenario markers."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    curve = build_break_even_curve(project, analysis_results)
    scenarios = scenario_analysis(project, analysis_results)

    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.plot(curve["orders"], curve["revenue"], label="Monthly revenue", color="#1f77b4")
    ax.plot(curve["orders"], curve["total_cost"], label="Monthly total cost", color="#d62728")

    break_even = curve["break_even_daily_orders"]
    if math.isfinite(break_even):
        ax.axvline(
            break_even,
            color="green",
            linestyle="--",
            label=f"Break-even: {break_even:.0f} orders/day",
        )

    xs = [item["daily_orders"] for item in scenarios]
    ax.scatter(
        xs,
        [item["monthly_revenue"] for item in scenarios],
        color="#1f77b4",
        zorder=3,
        label="Scenario revenue",
    )
    ax.scatter(
        xs,
        [item["monthly_total_cost"] for item in scenarios],
        color="#d62728",
        marker="s",
        zorder=3,
        label="Scenario cost",
    )
    for item in scenarios:
        ax.annotate(
            item["scenario"],
            (item["daily_orders"], item["monthly_revenue"]),
            textcoords="offset points",
            xytext=(0, 8),
            fontsize=7,
            ha="center",
        )

    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (currency)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(output_path, dpi=120)
    plt.close(fig)
    return output_path


def _verdict(results: Dict[str, Any]) -> str:
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    if net > 0 and payback <= PAYBACK_BENCHMARK_MONTHS:
        return "FEASIBLE"
    if net > 0:
        return "MARGINAL - profitable, but payback exceeds the benchmark"
    return "NOT FEASIBLE under current assumptions"


def _render_markdown(
    project: Project,
    results: Dict[str, Any],
    prediction: Dict[str, Any],
    errors: List[str],
    warnings: List[str],
    scenarios: List[Dict[str, Any]],
    chart_name: str,
) -> str:
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"**Verdict:** {_verdict(results)}")
    add("")

    add("## 1. Project Overview")
    add("")
    categories = ", ".join(f"{k}: {v:.0%}" for k, v in project.categories.items()) or "not specified"
    lines.extend(
        _table(
            ["Item", "Value"],
            [
                ["City", project.city],
                ["Region", project.area],
                ["Business district type", project.business_circle_type],
                ["Coordinates (lat, lon)", f"{project.latitude}, {project.longitude}"],
                ["Category composition", categories],
                ["Base daily customers", _orders(project.daily_customers)],
                ["Initial investment", _money(project.initial_investment)],
            ],
        )
    )
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    lines.extend(
        _table(
            ["KPI", "Value"],
            [
                ["Average daily orders", _orders(results["predicted_daily_orders"])],
                ["Customer unit price", _money(results["avg_item_price"])],
                ["Gross profit margin", _pct(results["gross_profit_margin"])],
                ["Contribution margin per order", _pct(results["contribution_margin"])],
                ["Monthly revenue", _money(results["monthly_revenue"])],
                ["Monthly net profit", _money(results["net_profit"])],
                ["Daily net profit", _money(results["daily_net_profit"])],
                ["Payback period", _payback(results["payback_period_months"])],
                ["Break-even daily orders", _orders(results["break_even_daily_orders"])],
            ],
        )
    )
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    lines.extend(
        _table(
            ["Driver", "Value"],
            [
                ["Exposure (customers x location factor)", _orders(prediction["exposure"])],
                ["Location factor", f"{prediction['location_factor']:.2f}"],
                ["Category match score", f"{prediction['category_match_score']:.3f}"],
                ["Category influence factor", f"{prediction['category_influence_factor']:.2f}"],
                ["In-store conversion rate", _pct(prediction["in_store_conversion_rate"])],
                ["Platform subsidy rate", _pct(prediction["platform_subsidy_rate"])],
                ["Price elasticity", f"{prediction['price_elasticity']:.2f}"],
                ["Order conversion rate", _pct(prediction["order_conversion_rate"])],
            ],
        )
    )
    add("")
    add("### Fluctuation by period")
    add("")
    period = prediction["period_orders"]
    lines.extend(
        _table(
            ["Period", "Average daily orders"],
            [
                ["Weekday", _orders(period["weekday"])],
                ["Weekend", _orders(period["weekend"])],
                ["Holiday", _orders(period["holiday"])],
            ],
        )
    )
    add("")
    add("### Weekly fluctuation curve (STL-style decomposition)")
    add("")
    lines.extend(
        _table(
            ["Day", "Period", "Orders"],
            [[item["day"], item["period"], f"{item['orders']:,.2f}"] for item in prediction["fluctuation_curve"]],
        )
    )
    add("")

    add("## 4. Cost Structure")
    add("")
    lines.extend(
        _table(
            ["Monthly fixed cost", "Amount"],
            [[name.replace("_", " ").capitalize(), _money(value)] for name, value in results["fixed_cost_breakdown"].items()]
            + [["Total fixed costs", _money(results["monthly_fixed_costs"])]],
        )
    )
    add("")
    lines.extend(
        _table(
            ["Unit cost per order", "Amount"],
            [[name.replace("_", " ").capitalize(), _money(value)] for name, value in results["unit_cost_breakdown"].items()]
            + [["Unit contribution", _money(results["unit_contribution"])]],
        )
    )
    add("")

    add("## 5. Break-even Analysis")
    add("")
    add(
        f"Break-even volume is **{_orders(results['break_even_daily_orders'])} orders/day**, "
        f"against a forecast of **{_orders(results['predicted_daily_orders'])} orders/day**."
    )
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")
    lines.extend(
        _table(
            ["Scenario", "Daily orders", "Monthly revenue", "Monthly total cost", "Monthly net profit"],
            [
                [
                    item["scenario"],
                    _orders(item["daily_orders"]),
                    _money(item["monthly_revenue"]),
                    _money(item["monthly_total_cost"]),
                    _money(item["monthly_net_profit"]),
                ]
                for item in scenarios
            ],
        )
    )
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    add("Impact of a +10% change in each driver on monthly net profit, ranked by magnitude.")
    add("")
    lines.extend(
        _table(
            ["Rank", "Factor", "Impact on monthly net profit"],
            [
                [str(rank), name, f"{impact:+,.2f}"]
                for rank, (name, impact) in enumerate(results["sensitivity_analysis"], start=1)
            ],
        )
    )
    add("")

    add("## 7. Data Validation")
    add("")
    if errors:
        add("**Errors:**")
        lines.extend(f"- {item}" for item in errors)
        add("")
    if warnings:
        add("**Warnings:**")
        lines.extend(f"- {item}" for item in warnings)
        add("")
    if not errors and not warnings:
        add("No validation issues found.")
        add("")

    add("## 8. Suggestions")
    add("")
    lines.extend(f"- {item}" for item in results["suggestions"])
    add("")

    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report (Markdown) and break-even chart to EVALUATION_DIR.

    ``analysis_results`` is the output of ``analyze_costs_and_profits``, optionally
    merged with the output of ``perform_sensitivity_analysis``. Returns the path
    of the written Markdown file as a string.
    """
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)
    errors, warnings = validate_project(project)

    chart_name = f"{project.name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    create_break_even_chart(project, results, chart_path)

    scenarios = scenario_analysis(project, results)
    markdown = _render_markdown(
        project, results, prediction, errors, warnings, scenarios, chart_name
    )

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
