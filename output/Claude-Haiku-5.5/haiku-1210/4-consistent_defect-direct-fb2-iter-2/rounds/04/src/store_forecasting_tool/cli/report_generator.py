"""Markdown feasibility reports and break-even charts."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    analyze_costs_and_profits,
    break_even_curve,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.defaults import (  # noqa: E402
    FIELD_LABELS,
    MAX_BREAK_EVEN_DAILY_ORDERS,
    MAX_PAYBACK_MONTHS,
    PARAMETER_ORDER,
)
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

COST_LABELS = {
    "rent": "Rent",
    "labor": "Core personnel salaries",
    "marketing": "Promotional expenses",
    "depreciation": "Equipment depreciation",
    "ingredient": "Ingredients",
    "packaging": "Packaging",
    "commission": "Commission",
    "platform_fee": "Platform fee",
}


def _safe_stem(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", str(name).strip()) or "project"


def _num(value: float) -> str:
    """Plain decimal number with two places (no thousands separators)."""
    return f"{float(value):.2f}"


def _pct(value: float) -> str:
    """Percentage with two places, followed by the raw ratio."""
    return f"{float(value) * 100:.2f}% ({float(value):.4f})"


def _factor_cell(name: str) -> str:
    """Factor shown with its readable label and its parameter identifier."""
    label = FIELD_LABELS.get(name, name)
    return f"{label} (`{name}`)"


def _payback_text(months: float) -> str:
    if months >= MAX_PAYBACK_MONTHS:
        return f"Never (capped at {MAX_PAYBACK_MONTHS:g})"
    return _num(months)


def _break_even_text(orders: float) -> str:
    if orders >= MAX_BREAK_EVEN_DAILY_ORDERS:
        return "Unreachable"
    return _num(orders)


def _select_key_factors(sensitivity: Sequence[Sequence[Any]]) -> List[Tuple[str, float]]:
    """Top-ranked factors (at least 3), listed in the fixed parameter entry order."""
    ranked = [(str(item[0]), float(item[1])) for item in sensitivity]
    count = max(3, min(5, len(ranked)))
    top = ranked[:count]
    order = {name: index for index, name in enumerate(PARAMETER_ORDER)}
    return sorted(top, key=lambda item: order.get(item[0], len(order)))


def write_break_even_chart(project: Project, results: Dict[str, Any],
                           unit_price: float) -> Path:
    """Write the break-even chart PNG into the evaluation directory."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    predicted = float(results["predicted_daily_orders"])
    break_even = float(results.get("break_even_daily_orders", MAX_BREAK_EVEN_DAILY_ORDERS))
    reference = [predicted]
    if break_even < MAX_BREAK_EVEN_DAILY_ORDERS:
        reference.append(break_even)
    limit = max(reference) * 1.5

    curve = break_even_curve(project, unit_price, limit, points=60)
    figure, axis = plt.subplots(figsize=(8, 5))
    axis.plot(curve["daily_orders"], curve["monthly_revenue"], label="Monthly revenue")
    axis.plot(curve["daily_orders"], curve["monthly_total_cost"], label="Total monthly cost")
    axis.axvline(predicted, linestyle="--", color="green",
                 label=f"Predicted orders ({predicted:.2f}/day)")
    if break_even < MAX_BREAK_EVEN_DAILY_ORDERS:
        axis.axvline(break_even, linestyle=":", color="red",
                     label=f"Break-even ({break_even:.2f}/day)")
    axis.set_title(f"Break-even analysis: {project.name}")
    axis.set_xlabel("Average daily orders")
    axis.set_ylabel("Monthly amount")
    axis.grid(True, alpha=0.3)
    axis.legend()

    chart_path = EVALUATION_DIR / f"{_safe_stem(project.name)}_break_even_chart.png"
    figure.tight_layout()
    figure.savefig(chart_path, dpi=120)
    plt.close(figure)
    return chart_path


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _build_markdown(project: Project, results: Dict[str, Any],
                    prediction: Dict[str, Any],
                    key_factors: List[Tuple[str, float]]) -> str:
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("This feasibility analysis report covers the average daily orders, customer unit price, "
        "gross profit margin, net profit and payback period, together with the order volume "
        "forecast, cost structure, break-even analysis, sensitivity analysis, key factors "
        "affecting profitability and optimization suggestions. All break-even results are "
        "given as numbers.")
    add("")

    add("## 1. Store Profile")
    add("")
    lines.extend(_table(["Item", "Value"], [
        ["City", project.city or "-"],
        ["Region (area)", project.area or "-"],
        ["Business district type", project.business_circle_type or "-"],
        ["Longitude", f"{project.longitude:.6f}"],
        ["Latitude", f"{project.latitude:.6f}"],
    ]))
    add("")

    add("## 2. Category Composition")
    add("")
    lines.extend(_table(["Category", "Share"],
                        [[name, _pct(ratio)] for name, ratio in project.categories.items()]
                        or [["(none)", "-"]]))
    add("")

    add("## 3. Key Performance Indicators")
    add("")
    lines.extend(_table(["KPI", "Value"], [
        ["Average daily orders", _num(results["predicted_daily_orders"])],
        ["Average customer unit price (after subsidy)", _num(results["avg_item_price"])],
        ["Gross profit margin", _pct(results["gross_profit_margin"])],
        ["Net profit (monthly)", _num(results["net_profit"])],
        ["Payback period (months)", _payback_text(results["payback_period_months"])],
    ]))
    add("")

    add("## 4. Order Volume Forecast Chain")
    add("")
    lines.extend(_table(["Stage", "Value"], [
        ["Exposure visits per day (location-adjusted)", _num(prediction["exposure_visits"])],
        ["Location factor", _num(prediction["location_factor"])],
        ["Category diversity (0-1)", f"{prediction['category_diversity']:.3f}"],
        ["Category match factor", f"{prediction['category_match_factor']:.3f}"],
        ["Category influence factor", _num(prediction["category_influence_factor"])],
        ["In-store conversion rate", _pct(prediction["in_store_conversion_rate"])],
        ["Subsidy rate", _pct(prediction["subsidy_rate"])],
        ["Price elasticity coefficient", _num(prediction["price_elasticity"])],
        ["Order conversion rate", _pct(prediction["order_conversion_rate"])],
    ]))
    add("")

    add("## 5. Order Fluctuation by Period")
    add("")
    curves = prediction["fluctuation_curve"]
    period_orders = prediction["period_orders"]
    lines.extend(_table(["Period", "Multiplier", "Daily orders"], [
        ["Weekday", f"{curves['weekday']:.3f}", _num(period_orders["weekday"])],
        ["Weekend", f"{curves['weekend']:.3f}", _num(period_orders["weekend"])],
        ["Holiday", f"{curves['holiday']:.3f}", _num(period_orders["holiday"])],
    ]))
    add("")
    lines.extend(_table(["Day", "Multiplier"], [
        [label, f"{value:.3f}"]
        for label, value in zip(curves["daily_labels"], curves["daily_curve"])
    ]))
    add("")

    add("## 6. Cost Structure (monthly)")
    add("")
    cost_rows = []
    for key, amount in results["fixed_costs"].items():
        cost_rows.append([COST_LABELS.get(key, key), "Fixed", _num(amount)])
    for key, amount in results["variable_costs"].items():
        cost_rows.append([COST_LABELS.get(key, key), "Variable", _num(amount)])
    cost_rows.append(["Total", "-", _num(results["monthly_fixed_costs"]
                                          + results["monthly_variable_costs"])])
    lines.extend(_table(["Cost item", "Type", "Amount"], cost_rows))
    if results.get("tier_discounts"):
        add("")
        add("Applied tier structures:")
        add("")
        for note in results["tier_discounts"]:
            add(f"- {note}")
    add("")

    add("## 7. Break-even Analysis")
    add("")
    predicted = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    if break_even < MAX_BREAK_EVEN_DAILY_ORDERS and predicted > 0:
        safety_text = _pct((predicted - break_even) / predicted)
    else:
        safety_text = "n/a"
    lines.extend(_table(["Metric", "Value"], [
        ["Break-even daily orders", _break_even_text(break_even)],
        ["Predicted daily orders", _num(predicted)],
        ["Margin of safety", safety_text],
        ["Unit contribution (per order)", _num(results["unit_contribution"])],
        ["Contribution margin ratio", _pct(results["contribution_margin_ratio"])],
        ["Monthly fixed costs", _num(results["monthly_fixed_costs"])],
    ]))
    add("")

    add("## 8. Sensitivity Ranking (by impact on net profit)")
    add("")
    lines.extend(_table(["Rank", "Factor", "Net profit impact (+/-10%)"], [
        [index + 1, _factor_cell(name), _num(float(value))]
        for index, (name, value) in enumerate(results["sensitivity_analysis"])
    ]))
    add("")

    add("## 9. Key Profitability Factors (in parameter entry order)")
    add("")
    add("The key factors below are the most influential for profitability, listed in the "
        "order the parameters are entered.")
    add("")
    lines.extend(_table(["Order", "Factor", "Impact"], [
        [index + 1, _factor_cell(name), _num(value)]
        for index, (name, value) in enumerate(key_factors)
    ]))
    add("")

    add("## 10. Optimization Suggestions")
    add("")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        add(f"{index}. {suggestion}")
    add("")

    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Generate the Markdown feasibility report. Returns the written file path.

    ``analysis_results`` may contain only the core keys returned by
    analyze_costs_and_profits (optionally with the sensitivity keys merged in).
    Any missing detail is recomputed from the project so the report is complete.
    """
    prediction = predict_daily_orders(project)
    results: Dict[str, Any] = dict(analyze_costs_and_profits(project, prediction))
    for key, value in dict(analysis_results).items():
        if value is not None:
            results[key] = value

    if "sensitivity_analysis" not in results or "suggestions" not in results:
        computed = perform_sensitivity_analysis(project, results)
        for key, value in computed.items():
            results.setdefault(key, value)

    unit_price = float(results.get("avg_item_price", prediction["effective_unit_price"]))
    write_break_even_chart(project, results, unit_price)

    key_factors = _select_key_factors(results["sensitivity_analysis"])
    markdown = _build_markdown(project, results, prediction, key_factors)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{_safe_stem(project.name)}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
