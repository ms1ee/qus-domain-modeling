"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from dataclasses import fields
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import DAYS_PER_MONTH, perform_sensitivity_analysis  # noqa: E402
from ..core.benchmarks import get_benchmark  # noqa: E402
from ..core.project_models import SENSITIVITY_PARAMETERS, Project  # noqa: E402
from ..core.validation import validate_project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

MIN_KEY_FACTORS = 3
MAX_KEY_FACTORS = 5


def _finite(value: Any) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def _money(value: float) -> str:
    return f"{value:,.2f}" if _finite(value) else "N/A"


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%" if _finite(value) else "N/A"


def _months(value: float) -> str:
    return f"{value:.1f} months" if _finite(value) else "Not paid back"


def _num(value: float, digits: int = 2) -> str:
    return f"{value:,.{digits}f}" if _finite(value) else "Not reachable"


def _ratio(numerator: float, denominator: float) -> float:
    if denominator <= 0:
        return float("inf") if numerator > 0 else 0.0
    return numerator / denominator


def _md_table(headers: List[str], rows: List[List[Any]]) -> List[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell).replace("|", "/") for cell in row) + " |")
    return lines


def _complete_results(project: Project, analysis_results: Mapping[str, Any]) -> Dict[str, Any]:
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        extras = perform_sensitivity_analysis(project, results)
        for key, value in extras.items():
            results.setdefault(key, value)
    return results


def _save_break_even_chart(project: Project, results: Mapping[str, Any]) -> Path:
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"

    predicted = float(results.get("predicted_daily_orders", 0.0))
    price = float(results.get("avg_item_price", project.avg_item_price))
    fixed = float(results.get("monthly_fixed_cost", 0.0))
    unit_variable = float(results.get("unit_variable_cost", 0.0))
    break_even = float(results.get("break_even_daily_orders", float("inf")))

    x_max = max(predicted * 1.8, 10.0)
    if _finite(break_even):
        x_max = max(x_max, break_even * 1.5)
    xs = [x_max * i / 100 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + x * DAYS_PER_MONTH * unit_variable for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue")
    ax.plot(xs, cost, label="Monthly total cost")
    if _finite(break_even):
        ax.scatter(
            [break_even],
            [break_even * DAYS_PER_MONTH * price],
            color="red",
            zorder=5,
            label=f"Break-even ({break_even:.1f} orders/day)",
        )
    ax.scatter(
        [predicted],
        [predicted * DAYS_PER_MONTH * price],
        color="green",
        zorder=5,
        label=f"Predicted ({predicted:.1f} orders/day)",
    )
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _conclusion(results: Mapping[str, Any]) -> str:
    net = float(results.get("net_profit", 0.0))
    payback = float(results.get("payback_period_months", float("inf")))
    bm_payback = get_benchmark("payback_period_months")
    if net > 0 and payback <= bm_payback:
        return (
            f"FEASIBLE: the store is profitable (net profit {_money(net)} per month) and pays back "
            f"within the {bm_payback:.0f}-month benchmark."
        )
    if net > 0:
        return (
            f"CONDITIONALLY FEASIBLE: the store is profitable (net profit {_money(net)} per month), "
            f"but the payback period ({_months(payback)}) exceeds the {bm_payback:.0f}-month benchmark."
        )
    return (
        f"NOT FEASIBLE UNDER CURRENT ASSUMPTIONS: the forecast net profit is {_money(net)} per month. "
        "Revisit traffic, pricing and cost assumptions."
    )


def _build_markdown(project: Project, results: Mapping[str, Any], chart_path: Path) -> str:
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"Generated at: {datetime.now().isoformat(timespec='seconds')}")
    add("")

    add("## 1. Store Profile")
    add("")
    profile_rows = [
        ["Store name", project.name],
        ["City", project.city],
        ["Region", project.area],
        ["Business district type", project.business_circle_type],
        ["Longitude", f"{project.longitude:.6f}"],
        ["Latitude", f"{project.latitude:.6f}"],
    ]
    lines.extend(_md_table(["Item", "Value"], profile_rows))
    add("")

    add("## 2. Input Parameters")
    add("")
    input_rows: List[List[Any]] = []
    for f in fields(Project):
        if f.name in ("name", "city", "area", "business_circle_type", "longitude", "latitude"):
            continue
        value = getattr(project, f.name)
        if f.name == "categories":
            text = ", ".join(f"{k}: {v * 100:.1f}%" for k, v in value.items())
            input_rows.append([f.name, text])
        elif f.name.endswith("_rate") or f.name.endswith("_ratio") or f.name == "conversion_rate":
            input_rows.append([f.name, _pct(value)])
        else:
            input_rows.append([f.name, _num(value)])
    lines.extend(_md_table(["Parameter", "Value"], input_rows))
    add("")

    settings = results.get("forecast_settings", {})
    add("## 3. Forecast Summary")
    add("")
    period = results.get("period_averages", {})
    forecast_rows = [
        ["Exposure rate", _pct(float(results.get("exposure_rate", 0.0)))],
        ["In-store conversion rate", _pct(float(results.get("store_conversion_rate", 0.0)))],
        ["Order conversion rate", _pct(float(results.get("order_conversion_rate", 0.0)))],
        ["Platform subsidy rate", _pct(float(settings.get("subsidy_rate", 0.0)))],
        ["Price elasticity coefficient", _num(float(settings.get("price_elasticity", 0.0)))],
        ["Category influence factor", _num(float(settings.get("category_influence", 1.0)))],
        ["Weekday average orders/day", _num(float(period.get("weekday", 0.0)))],
        ["Weekend average orders/day", _num(float(period.get("weekend", 0.0)))],
        ["Holiday average orders/day", _num(float(period.get("holiday", 0.0)))],
    ]
    lines.extend(_md_table(["Metric", "Value"], forecast_rows))
    add("")

    add("## 4. Key Performance Indicators")
    add("")
    kpi_rows = [
        ["Average daily orders", _num(float(results.get("predicted_daily_orders", 0.0)), 1)],
        ["Customer unit price (after subsidy, CNY)", _money(float(results.get("avg_item_price", 0.0)))],
        ["Gross profit margin", _pct(float(results.get("gross_profit_margin", 0.0)))],
        ["Net profit (CNY per month)", _money(float(results.get("net_profit", 0.0)))],
        ["Payback period", _months(float(results.get("payback_period_months", float("inf"))))],
    ]
    lines.extend(_md_table(["KPI", "Value"], kpi_rows))
    add("")

    add("## 5. Break-even Analysis")
    add("")
    be_rows = [
        ["Unit contribution (CNY per order)", _money(float(results.get("unit_contribution", 0.0)))],
        ["Contribution margin rate", _pct(float(results.get("contribution_margin_rate", 0.0)))],
        ["Monthly fixed cost (CNY)", _money(float(results.get("monthly_fixed_cost", 0.0)))],
        ["Break-even orders per day", _num(float(results.get("break_even_daily_orders", float("inf"))), 1)],
        ["Break-even orders per month", _num(float(results.get("break_even_monthly_orders", float("inf"))), 1)],
        ["Break-even monthly revenue (CNY)", _money(float(results.get("break_even_revenue", float("inf"))))],
    ]
    predicted = float(results.get("predicted_daily_orders", 0.0))
    break_even = float(results.get("break_even_daily_orders", float("inf")))
    margin_of_safety = (predicted - break_even) / predicted if _finite(break_even) and predicted > 0 else float("nan")
    be_rows.append(["Margin of safety", _pct(margin_of_safety)])
    lines.extend(_md_table(["Metric", "Value"], be_rows))
    add("")
    add(f"Break-even chart saved to: `{chart_path}`")
    add("")

    add("### 5.1 Volume Scenarios")
    add("")
    scenario_rows: List[List[Any]] = []
    for sc in results.get("scenarios", []):
        scenario_rows.append([
            _pct(float(sc.get("volume_ratio", 0.0))),
            _num(float(sc.get("daily_orders", 0.0)), 1),
            _money(float(sc.get("monthly_revenue", 0.0))),
            _money(float(sc.get("total_cost", 0.0))),
            _money(float(sc.get("net_profit", 0.0))),
        ])
    lines.extend(_md_table(
        ["Volume vs forecast", "Orders/day", "Monthly revenue", "Monthly total cost", "Monthly net profit"],
        scenario_rows,
    ))
    add("")

    add("## 6. Sensitivity Ranking (by degree of impact)")
    add("")
    ranking = [(str(name), float(impact)) for name, impact in results.get("sensitivity_analysis", [])]
    rank_rows = [[i, name, _money(impact)] for i, (name, impact) in enumerate(ranking, 1)]
    lines.extend(_md_table(["Rank", "Factor", "Net profit swing for +/-10% (CNY/month)"], rank_rows))
    add("")

    add("## 7. Key Profitability Factors (in parameter entry order)")
    add("")
    top_count = min(MAX_KEY_FACTORS, max(MIN_KEY_FACTORS, len(ranking)))
    top_names = {name for name, _ in ranking[:top_count]}
    impact_map = dict(ranking)
    rank_map = {name: i for i, (name, _) in enumerate(ranking, 1)}
    key_rows: List[List[Any]] = []
    for name in SENSITIVITY_PARAMETERS:
        if name in top_names:
            key_rows.append([name, rank_map.get(name, "-"), _money(impact_map.get(name, 0.0))])
    lines.extend(_md_table(["Factor", "Impact rank", "Net profit swing (CNY/month)"], key_rows))
    add("")

    add("## 8. Category Contribution")
    add("")
    cat_rows = [
        [
            c.get("name", ""),
            _pct(float(c.get("proportion", 0.0))),
            _money(float(c.get("unit_price", 0.0))),
            _money(float(c.get("unit_contribution", 0.0))),
            _pct(float(c.get("contribution_margin_rate", 0.0))),
        ]
        for c in results.get("category_contributions", [])
    ]
    lines.extend(_md_table(
        ["Category", "Share", "Unit price (CNY)", "Unit contribution (CNY)", "Contribution margin"],
        cat_rows,
    ))
    add("")

    add("## 9. Benchmark Comparison")
    add("")
    revenue = float(results.get("monthly_revenue", 0.0))
    gm = float(results.get("gross_profit_margin", 0.0))
    payback = float(results.get("payback_period_months", float("inf")))
    bench_rows = [
        ["Gross profit margin", _pct(gm), _pct(get_benchmark("gross_profit_margin")),
         "Meets" if gm >= get_benchmark("gross_profit_margin") else "Below"],
        ["Ingredient cost ratio", _pct(project.ingredient_cost_ratio), _pct(get_benchmark("ingredient_cost_ratio")),
         "Within" if project.ingredient_cost_ratio <= get_benchmark("ingredient_cost_ratio") else "Above"],
        ["Rent to revenue", _pct(_ratio(project.monthly_rent, revenue)), _pct(get_benchmark("rent_to_revenue")),
         "Within" if _ratio(project.monthly_rent, revenue) <= get_benchmark("rent_to_revenue") else "Above"],
        ["Labour to revenue", _pct(_ratio(project.monthly_labor_cost, revenue)), _pct(get_benchmark("labor_to_revenue")),
         "Within" if _ratio(project.monthly_labor_cost, revenue) <= get_benchmark("labor_to_revenue") else "Above"],
        ["Order conversion rate", _pct(project.conversion_rate), _pct(get_benchmark("conversion_rate")),
         "Meets" if project.conversion_rate >= get_benchmark("conversion_rate") else "Below"],
        ["Payback period (months)", _num(payback, 1) if _finite(payback) else "Not paid back",
         f"{get_benchmark('payback_period_months'):.0f}",
         "Within" if payback <= get_benchmark("payback_period_months") else "Above"],
    ]
    lines.extend(_md_table(["Metric", "Store", "Benchmark", "Status"], bench_rows))
    add("")

    add("## 10. Improvement Suggestions")
    add("")
    for i, suggestion in enumerate(results.get("suggestions", []), 1):
        add(f"{i}. {suggestion}")
    add("")

    add("## 11. Validation Notes")
    add("")
    errors, warnings = validate_project(project)
    if not errors and not warnings:
        add("- No validation issues found.")
    for message in errors:
        add(f"- Error: {message}")
    for message in warnings:
        add(f"- Warning: {message}")
    add("")

    add("## 12. Feasibility Conclusion")
    add("")
    add(_conclusion(results))
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Mapping[str, Any]) -> str:
    """Write the feasibility report (Markdown) and the break-even chart (PNG).

    analysis_results may include the perform_sensitivity_analysis keys; if they
    are missing they are computed here. Returns the path of the written .md file.
    """
    results = _complete_results(project, analysis_results)
    chart_path = _save_break_even_chart(project, results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(_build_markdown(project, results, chart_path), encoding="utf-8")
    return str(report_path)
