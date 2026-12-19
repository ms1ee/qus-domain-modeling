"""Markdown feasibility reports and break-even chart.

The Markdown report consists of text paragraphs and tables only. Break-even
results are given as plain numbers. The break-even chart is written as a
separate PNG file in the evaluation folder and is not embedded in the Markdown.
"""

from __future__ import annotations

import re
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


def _safe_stem(name: str) -> str:
    """Replace characters that are illegal in file names; keeps normal names unchanged."""
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", str(name)).strip()
    return cleaned or "store"


def _num(value: float, digits: int = 2) -> str:
    return f"{float(value):.{digits}f}"


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(c).replace("\n", " ") for c in row) + " |")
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
            label=f"Break-even: {break_even:.2f} orders/day",
        )
    ax.axvline(predicted, color="tab:blue", linestyle="--", label=f"Forecast: {predicted:.2f} orders/day")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{_safe_stem(project.name)}_break_even_chart.png"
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

    be = float(r["break_even_daily_orders"])
    predicted = float(r["predicted_daily_orders"])
    price = float(r["avg_item_price"])
    var_order = float(r["variable_cost_per_order"])
    fixed = float(r["fixed_costs_monthly"])
    net = float(r["net_profit"])

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(
        f"This report evaluates the feasibility of the {project.business_circle_type} store "
        f"in {project.area}, {project.city}. It summarises the forecast order volume, cost "
        "structure, break-even point, sensitivity ranking, and optimization suggestions."
    )
    add("")

    add("## 1. Store Profile")
    add("")
    lines += _table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Longitude", f"{float(project.longitude):.6f}"],
            ["Latitude", f"{float(project.latitude):.6f}"],
            ["Platform subsidy rate", f"{project.get_setting('subsidy_rate'):.1%}"],
            ["Price elasticity coefficient", _num(project.get_setting("price_elasticity"))],
            ["Category influence factor", _num(project.get_setting("category_factor"))],
            ["Holiday uplift factor", _num(project.get_setting("holiday_uplift"))],
        ],
    )
    add("")

    add("## 2. Category Composition")
    add("")
    add("The category composition below sets the in-store conversion match score.")
    add("")
    lines += _table(
        ["Category", "Share"],
        [[name, f"{float(ratio):.1%}"] for name, ratio in project.categories.items()],
    )
    add("")

    add("## 3. Key Performance Indicators")
    add("")
    add(
        f"The forecast average daily order volume is {_num(predicted)} orders, with a customer "
        f"unit price of {_num(price)} CNY after the platform subsidy. The monthly net profit is "
        f"{_num(net)} CNY."
    )
    add("")
    payback = float(r["payback_period_months"])
    payback_text = _num(payback, 2) if r.get("payback_reachable", True) else f"{_num(payback, 2)} (not reached; capped)"
    lines += _table(
        ["Indicator", "Value"],
        [
            ["Average daily orders", _num(predicted)],
            ["Customer unit price (CNY, after subsidy)", _num(price)],
            ["Monthly revenue (CNY)", _num(r["monthly_revenue"])],
            ["Gross profit margin", f"{float(r['gross_profit_margin']):.1%}"],
            ["Monthly net profit (CNY)", _num(net)],
            ["Annual net profit (CNY)", _num(r["net_profit_annual"])],
            ["Payback period (months)", payback_text],
            ["Break-even average daily orders", _num(be)],
            ["Contribution per order (CNY)", _num(r["contribution_per_order"])],
        ],
    )
    add("")

    add("## 4. Cost Structure (Monthly)")
    add("")
    add(
        "Variable costs scale with revenue, while fixed costs (rent, equipment depreciation, "
        "core personnel salaries, and promotion) are incurred regardless of order volume."
    )
    add("")
    revenue = float(r["monthly_revenue"]) or 1.0
    cost_rows = []
    for key in VARIABLE_COST_KEYS + FIXED_COST_KEYS:
        amount = float(r["cost_breakdown"][key])
        kind = "Variable" if key in VARIABLE_COST_KEYS else "Fixed"
        cost_rows.append([COST_LABELS.get(key, key), kind, _num(amount), f"{amount / revenue:.1%}"])
    cost_rows.append([
        "Total variable costs", "Variable",
        _num(r["variable_costs_monthly"]), f"{float(r['variable_costs_monthly']) / revenue:.1%}",
    ])
    cost_rows.append([
        "Total fixed costs", "Fixed",
        _num(r["fixed_costs_monthly"]), f"{float(r['fixed_costs_monthly']) / revenue:.1%}",
    ])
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
                _num(c["unit_price"]),
                _num(c["unit_variable_cost"]),
                _num(c["unit_contribution"]),
                f"{c['contribution_margin']:.1%}",
            ]
            for c in r.get("category_contribution", [])
        ],
    )
    add("")

    add("## 6. Break-Even Analysis")
    add("")
    add(
        f"The store breaks even at {_num(be)} average daily orders, with monthly fixed costs of "
        f"{_num(fixed)} CNY and a contribution of {_num(r['contribution_per_order'])} CNY per order. "
        f"The forecast is {_num(predicted)} orders per day."
    )
    add("")
    scenario_rows = []
    scenarios = [(f"{f:.0%} of forecast", predicted * f) for f in SCENARIO_FACTORS]
    scenarios.append(("Break-even point", be))
    for label, orders in scenarios:
        monthly_rev = orders * ORDER_DAYS_PER_MONTH * price
        monthly_cost = fixed + orders * ORDER_DAYS_PER_MONTH * var_order
        scenario_rows.append([
            label,
            _num(orders),
            _num(monthly_rev),
            _num(monthly_cost),
            _num(monthly_rev - monthly_cost),
        ])
    lines += _table(
        ["Scenario", "Daily orders", "Monthly revenue (CNY)", "Monthly total cost (CNY)", "Monthly net profit (CNY)"],
        scenario_rows,
    )
    add("")

    add("## 7. Sensitivity Analysis")
    add("")
    add(
        "Impact is the change in monthly net profit (CNY) when each factor increases by 10%. "
        "The ranking orders factors by degree of impact; the second table lists the key factors "
        "in the fixed order in which the parameters are entered."
    )
    add("")
    ranking = sorted(list(r.get("sensitivity_analysis", [])), key=lambda item: abs(item[1]), reverse=True)
    entry_pairs = _entry_order_pairs(r)
    rank_of = {name: idx + 1 for idx, (name, _) in enumerate(ranking)}
    add("### 7.1 Sensitivity Ranking (by degree of impact)")
    add("")
    lines += _table(
        ["Rank", "Factor", "Impact on monthly net profit (CNY)"],
        [[str(idx + 1), name, _num(impact)] for idx, (name, impact) in enumerate(ranking)],
    )
    add("")
    add("### 7.2 Key Factors Affecting Profitability (Parameter Entry Order)")
    add("")
    lines += _table(
        ["Factor", "Impact on monthly net profit (CNY)", "Rank"],
        [[name, _num(impact), str(rank_of.get(name, 0))] for name, impact in entry_pairs],
    )
    add("")

    add("## 8. Optimization Suggestions")
    add("")
    add("The following suggestions are generated from the data-driven analysis.")
    add("")
    lines += _table(
        ["No.", "Suggestion"],
        [[str(idx), text] for idx, text in enumerate(r.get("suggestions", []), start=1)],
    )
    add("")

    add("## 9. Benchmark Check")
    add("")
    warnings = benchmark_warnings(project)
    if warnings:
        add("The following critical metrics fall outside industry benchmarks.")
        add("")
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
    report_path = EVALUATION_DIR / f"{_safe_stem(project.name)}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
