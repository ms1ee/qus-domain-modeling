"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    analyze_costs_and_profits,
    monthly_fixed_costs,
    perform_sensitivity_analysis,
    unit_economics,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.config import TASK_ROOT  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validation import benchmark_checks  # noqa: E402

EVALUATION_DIR = TASK_ROOT / "evaluation"

_REQUIRED_RESULT_KEYS = (
    "predicted_daily_orders",
    "net_profit",
    "gross_profit_margin",
    "break_even_daily_orders",
    "break_even_scenarios",
)


def _money(value: float) -> str:
    return f"{value:,.2f}" if math.isfinite(value) else "n/a"


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%" if math.isfinite(value) else "n/a"


def _months(value: float) -> str:
    return f"{value:.1f} months" if math.isfinite(value) else "Never (no positive net profit)"


def _orders(value: float) -> str:
    return f"{value:.1f} orders/day" if math.isfinite(value) else "Not reachable (negative contribution)"


def _complete_results(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Ensure cost analysis and sensitivity keys are present, computing any that are missing."""
    merged: Dict[str, Any] = dict(analysis_results)
    if any(key not in merged for key in _REQUIRED_RESULT_KEYS):
        full = analyze_costs_and_profits(project, predict_daily_orders(project))
        for key, value in full.items():
            merged.setdefault(key, value)
    if "sensitivity_analysis" not in merged or "suggestions" not in merged:
        merged.update(perform_sensitivity_analysis(project, merged))
    return merged


def generate_break_even_chart(project: Project, results: Dict[str, Any]) -> str:
    """Draw the break-even chart and save it to EVALUATION_DIR. Returns the file path."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    scenarios = results["break_even_scenarios"]
    xs = [float(orders) for orders, _ in scenarios]
    ys = [float(profit) for _, profit in scenarios]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, ys, marker="o", color="#1f77b4", label="Monthly net profit")
    ax.axhline(0.0, color="grey", linestyle="--", linewidth=1)

    predicted = float(results["predicted_daily_orders"])
    ax.axvline(predicted, color="green", linestyle="-.",
               label=f"Predicted: {predicted:.1f} orders/day")

    break_even = float(results["break_even_daily_orders"])
    if math.isfinite(break_even):
        ax.axvline(break_even, color="red", linestyle=":",
                   label=f"Break-even: {break_even:.1f} orders/day")

    ax.set_title(f"Break-even analysis: {project.name}")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit")
    ax.grid(alpha=0.3)
    ax.legend()

    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return str(path)


def _table(headers: List[str], rows: List[List[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _render_markdown(project: Project, results: Dict[str, Any], chart_name: str) -> str:
    daily = float(results["predicted_daily_orders"])
    unit = unit_economics(project, daily)
    fixed = monthly_fixed_costs(project)
    lines: List[str] = []
    add = lines.append

    add(f"# Store Feasibility Analysis Report: {project.name}")
    add("")
    add(f"_Generated at {datetime.now():%Y-%m-%d %H:%M:%S}_")
    add("")

    add("## 1. Store Profile")
    add("")
    categories = ", ".join(f"{name}: {ratio:.0%}" for name, ratio in project.categories.items())
    lines.extend(_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Coordinates (lat, lon)", f"{project.latitude}, {project.longitude}"],
            ["Category composition", categories or "n/a"],
            ["Platform subsidy rate", _pct(project.subsidy_rate)],
            ["Price elasticity coefficient", f"{project.price_elasticity}"],
            ["Category influence factor", f"{project.category_influence_factor}"],
        ],
    ))
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    payback = float(results["payback_period_months"])
    lines.extend(_table(
        ["KPI", "Value"],
        [
            ["Average daily orders", f"{daily:.1f}"],
            ["Customer unit price (after subsidy)", _money(float(results["avg_item_price"]))],
            ["Gross profit margin", _pct(float(results["gross_profit_margin"]))],
            ["Monthly net profit", _money(float(results["net_profit"]))],
            ["Net profit margin", _pct(float(results["net_profit_margin"]))],
            ["Payback period", _months(payback)],
            ["Break-even daily orders", _orders(float(results["break_even_daily_orders"]))],
        ],
    ))
    add("")

    add("## 3. Cost Structure")
    add("")
    lines.extend(_table(
        ["Fixed cost item (monthly)", "Amount"],
        [
            ["Rent", _money(fixed["rent"])],
            ["Core personnel salaries", _money(fixed["labor"])],
            ["Marketing", _money(fixed["marketing"])],
            ["Equipment depreciation", _money(fixed["depreciation"])],
            ["**Total fixed costs**", _money(fixed["total"])],
        ],
    ))
    add("")
    lines.extend(_table(
        ["Variable cost item (per order)", "Amount"],
        [
            ["Ingredients", _money(unit["ingredient_cost"])],
            ["Packaging", _money(unit["packaging_cost"])],
            ["Commission", _money(unit["commission"])],
            ["Platform fee", _money(unit["platform_fee"])],
            ["**Total variable cost**", _money(unit["variable_cost_per_order"])],
            ["**Contribution per order**", _money(unit["contribution_per_order"])],
        ],
    ))
    add("")

    add("## 4. Break-even Analysis")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")
    lines.extend(_table(
        ["Average daily orders", "Monthly net profit"],
        [[f"{orders:.2f}", _money(float(profit))] for orders, profit in results["break_even_scenarios"]],
    ))
    add("")

    add("## 5. Sensitivity Ranking")
    add("")
    ranking = results.get("sensitivity_analysis", [])
    lines.extend(_table(
        ["Rank", "Factor (+/-10% change)", "Max impact on monthly net profit"],
        [[rank, factor, _money(float(impact))]
         for rank, (factor, impact) in enumerate(ranking, start=1)],
    ))
    add("")

    add("## 6. Benchmark Comparison")
    add("")
    rows = []
    for check in benchmark_checks(results):
        metric = check["metric"]
        if metric == "payback_period_months":
            actual_text, bench_text = _months(check["actual"]), f"{check['benchmark']:.0f} months"
        else:
            actual_text, bench_text = _pct(check["actual"]), f"{check['benchmark']:.0%}"
        status = "Pass" if check["passed"] else "Below benchmark"
        rows.append([metric, actual_text, bench_text, check["industry"], status])
    lines.extend(_table(["Metric", "Actual", "Benchmark", "Industry", "Status"], rows))
    add("")

    add("## 7. Suggestions")
    add("")
    for suggestion in results.get("suggestions", []):
        add(f"- {suggestion}")
    add("")

    add("## 8. Conclusion")
    add("")
    if float(results["net_profit"]) > 0 and math.isfinite(payback):
        add(f"The store is projected to be profitable and to pay back in {payback:.1f} months. "
            "Proceed subject to the suggestions above.")
    else:
        add("The store is not projected to be profitable under the current parameters. "
            "Revisit the assumptions and cost structure before proceeding.")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report (Markdown) and the break-even chart.

    ``analysis_results`` is the analyze_costs_and_profits dict, with or without the
    perform_sensitivity_analysis keys merged in. Returns the path of the written .md file.
    """
    results = _complete_results(project, analysis_results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = generate_break_even_chart(project, results)

    markdown = _render_markdown(project, results, chart_name=_chart_name(chart_path))
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)


def _chart_name(chart_path: str) -> str:
    from pathlib import Path

    return Path(chart_path).name
