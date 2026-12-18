"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    build_scenarios,
    compute_break_even_curve,
    perform_sensitivity_analysis,
)
from ..core.constants import PAYBACK_TARGET_MONTHS  # noqa: E402
from ..core.project_models import Project  # noqa: E402

# src/store_forecasting_tool/cli/report_generator.py -> parents[3] is the task root
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    if not math.isfinite(value):
        return "N/A"
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    if not math.isfinite(value):
        return "N/A"
    return f"{value * 100:.2f}%"


def _months(value: float) -> str:
    if not math.isfinite(value):
        return "Not paid back"
    return f"{value:.1f} months"


def _number(value: float, digits: int = 2) -> str:
    if not math.isfinite(value):
        return "N/A"
    return f"{value:,.{digits}f}"


def _draw_chart(project: Project, curve: Dict[str, Any], predicted: float) -> Path:
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(curve["daily_orders"], curve["monthly_revenue"], label="Monthly revenue", color="tab:blue")
    ax.plot(curve["daily_orders"], curve["monthly_total_cost"], label="Monthly total cost", color="tab:red")

    break_even = curve["break_even_daily_orders"]
    if math.isfinite(break_even):
        ax.axvline(break_even, linestyle="--", color="gray",
                   label=f"Break-even: {break_even:.1f} orders/day")
    ax.axvline(predicted, linestyle=":", color="green",
               label=f"Forecast: {predicted:.1f} orders/day")

    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _table(lines: List[str], headers: List[str], rows: List[List[str]]) -> None:
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("|" + "|".join(["---"] * len(headers)) + "|")
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")


def _render_markdown(
    project: Project,
    results: Dict[str, Any],
    scenarios: List[Dict[str, Any]],
    chart_name: str,
) -> str:
    lines: List[str] = []
    add = lines.append

    predicted = float(results["predicted_daily_orders"])
    net_profit = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    break_even = float(results["break_even_daily_orders"])
    feasible = (
        net_profit > 0
        and math.isfinite(payback)
        and payback <= PAYBACK_TARGET_MONTHS
        and (not math.isfinite(break_even) or predicted >= break_even)
    )

    add(f"# Store Feasibility Report: {project.name}")
    add("")
    add(f"- Generated at: {datetime.now():%Y-%m-%d %H:%M}")
    add(f"- City: {project.city}")
    add(f"- Region: {project.area}")
    add(f"- Business district type: {project.business_circle_type}")
    add(f"- Location: longitude {project.longitude}, latitude {project.latitude}")
    add("")

    add("## 1. Key Performance Indicators")
    add("")
    _table(lines, ["Indicator", "Value"], [
        ["Average daily order volume", f"{predicted:.2f} orders"],
        ["Customer unit price", _money(float(results["avg_item_price"]))],
        ["Gross profit margin", _pct(float(results["gross_profit_margin"]))],
        ["Monthly net profit", _money(net_profit)],
        ["Payback period", _months(payback)],
        ["Monthly revenue", _money(float(results["monthly_revenue"]))],
        ["Break-even order volume", f"{_number(break_even, 2)} orders/day"],
        ["Break-even monthly revenue", _money(float(results["break_even_monthly_revenue"]))],
    ])

    add("## 2. Input Parameters")
    add("")
    _table(lines, ["Parameter", "Value"], [
        ["Daily customers (exposure base)", _number(float(project.daily_customers), 0)],
        ["Order conversion base rate", _pct(float(project.conversion_rate))],
        ["Ingredient cost ratio", _pct(float(project.ingredient_cost_ratio))],
        ["Packaging cost ratio", _pct(float(project.packaging_cost_ratio))],
        ["Monthly rent", _money(float(project.monthly_rent))],
        ["Monthly labor cost", _money(float(project.monthly_labor_cost))],
        ["Monthly marketing cost", _money(float(project.monthly_marketing_cost))],
        ["Commission rate", _pct(float(project.commission_rate))],
        ["Platform fee rate", _pct(float(project.platform_fee_rate))],
        ["Initial investment", _money(float(project.initial_investment))],
    ])
    add("### Category composition")
    add("")
    _table(lines, ["Category", "Proportion"],
           [[name, _pct(float(share))] for name, share in project.categories.items()])

    add("## 3. Order Volume Forecast")
    add("")
    _table(lines, ["Metric", "Value"], [
        ["Exposure", _number(float(results.get("exposure", 0.0)))],
        ["In-store conversion rate", _pct(float(results.get("in_store_conversion_rate", 0.0)))],
        ["Order conversion rate", _pct(float(results.get("order_conversion_rate", 0.0)))],
        ["Platform subsidy rate", _pct(float(results.get("platform_subsidy_rate", 0.0)))],
        ["Price elasticity coefficient", _number(float(results.get("price_elasticity_coefficient", 0.0)))],
        ["Subsidy-adjusted unit price", _money(float(results.get("subsidy_adjusted_unit_price", 0.0)))],
        ["Category influence factor", _number(float(results.get("category_influence_factor", 1.0)))],
        ["Decomposition method", str(results.get("decomposition_method", "STL"))],
    ])

    curves = results.get("fluctuation_curves", {}) or {}
    if curves:
        add("### Order fluctuation curves (orders per day)")
        add("")
        rows = []
        for period in ("weekday", "weekend", "holiday"):
            values = curves.get(period, [])
            rows.append([period.capitalize(), ", ".join(f"{v:.2f}" for v in values)])
        _table(lines, ["Period", "Daily orders"], rows)

    add("## 4. Cost Structure and Profitability")
    add("")
    _table(lines, ["Item", "Value"], [
        ["Monthly variable costs", _money(float(results["monthly_variable_costs"]))],
        ["Monthly operating fixed costs", _money(float(results["monthly_operating_fixed_costs"]))],
        ["Depreciation (monthly)", _money(float(results["depreciation_monthly"]))],
        ["Total monthly fixed costs", _money(float(results["monthly_fixed_costs"]))],
        ["Unit contribution per order", _money(float(results["unit_contribution"]))],
        ["Monthly gross profit", _money(float(results["monthly_gross_profit"]))],
        ["Monthly cash flow", _money(float(results["cash_flow_monthly"]))],
        ["Ingredient bulk discount applied", _pct(float(results["ingredient_discount"]))],
        ["Delivery subsidy discount applied", _pct(float(results["platform_fee_discount"]))],
    ])
    cat_rows = []
    for name, info in (results.get("category_contribution") or {}).items():
        cat_rows.append([
            name,
            _pct(float(info["proportion"])),
            _money(float(info["unit_contribution"])),
            _money(float(info["monthly_contribution"])),
        ])
    if cat_rows:
        add("### Contribution margin by category")
        add("")
        _table(lines, ["Category", "Share", "Unit contribution", "Monthly contribution"], cat_rows)

    add("## 5. Break-even Analysis")
    add("")
    add("![Break-even chart](" + chart_name + ")")
    add("")
    _table(lines, ["Scenario", "Daily orders", "Monthly revenue", "Net profit", "Payback"], [
        [
            s["label"],
            _number(float(s["daily_orders"])),
            _money(float(s["monthly_revenue"])),
            _money(float(s["net_profit"])),
            _months(float(s["payback_period_months"])),
        ]
        for s in scenarios
    ])

    add("## 6. Sensitivity Ranking")
    add("")
    add("Impact is the average change in monthly net profit when each factor moves by +/-10%.")
    add("")
    ranking = results.get("sensitivity_analysis", []) or []
    _table(lines, ["Rank", "Factor", "Impact on monthly net profit"], [
        [str(i + 1), str(name), _money(float(score))] for i, (name, score) in enumerate(ranking)
    ])

    add("## 7. Suggestions")
    add("")
    for suggestion in results.get("suggestions", []) or []:
        add(f"- {suggestion}")
    add("")

    add("## 8. Feasibility Conclusion")
    add("")
    if feasible:
        add(f"The project is **feasible**: monthly net profit is positive and the payback period "
            f"({_months(payback)}) is within the {PAYBACK_TARGET_MONTHS}-month target.")
    else:
        add("The project is **not currently feasible** under the present assumptions. "
            "Review the suggestions and sensitivity ranking before committing investment.")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Generate the Markdown feasibility report and break-even chart.

    Returns the path of the written .md file. The break-even chart is written
    to EVALUATION_DIR / f"{project.name}_break_even_chart.png".
    """
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    curve = compute_break_even_curve(project, results)
    scenarios = build_scenarios(project, results)
    chart_path = _draw_chart(project, curve, float(results["predicted_daily_orders"]))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    markdown = _render_markdown(project, results, scenarios, chart_path.name)
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
