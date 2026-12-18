"""Feasibility report generation (Markdown) and break-even chart export."""

from __future__ import annotations

import math
from dataclasses import fields
from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    SENSITIVITY_FACTORS,
    analyze_costs_and_profits,
    break_even_scenarios,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _complete_results(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Fill in missing analysis fields without overriding caller-supplied values.

    Caller values always take precedence; only keys that are absent (or None)
    are computed from the project.
    """
    prediction = predict_daily_orders(project)
    full = analyze_costs_and_profits(project, prediction)
    given = {key: value for key, value in dict(analysis_results).items() if value is not None}

    merged = dict(full)
    merged.update(given)

    if "sensitivity_analysis" not in given or "suggestions" not in given:
        computed = perform_sensitivity_analysis(project, merged)
        for key, value in computed.items():
            if key not in given:
                merged[key] = value

    merged["_period_curves"] = prediction["period_curves"]
    return merged


def _is_finite(value: float) -> bool:
    return not math.isinf(value) and not math.isnan(value)


def _num(value: float) -> str:
    """Plain numeric formatting (two decimals, no thousands separators)."""
    return f"{float(value):.2f}"


def _format_payback(value: float) -> str:
    if not _is_finite(value):
        return "Never pays back"
    return f"{_num(value)} months"


def _markdown_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    def cell(value: Any) -> str:
        return str(value).replace("|", "\\|")

    lines = ["| " + " | ".join(cell(h) for h in headers) + " |"]
    lines.append("|" + "|".join("---" for _ in headers) + "|")
    for row in rows:
        lines.append("| " + " | ".join(cell(v) for v in row) + " |")
    return "\n".join(lines)


def _save_break_even_chart(project: Project, analysis_results: Dict[str, Any]) -> Path:
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    data = break_even_scenarios(project, analysis_results)
    orders: List[float] = data["orders"]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(orders, data["monthly_revenue"], label="Monthly revenue", color="tab:blue")
    ax.plot(orders, data["monthly_total_cost"], label="Monthly total cost", color="tab:red")
    break_even = data["break_even_daily_orders"]
    if _is_finite(break_even):
        ax.axvline(break_even, linestyle="--", color="gray", label=f"Break-even: {break_even:.2f} orders/day")
    predicted = data["predicted_daily_orders"]
    ax.axvline(predicted, linestyle=":", color="green", label=f"Predicted: {predicted:.2f} orders/day")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write a feasibility analysis report in Markdown and return its file path.

    The break-even chart is written to ``EVALUATION_DIR`` as a side product; the
    Markdown report itself contains only text and tables.
    """
    results = _complete_results(project, analysis_results)
    curves = results.pop("_period_curves")
    _save_break_even_chart(project, results)

    predicted = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    price = float(results["avg_item_price"])
    ranking = list(results["sensitivity_analysis"])
    suggestions = list(results["suggestions"])
    net_profit = float(results["net_profit"])
    payback = float(results["payback_period_months"])

    swing_lookup = {entry[0]: float(entry[1]) for entry in ranking}
    entry_order = [f.name for f in fields(Project)]
    factor_order = [name for name in entry_order if name in SENSITIVITY_FACTORS]
    factor_order += [name for name in swing_lookup if name not in factor_order]

    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(
        "This feasibility analysis report contains text and tables only. "
        "Break-even results are given as numbers."
    )
    lines.append("")
    lines.append("## 1. Store Overview")
    lines.append("")
    lines.append(_markdown_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region / area", project.area],
            ["Business district type", project.business_circle_type],
            ["Longitude", _num(project.longitude)],
            ["Latitude", _num(project.latitude)],
        ],
    ))
    lines.append("")
    lines.append("## 2. Category Composition")
    lines.append("")
    lines.append(_markdown_table(
        ["Category", "Share (%)"],
        [[name, _num(share * 100)] for name, share in project.categories.items()],
    ))
    lines.append("")
    lines.append("## 3. Key Performance Indicators")
    lines.append("")
    lines.append(_markdown_table(
        ["Indicator", "Value"],
        [
            ["Average daily order volume", _num(predicted)],
            ["Average daily orders", _num(predicted)],
            ["Average item price", _num(price)],
            ["Customer unit price", _num(results["customer_unit_price"])],
            ["Gross profit margin (%)", _num(results["gross_profit_margin"])],
            ["Net profit (monthly)", _num(net_profit)],
            ["Net profit", _num(net_profit)],
            ["Payback period", _format_payback(payback)],
        ],
    ))
    lines.append("")
    lines.append("## 4. Cost Structure")
    lines.append("")
    fixed = results["fixed_cost_breakdown"]
    variable = results["variable_cost_breakdown_per_order"]
    lines.append(_markdown_table(
        ["Cost type", "Item", "Amount"],
        [["Fixed (monthly)", item, _num(value)] for item, value in fixed.items()]
        + [["Variable (per order)", item, _num(value)] for item, value in variable.items()],
    ))
    lines.append("")
    lines.append(_markdown_table(
        ["Metric", "Value"],
        [
            ["Contribution per order", _num(results["contribution_per_order"])],
            ["Contribution margin rate (%)", _num(results["contribution_margin_rate"])],
            ["Total fixed costs (monthly)", _num(results["fixed_costs_monthly"])],
            ["Monthly revenue", _num(results["monthly_revenue"])],
            ["Monthly total cost", _num(results["monthly_total_cost"])],
        ],
    ))
    lines.append("")
    lines.append("## 5. Break-even Analysis")
    lines.append("")
    be_text = _num(break_even) if _is_finite(break_even) else "Not reachable"
    be_revenue = _num(break_even * 30 * price) if _is_finite(break_even) else "Not reachable"
    lines.append(_markdown_table(
        ["Metric", "Value"],
        [
            ["Break-even average daily orders", be_text],
            ["Break-even monthly revenue", be_revenue],
            ["Predicted average daily orders", _num(predicted)],
            ["Safety margin above break-even (%)", _num(results["safety_margin_percent"])],
        ],
    ))
    lines.append("")
    lines.append("## 6. Demand Fluctuation Curves")
    lines.append("")
    lines.append(_markdown_table(
        ["Period", "Average daily orders"],
        [
            ["Weekday", _num(curves["weekday_orders"])],
            ["Weekend", _num(curves["weekend_orders"])],
            ["Holiday", _num(curves["holiday_orders"])],
        ],
    ))
    lines.append("")
    lines.append("## 7. Sensitivity Ranking")
    lines.append("")
    lines.append("Ranked by degree of impact. Impact is the absolute change in monthly net profit when the factor moves by +/-10%.")
    lines.append("")
    lines.append(_markdown_table(
        ["Rank", "Factor", "Net profit swing"],
        [[rank, entry[0], _num(entry[1])] for rank, entry in enumerate(ranking, start=1)],
    ))
    lines.append("")
    lines.append("## 8. Key Factors Affecting Profitability")
    lines.append("")
    lines.append("Listed in the fixed order in which the parameters are entered (impact = net profit swing):")
    lines.append("")
    for name in factor_order:
        lines.append(f"- {name}: net profit swing {_num(swing_lookup.get(name, 0.0))}")
    lines.append("")
    lines.append("## 9. Improvement Suggestions")
    lines.append("")
    for index, text in enumerate(suggestions, start=1):
        lines.append(f"{index}. {text}")
    lines.append("")
    lines.append("## 10. Scenario Assumptions")
    lines.append("")
    lines.append(_markdown_table(
        ["Parameter", "Value"],
        [
            ["Platform subsidy rate (%)", _num(project.platform_subsidy_rate * 100)],
            ["Price elasticity coefficient", _num(project.price_elasticity)],
            ["Category influence factor", _num(project.category_influence_factor)],
            ["Depreciation horizon (months)", "36.00"],
            ["Days per month", "30.00"],
        ],
    ))
    lines.append("")

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
