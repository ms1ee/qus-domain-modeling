"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    SENSITIVITY_FACTORS,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project  # noqa: E402
from ..core.validation import benchmark_comparison  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
DAYS_PER_MONTH = 30
SCENARIO_FACTORS = ((0.8, "-20%"), (1.0, "Base"), (1.2, "+20%"))


def _finite(value: float) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def _money(value: float) -> str:
    if not _finite(value):
        return "inf"
    return f"{value:.2f}"


def _number(value: float, digits: int = 2) -> str:
    if not _finite(value):
        return "inf"
    return f"{value:.{digits}f}"


def _pct(value: float) -> str:
    if not _finite(value):
        return "inf"
    return f"{value * 100:.2f}%"


def _raw(value: float) -> str:
    return repr(float(value))


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _draw_break_even_chart(
    project: Project, results: Dict[str, Any], chart_path: Path
) -> None:
    price = float(results["avg_item_price"])
    variable = float(results["unit_variable_cost"])
    fixed = float(results["monthly_fixed_costs"])
    predicted = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_orders_per_day"])

    max_orders = max(predicted * 2.0, 10.0)
    if _finite(break_even):
        max_orders = max(max_orders, break_even * 1.5)

    xs = [max_orders * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + x * DAYS_PER_MONTH * variable for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, cost, label="Monthly total cost", color="tab:orange")

    for factor, label in SCENARIO_FACTORS:
        x_value = predicted * factor
        ax.axvline(x_value, linestyle=":", color="gray")
        ax.annotate(
            f"{label} ({x_value:.0f}/day)",
            xy=(x_value, 0),
            xytext=(4, 8),
            textcoords="offset points",
            fontsize=8,
            color="gray",
        )

    if _finite(break_even):
        ax.scatter([break_even], [break_even * DAYS_PER_MONTH * price],
                   color="red", zorder=5, label="Break-even point")

    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)


def _section_overview(project: Project) -> List[str]:
    rows = [
        ["Store name", project.name],
        ["City", project.city],
        ["Region / area", project.area],
        ["Business district type", project.business_circle_type],
        ["Longitude", f"{project.longitude:.6f}"],
        ["Latitude", f"{project.latitude:.6f}"],
        ["Average item price (list)", _money(project.avg_item_price)],
        ["Daily customer flow", _number(project.daily_customers, 0)],
        ["Order conversion rate", _pct(project.conversion_rate)],
        ["Initial investment", _money(project.initial_investment)],
    ]
    lines = ["## 1. Project Overview", "", _table(["Item", "Value"], rows), ""]
    lines += ["### Category composition", ""]
    cat_rows = [[name, _pct(ratio)] for name, ratio in project.categories.items()]
    if not cat_rows:
        cat_rows = [["(none)", "-"]]
    lines += [_table(["Category", "Proportion"], cat_rows), ""]
    return lines


def _section_kpi(results: Dict[str, Any]) -> List[str]:
    rows = [
        ["Average daily order volume", _number(results["predicted_daily_orders"])],
        ["Customer unit price (after subsidy)", _money(results["avg_item_price"])],
        ["Gross profit margin", _pct(results["gross_profit_margin"])],
        ["Net profit (monthly)", _money(results["net_profit"])],
        ["Payback period (months)", _number(results["payback_period_months"], 1)],
    ]
    raw_rows = [
        ["Average daily order volume", _raw(results["predicted_daily_orders"])],
        ["Customer unit price (after subsidy)", _raw(results["avg_item_price"])],
        ["Gross profit margin (ratio)", _raw(results["gross_profit_margin"])],
        ["Net profit (monthly)", _raw(results["net_profit"])],
        ["Payback period (months)", _raw(results["payback_period_months"])],
    ]
    return ["## 2. Key Performance Indicators", "",
            _table(["Indicator", "Value"], rows), "",
            "### KPI values (full precision)", "",
            _table(["Indicator", "Numeric value"], raw_rows), ""]


def _section_forecast(results: Dict[str, Any]) -> List[str]:
    rows = [
        ["Exposure prediction", _number(results.get("exposure_prediction", 0.0))],
        ["Location exposure factor", _number(results.get("exposure_factor", 1.0), 3)],
        ["Category match factor", _number(results.get("category_match_factor", 1.0), 3)],
        ["In-store conversion rate", _pct(results.get("in_store_conversion_rate", 0.0))],
        ["Order conversion rate", _pct(results.get("order_conversion_rate", 0.0))],
        ["Platform subsidy rate", _pct(results.get("subsidy_rate", 0.0))],
        ["Price elasticity coefficient", _number(results.get("price_elasticity_coefficient", 0.0))],
        ["Category influence factor", _number(results.get("category_influence_factor", 1.0), 3)],
        ["Predicted daily orders", _number(results["predicted_daily_orders"])],
    ]
    lines = ["## 3. Order Volume Forecast", "",
             _table(["Parameter", "Value"], rows), ""]
    hourly = results.get("volume_curves", {})
    if hourly:
        summary_rows = []
        for period, values in hourly.items():
            if not values:
                continue
            peak_hour = max(range(len(values)), key=lambda h: values[h])
            summary_rows.append([
                period,
                f"{peak_hour:02d}:00",
                _number(values[peak_hour]),
                _number(sum(values)),
            ])
        lines += ["### Hourly order distribution summary (orders)", "",
                  _table(["Period type", "Peak hour", "Peak orders per hour",
                          "Daily total"], summary_rows), ""]
        lines += [f"Decomposition method: {results.get('volume_curve_method', 'STL')}", ""]
    return lines


def _section_costs(results: Dict[str, Any]) -> List[str]:
    revenue = float(results["monthly_revenue"])
    rows = []
    for item in results.get("cost_structure", []):
        amount = float(item["monthly_amount"])
        share = amount / revenue if revenue > 0 else 0.0
        rows.append([item["name"], item["behavior"], _money(amount), _pct(share)])
    rows.append(["Total monthly revenue", "-", _money(revenue), "100.00%"])
    lines = ["## 4. Cost Structure Analysis", "",
             _table(["Cost item", "Behavior", "Monthly amount", "Share of revenue"], rows), ""]

    cat_rows = []
    for name, info in results.get("category_contributions", {}).items():
        cat_rows.append([name, _pct(info["proportion"]),
                         _money(info["unit_contribution"]),
                         _money(info["monthly_contribution"])])
    if cat_rows:
        lines += ["### Contribution by category", "",
                  _table(["Category", "Proportion", "Unit contribution",
                          "Monthly contribution"], cat_rows), ""]
    return lines


def _section_break_even(results: Dict[str, Any]) -> List[str]:
    price = float(results["avg_item_price"])
    variable = float(results["unit_variable_cost"])
    fixed = float(results["monthly_fixed_costs"])
    be_day = float(results["break_even_orders_per_day"])
    be_month = float(results["break_even_orders_per_month"])
    be_revenue = float(results["break_even_revenue_monthly"])

    rows = [
        ["Unit price (after subsidy)", _money(price)],
        ["Unit variable cost", _money(variable)],
        ["Unit contribution", _money(results["unit_contribution"])],
        ["Contribution margin ratio", _pct(results["contribution_margin_ratio"])],
        ["Monthly fixed costs (incl. depreciation)", _money(fixed)],
        ["Break-even orders per day", _number(be_day)],
        ["Break-even orders per month", _number(be_month)],
        ["Break-even monthly revenue", _money(be_revenue)],
    ]
    lines = ["## 5. Break-even Analysis", "",
             "The break-even results are stated below as numbers. "
             f"Break-even orders per day: {_number(be_day)}. "
             f"Break-even monthly revenue: {_money(be_revenue)}.", "",
             _table(["Metric", "Value"], rows), "",
             "### Break-even numeric values (full precision)", "",
             _table(["Metric", "Numeric value"], [
                 ["break-even orders per day", _raw(be_day)],
                 ["break-even orders per month", _raw(be_month)],
                 ["break-even monthly revenue", _raw(be_revenue)],
                 ["unit variable cost", _raw(variable)],
                 ["monthly fixed costs", _raw(fixed)],
             ]), ""]

    predicted = float(results["predicted_daily_orders"])
    scenario_rows = []
    for factor, label in SCENARIO_FACTORS:
        orders = predicted * factor
        scenario_revenue = orders * DAYS_PER_MONTH * price
        scenario_cost = fixed + orders * DAYS_PER_MONTH * variable
        scenario_rows.append([
            label,
            _number(orders),
            _money(scenario_revenue),
            _money(scenario_cost),
            _money(scenario_revenue - scenario_cost),
        ])
    lines += ["### Order volume scenarios", "",
              _table(["Scenario", "Daily orders", "Monthly revenue",
                      "Monthly total cost", "Monthly profit"], scenario_rows), ""]
    return lines


def _section_sensitivity(results: Dict[str, Any]) -> List[str]:
    factors = list(results.get("sensitivity_analysis", []))
    ranked = sorted(factors, key=lambda item: item[1], reverse=True)
    rank_rows = [[rank, name, _money(impact)]
                 for rank, (name, impact) in enumerate(ranked, start=1)]

    impact_by_name = {name: impact for name, impact in factors}
    entry_rows = [[name, _money(impact_by_name.get(name, 0.0))]
                  for name, _key in SENSITIVITY_FACTORS]
    lines = ["## 6. Sensitivity Analysis", "",
             "### Sensitivity ranking (by degree of impact on monthly net profit)", "",
             _table(["Rank", "Factor", "Impact (net profit swing)"], rank_rows), "",
             "### Key profitability factors (in parameter entry order)", "",
             _table(["Factor", "Impact (net profit swing)"], entry_rows), ""]
    return lines


def _section_benchmarks(project: Project, results: Dict[str, Any]) -> List[str]:
    rows = []
    for metric, actual, benchmark, verdict in benchmark_comparison(project, results):
        rows.append([metric, _number(actual, 4), _number(benchmark, 4), verdict])
    return ["## 7. Benchmark Comparison", "",
            _table(["Metric", "Actual", "Benchmark", "Verdict"], rows), ""]


def _section_suggestions(results: Dict[str, Any]) -> List[str]:
    rows = [[index, text] for index, text in
            enumerate(results.get("suggestions", []), start=1)]
    return ["## 8. Improvement Suggestions", "",
            _table(["#", "Suggestion"], rows), ""]


def _section_conclusion(results: Dict[str, Any]) -> List[str]:
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    if net > 0 and _finite(payback):
        verdict = (f"The store is projected to be profitable, with monthly net profit of "
                   f"{_money(net)} and a payback period of {_number(payback, 1)} months.")
    elif net > 0:
        verdict = (f"The store is profitable at monthly net profit of {_money(net)}, "
                   "but the payback period is not reached.")
    else:
        verdict = (f"The store is not profitable under current assumptions "
                   f"(monthly net profit {_money(net)}). Revisit the suggested actions.")
    return ["## 9. Conclusion", "", verdict, ""]


def _build_markdown(project: Project, results: Dict[str, Any]) -> str:
    generated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines: List[str] = [
        f"# Feasibility Analysis Report: {project.name}",
        "",
        f"Generated at: {generated}",
        "",
    ]
    lines += _section_overview(project)
    lines += _section_kpi(results)
    lines += _section_forecast(results)
    lines += _section_costs(results)
    lines += _section_break_even(results)
    lines += _section_sensitivity(results)
    lines += _section_benchmarks(project, results)
    lines += _section_suggestions(results)
    lines += _section_conclusion(results)
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Generate the Markdown feasibility report and break-even chart.

    The break-even chart is saved as ``EVALUATION_DIR / f"{project.name}_break_even_chart.png"``.
    The Markdown report (text and tables only, no embedded charts) is saved as
    ``EVALUATION_DIR / f"{project.name}_feasibility_report.md"``.
    Returns the path of the written Markdown file.
    """
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _draw_break_even_chart(project, results, chart_path)

    markdown = _build_markdown(project, results)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    with report_path.open("w", encoding="utf-8") as handle:
        handle.write(markdown)
    return str(report_path)
