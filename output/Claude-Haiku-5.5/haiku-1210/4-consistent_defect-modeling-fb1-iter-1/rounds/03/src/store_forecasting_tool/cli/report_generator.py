"""Markdown feasibility report generation and break-even chart output."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from ..analysis.benchmarks import benchmark_status, get_benchmark
from ..analysis.cost_analyzer import (
    NEVER_PAYBACK_MONTHS,
    SENSITIVITY_FACTORS,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.project_models import FIELD_LABELS, FORECAST_SETTING_FIELDS, NUMERIC_INPUT_FIELDS, Project
from ..paths import EVALUATION_DIR

DAYS_PER_MONTH = 30
KEY_FACTOR_COUNT = 5
PERIOD_LABELS = {"weekday": "Weekday (Mon-Fri)", "weekend": "Weekend (Sat-Sun)", "holiday": "Holiday"}


def _is_finite(value: float) -> bool:
    return value is not None and math.isfinite(value)


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _num(value: float, digits: int = 2) -> str:
    if not _is_finite(value):
        return "Not reachable"
    return f"{value:,.{digits}f}"


def _pct(value: float) -> str:
    if not _is_finite(value):
        return "N/A"
    return f"{value:.2%}"


def _payback_text(value: float) -> str:
    if not _is_finite(value) or value >= NEVER_PAYBACK_MONTHS:
        return "Never (no payback)"
    return f"{value:.1f} months"


def _table(headers: List[str], rows: List[List[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines + [""]


def write_break_even_chart(project: Project, analysis: Dict[str, Any]) -> Path:
    """Draw revenue vs. total cost across order volumes and save it as PNG."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    price = float(analysis["avg_item_price"])
    contribution = float(analysis["contribution_per_order"])
    variable_per_order = price - contribution
    fixed = float(analysis["monthly_fixed_costs"])
    current = float(analysis["predicted_daily_orders"])
    break_even = float(analysis["break_even_orders_per_day"])

    upper = max(current * 2.0, (break_even * 1.5) if _is_finite(break_even) else 0.0, 10.0)
    xs = [upper * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + x * DAYS_PER_MONTH * variable_per_order for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue")
    ax.plot(xs, cost, label="Monthly total cost")
    if _is_finite(break_even):
        ax.axvline(break_even, color="red", linestyle="--",
                   label=f"Break-even: {break_even:.1f} orders/day")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return chart_path


def _input_parameter_rows(project: Project) -> List[List[str]]:
    rows = [
        ["Store name", project.name],
        ["City", project.city],
        ["Region", project.area],
        ["Business district type", project.business_circle_type],
    ]
    for field in NUMERIC_INPUT_FIELDS + FORECAST_SETTING_FIELDS:
        value = getattr(project, field)
        rows.append([FIELD_LABELS[field], f"{value:g}"])
    return rows


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report as Markdown and return its file path (str)."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)
    write_break_even_chart(project, results)  # chart is stored alongside the report

    revenue = results["monthly_revenue"]
    fixed_breakdown = results["fixed_cost_breakdown"]
    variable_breakdown = results["variable_cost_breakdown"]
    current_orders = results["predicted_daily_orders"]
    break_even = results["break_even_orders_per_day"]
    price = results["avg_item_price"]
    contribution = results["contribution_per_order"]
    fixed_total = results["monthly_fixed_costs"]

    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}")
    lines.append("")

    lines.append("## 1. Input Parameters")
    lines.append("")
    lines.extend(_table(["Parameter", "Value"], _input_parameter_rows(project)))

    lines.append("## 2. Category Composition")
    lines.append("")
    shares = project.normalized_categories()
    cat_rows = [[name, f"{project.categories[name]:.2%}", f"{shares[name]:.2%}"]
                for name in project.categories]
    lines.extend(_table(["Category", "Declared proportion", "Normalized share"], cat_rows))

    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    forecast_rows = [
        ["Exposure rate", _pct(prediction["exposure_rate"])],
        ["Exposed customers per day", _num(prediction["exposed_customers"], 1)],
        ["Category match factor", _num(prediction["category_match_factor"], 3)],
        ["In-store conversion rate", _pct(prediction["in_store_conversion_rate"])],
        ["Order conversion rate", _pct(prediction["order_conversion_rate"])],
        ["Subsidy rate", _pct(prediction["subsidy_rate"])],
        ["Price elasticity coefficient", _num(prediction["price_elasticity"], 2)],
        ["Volume multiplier from subsidy", _num(prediction["volume_multiplier"], 4)],
        ["Category influence factor", _num(prediction["category_influence"], 2)],
        ["Average daily orders", _num(current_orders, 2)],
        ["Customer unit price (CNY)", _money(price)],
    ]
    lines.extend(_table(["Metric", "Value"], forecast_rows))

    lines.append("## 4. Volume Fluctuation Curves")
    lines.append("")
    curve_rows = []
    for period in ("weekday", "weekend", "holiday"):
        multipliers = ", ".join(f"{v:.4f}" for v in prediction["fluctuation_curves"][period])
        orders = ", ".join(f"{v:.2f}" for v in prediction["period_daily_orders"][period])
        curve_rows.append([PERIOD_LABELS[period], multipliers, orders])
    lines.extend(_table(["Period type", "Fluctuation multipliers", "Daily orders"], curve_rows))

    lines.append("## 5. Cost Structure (Monthly, CNY)")
    lines.append("")
    cost_rows = []
    for key, amount in fixed_breakdown.items():
        cost_rows.append(["Fixed", key.replace("_", " ").title(), _money(amount)])
    for key, amount in variable_breakdown.items():
        cost_rows.append(["Variable", key.replace("_", " ").title(), _money(amount)])
    cost_rows.append(["Total", "Fixed costs", _money(fixed_total)])
    cost_rows.append(["Total", "Variable costs", _money(results["monthly_variable_costs"])])
    lines.extend(_table(["Type", "Item", "Amount"], cost_rows))

    lines.append("## 6. Key Performance Indicators")
    lines.append("")
    kpi_rows = [
        ["Average daily order volume", _num(current_orders, 2)],
        ["Customer unit price (CNY)", _money(price)],
        ["Monthly revenue (CNY)", _money(revenue)],
        ["Gross profit margin", _pct(results["gross_profit_margin"])],
        ["Net profit, monthly (CNY)", _money(results["net_profit"])],
        ["Net profit margin", _pct(results["net_profit_margin"])],
        ["Payback period", _payback_text(results["payback_period_months"])],
    ]
    lines.extend(_table(["KPI", "Value"], kpi_rows))

    lines.append("## 7. Break-even Analysis")
    lines.append("")
    be_rows = [
        ["Contribution per order (CNY)", _money(contribution)],
        ["Contribution margin ratio", _pct(results["contribution_margin_ratio"])],
        ["Monthly fixed costs (CNY)", _money(fixed_total)],
        ["Break-even orders per day", _num(break_even, 2)],
        ["Break-even monthly revenue (CNY)", _num(results["break_even_monthly_revenue"], 2)],
    ]
    if _is_finite(break_even) and current_orders > 0:
        margin_of_safety = (current_orders - break_even) / current_orders
        be_rows.append(["Margin of safety", _pct(margin_of_safety)])
    lines.extend(_table(["Break-even metric", "Value"], be_rows))

    lines.append("### Order volume scenarios")
    lines.append("")
    scenario_rows = []
    for factor in (0.5, 0.75, 1.0, 1.25, 1.5):
        orders = current_orders * factor
        scenario_revenue = orders * DAYS_PER_MONTH * price
        scenario_profit = orders * DAYS_PER_MONTH * contribution - fixed_total
        scenario_rows.append([
            f"{factor:.0%} of forecast",
            _num(orders, 2),
            _money(scenario_revenue),
            _money(scenario_profit),
        ])
    lines.extend(_table(["Scenario", "Orders per day", "Monthly revenue", "Monthly net profit"], scenario_rows))

    lines.append("## 8. Sensitivity Ranking")
    lines.append("")
    impacts = list(results["sensitivity_analysis"])
    ranked = sorted(impacts, key=lambda item: item[1], reverse=True)
    rank_rows = [
        [str(rank), FIELD_LABELS.get(name, name), f"{impact * 100:.2f}%"]
        for rank, (name, impact) in enumerate(ranked, start=1)
    ]
    lines.extend(_table(["Rank", "Parameter", "Impact on net profit (±10% change)"], rank_rows))

    lines.append("## 9. Key Factors Affecting Profitability")
    lines.append("")
    top_names = {name for name, _ in ranked[:max(KEY_FACTOR_COUNT, 3)]}
    impact_lookup = dict(impacts)
    entry_order = [attr for attr, _ in SENSITIVITY_FACTORS]
    for attr in entry_order:
        if attr in top_names:
            lines.append(
                f"- {FIELD_LABELS.get(attr, attr)}: impact {impact_lookup.get(attr, 0.0) * 100:.2f}%"
            )
    lines.append("")

    lines.append("## 10. Benchmark Comparison")
    lines.append("")
    labor_ratio = fixed_breakdown["core_labor"] / revenue if revenue > 0 else float("inf")
    rent_ratio = fixed_breakdown["rent"] / revenue if revenue > 0 else float("inf")
    marketing_ratio = fixed_breakdown["marketing"] / revenue if revenue > 0 else float("inf")
    bench_items = [
        ("conversion_rate", project.conversion_rate),
        ("ingredient_cost_ratio", results["ingredient_cost_ratio_effective"]),
        ("packaging_cost_ratio", project.packaging_cost_ratio),
        ("labor_cost_ratio", labor_ratio),
        ("rent_cost_ratio", rent_ratio),
        ("marketing_cost_ratio", marketing_ratio),
        ("commission_rate", project.commission_rate),
        ("platform_fee_rate", project.platform_fee_rate),
        ("net_profit_margin", results["net_profit_margin"]),
        ("payback_period_months", results["payback_period_months"]),
    ]
    bench_rows = []
    for metric, actual in bench_items:
        bench = get_benchmark(metric)
        if bench is None:
            continue
        if metric == "payback_period_months":
            actual_text = _payback_text(actual)
            min_text = f"{bench.min_range:g}"
            max_text = f"{bench.max_range:g}"
        else:
            actual_text = _pct(actual)
            min_text = _pct(bench.min_range)
            max_text = _pct(bench.max_range)
        bench_rows.append([metric, actual_text, min_text, max_text, benchmark_status(metric, actual)])
    lines.extend(_table(["Metric", "Actual", "Benchmark min", "Benchmark max", "Status"], bench_rows))

    lines.append("## 11. Improvement Suggestions")
    lines.append("")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
