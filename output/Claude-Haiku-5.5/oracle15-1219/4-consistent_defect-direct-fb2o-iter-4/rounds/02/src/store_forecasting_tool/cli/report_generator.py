"""Markdown feasibility reports and break-even charts.

The Markdown report contains only text paragraphs and tables. Break-even results
are given as numbers inside tables, and the Markdown contains no images or lists.
The break-even chart is written as a separate PNG file in the evaluation folder.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    FIXED_COST_KEYS,
    ORDER_DAYS_PER_MONTH,
    SENSITIVITY_FACTORS,
    VARIABLE_COST_KEYS,
    perform_sensitivity_analysis,
)
from ..core.validators import benchmark_warnings  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
SCENARIO_FACTORS = (0.50, 0.75, 1.00, 1.25, 1.50)

COST_LABELS = {
    "ingredients": "Ingredients (variable)",
    "packaging": "Packaging (variable)",
    "commission": "Commission (variable)",
    "platform_fee": "Platform fee (variable)",
    "rent": "Rent (fixed)",
    "equipment_depreciation": "Equipment depreciation (fixed)",
    "core_labor": "Core personnel salaries (fixed)",
    "marketing": "Promotion / marketing (fixed)",
}


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row).replace("\n", " ") + " |")
    return lines


def _write_break_even_chart(project, results: dict) -> Path:
    price = float(results["avg_item_price"])
    variable_per_order = float(results["variable_cost_per_order"])
    fixed = float(results["fixed_costs_monthly"])
    break_even = float(results["break_even_daily_orders"])
    predicted = float(results["predicted_daily_orders"])

    x_max = max(2.0 * predicted, 1.0)
    if break_even <= 5.0 * x_max:
        x_max = max(x_max, 1.3 * break_even)
    xs = np.linspace(0.0, x_max, 200)
    revenue = xs * ORDER_DAYS_PER_MONTH * price
    total_cost = fixed + xs * ORDER_DAYS_PER_MONTH * variable_per_order

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:green")
    ax.plot(xs, total_cost, label="Monthly total cost", color="tab:red")
    if break_even <= x_max:
        ax.scatter(
            [break_even],
            [break_even * ORDER_DAYS_PER_MONTH * price],
            color="black",
            zorder=5,
            label=f"Break-even: {break_even:.1f} orders/day",
        )
    ax.axvline(predicted, color="tab:blue", linestyle="--", label=f"Forecast: {predicted:.1f} orders/day")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _entry_order_pairs(r: dict) -> list[tuple[str, float]]:
    """Sensitivity pairs in the fixed parameter entry order."""
    if "sensitivity_entry_order" in r:
        return list(r["sensitivity_entry_order"])
    by_name = {name: float(impact) for name, impact in r.get("sensitivity_analysis", [])}
    return [(name, by_name[name]) for name in SENSITIVITY_FACTORS if name in by_name]


def _build_markdown(project, r: dict) -> str:
    lines: list[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("## 1. Store Profile")
    add("")
    profile_rows = [
        ["City", project.city],
        ["Region", project.area],
        ["Business district type", project.business_circle_type],
        ["Longitude", f"{float(project.longitude):.6f}"],
        ["Latitude", f"{float(project.latitude):.6f}"],
        ["Platform subsidy rate", f"{project.get_setting('subsidy_rate'):.1%}"],
        ["Price elasticity coefficient", f"{project.get_setting('price_elasticity'):.2f}"],
        ["Category influence factor", f"{project.get_setting('category_factor'):.2f}"],
        ["Holiday uplift factor", f"{project.get_setting('holiday_uplift'):.2f}"],
    ]
    lines += _table(["Item", "Value"], profile_rows)
    add("")

    add("## 2. Category Composition")
    add("")
    lines += _table(
        ["Category", "Share"],
        [[name, f"{float(ratio):.1%}"] for name, ratio in project.categories.items()],
    )
    add("")

    add("## 3. Key Performance Indicators")
    add("")
    payback = float(r["payback_period_months"])
    payback_text = f"{payback:.1f}" if r.get("payback_reachable", True) else f"{payback:.1f} (not reached; capped)"
    kpi_rows = [
        ["Average daily orders", f"{float(r['predicted_daily_orders']):.1f}"],
        ["Customer unit price (CNY, after subsidy)", f"{float(r['avg_item_price']):.2f}"],
        ["Monthly revenue (CNY)", _money(float(r["monthly_revenue"]))],
        ["Gross profit margin", f"{float(r['gross_profit_margin']):.1%}"],
        ["Monthly net profit (CNY)", _money(float(r["net_profit"]))],
        ["Annual net profit (CNY)", _money(float(r["net_profit_annual"]))],
        ["Payback period (months)", payback_text],
        ["Break-even average daily orders", f"{float(r['break_even_daily_orders']):.1f}"],
        ["Contribution per order (CNY)", f"{float(r['contribution_per_order']):.2f}"],
    ]
    lines += _table(["Indicator", "Value"], kpi_rows)
    add("")

    add("## 4. Cost Structure (Monthly)")
    add("")
    revenue = float(r["monthly_revenue"]) or 1.0
    cost_rows = []
    for key in VARIABLE_COST_KEYS + FIXED_COST_KEYS:
        amount = float(r["cost_breakdown"][key])
        kind = "Variable" if key in VARIABLE_COST_KEYS else "Fixed"
        cost_rows.append([COST_LABELS.get(key, key), kind, _money(amount), f"{amount / revenue:.1%}"])
    cost_rows.append(["Total variable costs", "Variable", _money(float(r["variable_costs_monthly"])),
                      f"{float(r['variable_costs_monthly']) / revenue:.1%}"])
    cost_rows.append(["Total fixed costs", "Fixed", _money(float(r["fixed_costs_monthly"])),
                      f"{float(r['fixed_costs_monthly']) / revenue:.1%}"])
    lines += _table(["Cost item", "Type", "Monthly amount (CNY)", "Share of revenue"], cost_rows)
    add("")

    add("## 5. Contribution Margin by Category")
    add("")
    lines += _table(
        ["Category", "Mix share", "Unit price (CNY)", "Unit variable cost (CNY)",
         "Unit contribution (CNY)", "Contribution margin"],
        [
            [
                c["category"],
                f"{c['mix_share']:.1%}",
                f"{c['unit_price']:.2f}",
                f"{c['unit_variable_cost']:.2f}",
                f"{c['unit_contribution']:.2f}",
                f"{c['contribution_margin']:.1%}",
            ]
            for c in r.get("category_contribution", [])
        ],
    )
    add("")

    add("## 6. Break-Even Analysis")
    add("")
    be = float(r["break_even_daily_orders"])
    add(
        f"The store breaks even at {be:.1f} average daily orders "
        f"(monthly fixed costs of {_money(float(r['fixed_costs_monthly']))} CNY and a contribution of "
        f"{float(r['contribution_per_order']):.2f} CNY per order). The forecast is "
        f"{float(r['predicted_daily_orders']):.1f} orders per day."
    )
    add("")
    price = float(r["avg_item_price"])
    var_order = float(r["variable_cost_per_order"])
    fixed = float(r["fixed_costs_monthly"])
    predicted = float(r["predicted_daily_orders"])
    scenario_rows = []
    scenarios = [(f"{f:.0%} of forecast", predicted * f) for f in SCENARIO_FACTORS]
    scenarios.append(("Break-even point", be))
    for label, orders in scenarios:
        monthly_rev = orders * ORDER_DAYS_PER_MONTH * price
        monthly_cost = fixed + orders * ORDER_DAYS_PER_MONTH * var_order
        scenario_rows.append([
            label,
            f"{orders:.1f}",
            _money(monthly_rev),
            _money(monthly_cost),
            _money(monthly_rev - monthly_cost),
        ])
    lines += _table(
        ["Scenario", "Daily orders", "Monthly revenue (CNY)", "Monthly total cost (CNY)", "Monthly net profit (CNY)"],
        scenario_rows,
    )
    add("")

    add("## 7. Sensitivity Analysis")
    add("")
    add("Impact is the change in monthly net profit (CNY) when each factor increases by 10%.")
    add("")
    ranking = sorted(list(r.get("sensitivity_analysis", [])), key=lambda item: abs(item[1]), reverse=True)
    entry_pairs = _entry_order_pairs(r)
    rank_of = {name: idx + 1 for idx, (name, _) in enumerate(ranking)}
    add("### 7.1 Sensitivity Ranking (by degree of impact)")
    add("")
    lines += _table(
        ["Rank", "Factor", "Impact on monthly net profit (CNY)"],
        [[str(idx + 1), name, f"{impact:+,.2f}"] for idx, (name, impact) in enumerate(ranking)],
    )
    add("")
    add("### 7.2 Key Factors Affecting Profitability (Parameter Entry Order)")
    add("")
    lines += _table(
        ["Factor", "Impact on monthly net profit (CNY)", "Rank"],
        [[name, f"{impact:+,.2f}", str(rank_of.get(name, 0))] for name, impact in entry_pairs],
    )
    add("")

    add("## 8. Optimization Suggestions")
    add("")
    suggestion_rows = [
        [str(idx), text] for idx, text in enumerate(r.get("suggestions", []), start=1)
    ]
    lines += _table(["No.", "Suggestion"], suggestion_rows)
    add("")

    add("## 9. Benchmark Check")
    add("")
    warnings = benchmark_warnings(project)
    if warnings:
        lines += _table(["Metric check"], [[text] for text in warnings])
    else:
        add("All critical metrics are within industry benchmarks.")
    add("")
    return "\n".join(lines)


def generate_md_report(project, analysis_results: dict) -> str:
    """Write a Markdown feasibility report and the break-even chart.

    Args:
        project: The Project being evaluated.
        analysis_results: Output of ``analyze_costs_and_profits``, optionally merged
            with the output of ``perform_sensitivity_analysis``.

    Returns:
        The path (string) of the written Markdown file.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))
    _write_break_even_chart(project, results)
    markdown = _build_markdown(project, results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
