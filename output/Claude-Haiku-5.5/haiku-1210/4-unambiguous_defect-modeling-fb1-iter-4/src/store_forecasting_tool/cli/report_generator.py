"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from ..analysis.cost_analyzer import (
    DAYS_PER_MONTH,
    REQUIRED_METRIC_KEYS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.project_models import Project
from ..core.validation import BENCHMARKS, validate_project

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
FEASIBILITY_PAYBACK_LIMIT_MONTHS = 36.0


def _fmt_money(value: float) -> str:
    return "N/A" if math.isinf(value) else f"{value:,.2f}"


def _fmt_pct(value: float) -> str:
    return "N/A" if math.isinf(value) else f"{value * 100:.1f}%"


def _fmt_months(value: float) -> str:
    return "Never (no payback)" if math.isinf(value) else f"{value:.1f}"


def _fmt_orders(value: float) -> str:
    return "N/A" if math.isinf(value) else f"{value:.1f}"


def _safe_ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator > 0 else math.inf


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _ensure_complete(project: Project, analysis_results: dict) -> dict:
    """Merge the analysis results with missing economic and sensitivity keys."""
    merged = dict(analysis_results)
    if not all(key in merged for key in REQUIRED_METRIC_KEYS):
        merged.update(analyze_costs_and_profits(project, predict_daily_orders(project)))
    if "sensitivity_analysis" not in merged or "suggestions" not in merged:
        merged.update(perform_sensitivity_analysis(project, merged))
    return merged


def _draw_break_even_chart(project: Project, results: dict, path: Path) -> bool:
    """Draw the break-even chart. Returns False if the chart could not be drawn."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:  # matplotlib unavailable: report is still produced
        return False

    orders = float(results["predicted_daily_orders"])
    unit_price = float(results["customer_unit_price"])
    variable = float(results["variable_cost_per_order"])
    fixed_daily = float(results["fixed_costs_monthly"]) / DAYS_PER_MONTH
    break_even = float(results["break_even_orders_per_day"])

    upper = max(orders * 1.6, 10.0)
    if not math.isinf(break_even):
        upper = max(upper, break_even * 1.6)
    xs = [upper * i / 100.0 for i in range(101)]
    revenue = [x * unit_price for x in xs]
    cost = [fixed_daily + x * variable for x in xs]
    profit = [r - c for r, c in zip(revenue, cost)]

    fig, (ax_left, ax_right) = plt.subplots(1, 2, figsize=(12, 5))

    ax_left.plot(xs, revenue, label="Revenue", color="tab:blue")
    ax_left.plot(xs, cost, label="Total cost", color="tab:orange")
    if not math.isinf(break_even):
        ax_left.axvline(break_even, linestyle="--", color="red",
                        label=f"Break-even ({break_even:.1f} orders/day)")
    ax_left.axvline(orders, linestyle=":", color="green", label=f"Forecast ({orders:.1f} orders/day)")
    ax_left.set_xlabel("Daily orders")
    ax_left.set_ylabel("Daily amount (CNY)")
    ax_left.set_title("Break-even analysis")
    ax_left.legend()
    ax_left.grid(True, alpha=0.3)

    ax_right.plot(xs, profit, color="tab:purple", label="Daily profit")
    ax_right.axhline(0.0, color="black", linewidth=0.8)
    ax_right.axvline(orders, linestyle=":", color="green", label="Forecast volume")
    ax_right.set_xlabel("Daily orders")
    ax_right.set_ylabel("Daily profit (CNY)")
    ax_right.set_title("Profit under order volume scenarios")
    ax_right.legend()
    ax_right.grid(True, alpha=0.3)

    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return True


def _benchmark_rows(project: Project, results: dict) -> List[List[str]]:
    labor_ratio = _safe_ratio(project.monthly_labor_cost, results["monthly_revenue"])
    rent_ratio = _safe_ratio(project.monthly_rent, results["monthly_revenue"])
    metrics = [
        ("gross_profit_margin", results["gross_profit_margin"]),
        ("ingredient_cost_ratio", project.ingredient_cost_ratio),
        ("labor_cost_ratio", labor_ratio),
        ("rent_cost_ratio", rent_ratio),
        ("net_profit_margin", results["net_profit_margin"]),
        ("conversion_rate", project.conversion_rate),
        ("payback_period_months", results["payback_period_months"]),
    ]
    rows: List[List[str]] = []
    for key, value in metrics:
        bench = BENCHMARKS[key]
        if math.isinf(value):
            status = "Fail"
            shown = "N/A"
        else:
            ok = value >= bench.benchmark_value if bench.higher_is_better else value <= bench.benchmark_value
            status = "Meets" if ok else ("Below benchmark" if bench.higher_is_better else "Above benchmark")
            shown = _fmt_months(value) if key == "payback_period_months" else _fmt_pct(value)
        target = f"{bench.benchmark_value:g}" if key == "payback_period_months" else _fmt_pct(bench.benchmark_value)
        rows.append([key, shown, target, status])
    return rows


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report in Markdown and the break-even chart PNG.

    Returns the path of the written ``.md`` file.
    """
    results = _ensure_complete(project, analysis_results)
    prediction = predict_daily_orders(project)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    chart_name = f"{project.name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    chart_ok = _draw_break_even_chart(project, results, chart_path)

    errors, warnings = validate_project(project)
    payback = results["payback_period_months"]
    feasible = (results["net_profit"] > 0 and not math.isinf(payback)
                and payback <= FEASIBILITY_PAYBACK_LIMIT_MONTHS)
    verdict = "FEASIBLE" if feasible else "NOT YET FEASIBLE"

    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")
    lines.append(f"**Conclusion: {verdict}**")
    lines.append("")

    lines.append("## 1. Project Overview")
    lines.append("")
    lines += _md_table(
        ["Item", "Value"],
        [
            ["City", project.city or "-"],
            ["Region", project.area or "-"],
            ["Business district type", project.business_circle_type or "-"],
            ["Coordinates (lon, lat)", f"{project.longitude:.5f}, {project.latitude:.5f}"],
            ["Initial investment (CNY)", _fmt_money(project.initial_investment)],
        ],
    )
    lines.append("")

    lines.append("## 2. Order Volume Forecast")
    lines.append("")
    lines += _md_table(
        ["Stage", "Value"],
        [
            ["Exposure count (location adjusted)", f"{prediction['exposure_count']:.1f}"],
            ["Location factor", f"{prediction['location_factor']:.2f}"],
            ["In-store conversion rate", _fmt_pct(prediction["in_store_conversion_rate"])],
            ["Category match factor", f"{prediction['category_match_factor']:.3f}"],
            ["Order conversion rate", _fmt_pct(prediction["order_conversion_rate"])],
            ["Platform subsidy rate", _fmt_pct(prediction["subsidy_rate"])],
            ["Price elasticity", f"{prediction['price_elasticity']:.2f}"],
            ["Category influence factor", f"{prediction['category_influence_factor']:.2f}"],
            ["Predicted average daily orders", _fmt_orders(results["predicted_daily_orders"])],
        ],
    )
    lines.append("")

    lines.append("## 3. Key Performance Indicators")
    lines.append("")
    lines += _md_table(
        ["KPI", "Value", "Unit"],
        [
            ["Average daily order volume", _fmt_orders(results["predicted_daily_orders"]), "orders/day"],
            ["Customer unit price (after subsidy)", _fmt_money(results["customer_unit_price"]), "CNY"],
            ["Gross profit margin", _fmt_pct(results["gross_profit_margin"]), "%"],
            ["Net profit (monthly)", _fmt_money(results["net_profit"]), "CNY/month"],
            ["Net profit margin", _fmt_pct(results["net_profit_margin"]), "%"],
            ["Payback period", _fmt_months(payback), "months"],
        ],
    )
    lines.append("")
    lines.append("### Benchmark comparison")
    lines.append("")
    lines += _md_table(["Metric", "Store value", "Benchmark", "Status"], _benchmark_rows(project, results))
    lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    breakdown = results["fixed_cost_breakdown"]
    lines.append("### Fixed costs (monthly)")
    lines.append("")
    lines += _md_table(
        ["Cost item", "Amount (CNY/month)"],
        [
            ["Rent", _fmt_money(breakdown["rent"])],
            ["Core personnel salaries", _fmt_money(breakdown["labor"])],
            ["Promotional expenses", _fmt_money(breakdown["marketing"])],
            ["Equipment depreciation (36 months)", _fmt_money(breakdown["depreciation"])],
            ["**Total fixed**", _fmt_money(results["fixed_costs_monthly"])],
        ],
    )
    lines.append("")
    lines.append("### Variable costs (per order)")
    lines.append("")
    lines += _md_table(
        ["Cost item", "Amount (CNY/order)"],
        [
            ["Ingredients", _fmt_money(results["ingredient_cost_per_order"])],
            ["Packaging", _fmt_money(results["packaging_cost_per_order"])],
            ["Commission", _fmt_money(results["commission_per_order"])],
            ["Platform fee", _fmt_money(results["platform_fee_per_order"])],
            ["**Total variable**", _fmt_money(results["variable_cost_per_order"])],
        ],
    )
    lines.append("")
    lines.append("### Tiered cost rules applied")
    lines.append("")
    for note in results.get("tier_notes", []):
        lines.append(f"- {note}")
    lines.append("")

    lines.append("## 5. Contribution Margin")
    lines.append("")
    lines += _md_table(
        ["Metric", "Value"],
        [
            ["Unit contribution (CNY/order)", _fmt_money(results["unit_contribution"])],
            ["Contribution margin rate", _fmt_pct(results["contribution_margin_rate"])],
        ],
    )
    lines.append("")

    lines.append("## 6. Break-even Analysis")
    lines.append("")
    lines += _md_table(
        ["Metric", "Value"],
        [
            ["Break-even order volume", f"{_fmt_orders(results['break_even_orders_per_day'])} orders/day"],
            ["Break-even revenue", f"{_fmt_money(results['break_even_revenue_per_day'])} CNY/day"],
        ],
    )
    lines.append("")
    if chart_ok:
        lines.append(f"![Break-even chart]({chart_name})")
    else:
        lines.append("Break-even chart could not be rendered in this environment.")
    lines.append("")

    lines.append("## 7. Demand Curves by Time Period")
    lines.append("")
    curve_rows = []
    for ptype, curve in prediction["demand_curves"].items():
        curve_rows.append([ptype, f"{curve['mean_orders']:.1f}", curve["trend_component"],
                           curve["seasonal_component"], curve["residual_component"]])
    lines += _md_table(["Period", "Mean orders/day", "Trend", "Seasonal", "Residual"], curve_rows)
    lines.append("")

    lines.append("## 8. Sensitivity Analysis")
    lines.append("")
    lines += _md_table(
        ["Factor", "Impact on monthly net profit"],
        [[label, f"{impact:+.2f}%"] for label, impact in results["sensitivity_analysis"]],
    )
    lines.append("")
    lines.append("Key factors affecting profitability are ranked by absolute impact.")
    lines.append("")

    lines.append("## 9. Improvement Suggestions")
    lines.append("")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")

    lines.append("## 10. Data Validation")
    lines.append("")
    if errors:
        lines.append("Errors:")
        lines += [f"- {msg}" for msg in errors]
    else:
        lines.append("No validation errors.")
    if warnings:
        lines.append("")
        lines.append("Warnings:")
        lines += [f"- {msg}" for msg in warnings]
    lines.append("")

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return str(md_path)
