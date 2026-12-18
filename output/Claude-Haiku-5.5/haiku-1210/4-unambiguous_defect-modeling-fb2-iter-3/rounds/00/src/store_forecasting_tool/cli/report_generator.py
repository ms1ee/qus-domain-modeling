"""Markdown feasibility report generation with break-even chart."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    MAX_BREAK_EVEN_DAILY_ORDERS,
    build_break_even_curve,
    build_break_even_scenarios,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.benchmarks import compare_indicators  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _merge_sensitivity(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(analysis_results)
    if "suggestions" not in merged or "sensitivity_analysis" not in merged:
        merged.update(perform_sensitivity_analysis(project, merged))
    return merged


def _fmt(value: Any, digits: int = 2) -> str:
    if isinstance(value, (int, float)):
        return f"{value:,.{digits}f}"
    return str(value)


def _save_break_even_chart(project: Project, curve: Dict[str, Any],
                           scenarios: List[Dict[str, Any]]) -> Path:
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"

    figure, (axis_left, axis_right) = plt.subplots(1, 2, figsize=(13, 5))

    axis_left.plot(curve["daily_orders"], curve["revenue"], label="Monthly revenue", color="tab:blue")
    axis_left.plot(curve["daily_orders"], curve["total_cost"], label="Monthly total cost", color="tab:orange")
    break_even = curve["break_even_daily_orders"]
    if break_even < MAX_BREAK_EVEN_DAILY_ORDERS:
        axis_left.axvline(break_even, color="red", linestyle="--",
                          label=f"Break-even: {break_even:.1f} orders/day")
    axis_left.set_xlabel("Daily orders")
    axis_left.set_ylabel("Monthly amount")
    axis_left.set_title("Break-even analysis")
    axis_left.legend()
    axis_left.grid(alpha=0.3)

    names = [scenario["name"] for scenario in scenarios]
    profits = [scenario["profit"] for scenario in scenarios]
    colors = ["tab:green" if profit >= 0 else "tab:red" for profit in profits]
    axis_right.barh(names, profits, color=colors)
    axis_right.axvline(0, color="black", linewidth=0.8)
    axis_right.set_xlabel("Monthly net profit")
    axis_right.set_title("Profit under scenarios")
    axis_right.invert_yaxis()
    for index, scenario in enumerate(scenarios):
        be = scenario["break_even_daily_orders"]
        label = f"BE {be:.1f}/day" if be < MAX_BREAK_EVEN_DAILY_ORDERS else "BE n/a"
        axis_right.text(scenario["profit"], index, f" {label}", va="center", fontsize=8)

    figure.tight_layout()
    figure.savefig(chart_path, dpi=120)
    plt.close(figure)
    return chart_path


def _table(headers: List[str], rows: List[List[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return lines


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write a Markdown feasibility report and break-even chart. Returns the report path."""
    merged = _merge_sensitivity(project, analysis_results)
    prediction = predict_daily_orders(project)
    curve = build_break_even_curve(project, merged)
    scenarios = build_break_even_scenarios(project, merged)
    chart_path = _save_break_even_chart(project, curve, scenarios)
    indicators = compare_indicators(project, merged)

    break_even = float(merged.get("break_even_daily_orders", curve["break_even_daily_orders"]))
    be_text = f"{break_even:.1f} orders/day" if break_even < MAX_BREAK_EVEN_DAILY_ORDERS else "not reachable"

    lines: List[str] = []
    lines.append(f"# Feasibility Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")
    lines.append("## 1. Project Overview")
    lines.append("")
    lines.extend(_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Coordinates (lat, lon)", f"{project.latitude:.5f}, {project.longitude:.5f}"],
            ["Category mix", ", ".join(f"{k}: {v * 100:.1f}%" for k, v in project.categories.items())],
            ["Platform subsidy rate", f"{project.platform_subsidy_rate * 100:.1f}%"],
            ["Price elasticity coefficient", _fmt(project.price_elasticity_coefficient)],
            ["Category influence factor", _fmt(project.category_influence_factor)],
        ],
    ))
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.extend(_table(
        ["Indicator", "Value", "Unit", "Benchmark"],
        [
            [
                indicator.name,
                _fmt(indicator.value, 3 if indicator.unit == "ratio" else 2),
                indicator.unit,
                (f"{_fmt(indicator.benchmark.benchmark_value, 2)} ({indicator.benchmark.industry})"
                 if indicator.benchmark else "-"),
            ]
            for indicator in indicators
        ],
    ))
    lines.append("")
    lines.append(f"- Payback status: {merged.get('payback_status', '')}")
    lines.append(f"- Break-even order volume: {be_text}")
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    lines.append(f"- Exposure rate: {prediction['exposure_rate'] * 100:.1f}%")
    lines.append(f"- In-store conversion rate: {prediction['in_store_conversion_rate'] * 100:.2f}%")
    lines.append(f"- Order conversion rate: {prediction['order_conversion_rate'] * 100:.2f}%")
    lines.append("")
    curves = prediction["order_volume_curves"]
    lines.extend(_table(
        ["Period", "Daily orders", "Trend", "Seasonal", "Residual"],
        [
            [
                period,
                _fmt(values["daily_order_volume"]),
                _fmt(values["trend_component"]),
                _fmt(values["seasonal_component"]),
                _fmt(values["residual_component"]),
            ]
            for period, values in curves.items()
        ],
    ))
    lines.append("")

    lines.append("## 4. Cost Structure and Profitability")
    lines.append("")
    lines.extend(_table(
        ["Item", "Monthly value"],
        [
            ["Monthly revenue", _fmt(merged.get("monthly_revenue", 0.0))],
            ["Ingredient cost", _fmt(merged.get("ingredient_cost", 0.0))],
            ["Packaging cost", _fmt(merged.get("packaging_cost", 0.0))],
            ["Commission cost", _fmt(merged.get("commission_cost", 0.0))],
            ["Platform fee cost", _fmt(merged.get("platform_fee_cost", 0.0))],
            ["Fixed cost (incl. depreciation)", _fmt(merged.get("total_fixed_cost", 0.0))],
            ["Net profit", _fmt(merged.get("net_profit", 0.0))],
        ],
    ))
    lines.append("")
    lines.append(f"- Ingredient bulk discount applied: {merged.get('ingredient_discount_rate', 0.0) * 100:.1f}%")
    lines.append(f"- Unit contribution per order: {_fmt(merged.get('unit_contribution', 0.0))}")
    lines.append(f"- Contribution margin ratio: {_fmt(merged.get('contribution_margin_ratio', 0.0), 3)}")
    category_contribution = merged.get("category_contribution", {})
    if category_contribution:
        lines.append("- Category contribution per order:")
        for name, value in category_contribution.items():
            lines.append(f"  - {name}: {_fmt(value)}")
    lines.append("")

    lines.append("## 5. Break-even Analysis")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_path.name})")
    lines.append("")
    lines.extend(_table(
        ["Scenario", "Daily orders", "Monthly net profit", "Break-even orders/day"],
        [
            [
                scenario["name"],
                _fmt(scenario["order_volume"]),
                _fmt(scenario["profit"]),
                (_fmt(scenario["break_even_daily_orders"])
                 if scenario["break_even_daily_orders"] < MAX_BREAK_EVEN_DAILY_ORDERS else "n/a"),
            ]
            for scenario in scenarios
        ],
    ))
    lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    sensitivity = merged.get("sensitivity_analysis", [])
    lines.extend(_table(
        ["Rank", "Factor", "Monthly net profit swing (+/-10%)"],
        [[str(rank), name, _fmt(value)] for rank, (name, value) in enumerate(sensitivity, start=1)],
    ))
    lines.append("")

    lines.append("## 7. Improvement Suggestions")
    lines.append("")
    for index, suggestion in enumerate(merged.get("suggestions", []), start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
