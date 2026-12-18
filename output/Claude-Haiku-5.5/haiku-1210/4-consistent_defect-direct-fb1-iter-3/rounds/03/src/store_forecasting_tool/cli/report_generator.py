"""Feasibility report generation: Markdown report and break-even chart."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..core.project_models import (  # noqa: E402
    BREAK_EVEN_UNREACHED,
    PARAMETER_ORDER,
    PAYBACK_NOT_REACHED,
    Project,
)

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _num(value: float, digits: int = 2) -> str:
    """Plain numeric formatting (no thousands separators) so values are machine-readable."""
    return f"{float(value):.{digits}f}"


def _md_table(headers: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        cells = [str(cell).replace("|", "/").replace("\n", " ") for cell in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _save_break_even_chart(project: Project, results: dict) -> Path:
    """Write the break-even chart PNG into the evaluation directory."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    curve = results["break_even_curve"]
    orders = [row[0] for row in curve]
    revenue = [row[1] for row in curve]
    total_cost = [row[2] for row in curve]
    profit = [row[3] for row in curve]

    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.plot(orders, revenue, label="Monthly revenue", color="tab:green")
    ax.plot(orders, total_cost, label="Monthly total cost", color="tab:red")
    ax.plot(orders, profit, label="Monthly net profit", color="tab:blue", linestyle="--")
    ax.axhline(0, color="gray", linewidth=0.8)

    breakeven = results["break_even_daily_orders"]
    if breakeven < BREAK_EVEN_UNREACHED:
        ax.axvline(breakeven, color="purple", linestyle=":", label=f"Break-even ({breakeven:.2f} orders/day)")
    predicted = results["predicted_daily_orders"]
    ax.axvline(predicted, color="orange", linestyle="-.", label=f"Forecast ({predicted:.2f} orders/day)")

    ax.set_title(f"Break-even analysis: {project.name}")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()

    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _build_markdown(project: Project, results: dict) -> str:
    fixed = results["fixed_costs"]
    variable = results["variable_cost_per_order"]
    payback = results["payback_period_months"]
    breakeven = results["break_even_daily_orders"]
    sensitivity = list(results["sensitivity_analysis"])
    impact_map = {name: value for name, value in sensitivity}

    payback_text = (
        "Not paid back within model horizon"
        if payback >= PAYBACK_NOT_REACHED
        else f"{_num(payback, 2)} months"
    )
    breakeven_text = (
        "Not reachable (contribution per order <= 0)"
        if breakeven >= BREAK_EVEN_UNREACHED
        else _num(breakeven, 2)
    )
    category_text = "; ".join(
        f"{name} {ratio * 100:.1f}%" for name, ratio in project.categories.items()
    ) or "Not provided"

    lines: list[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append("## 1. Store Profile")
    lines.append("")
    lines.append(
        _md_table(
            ["Item", "Value"],
            [
                ["City", project.city],
                ["Region", project.area],
                ["Business district type", project.business_circle_type],
                ["Longitude", f"{project.longitude:.6f}"],
                ["Latitude", f"{project.latitude:.6f}"],
                ["Category composition", category_text],
                ["Platform subsidy rate", f"{results['subsidy_rate'] * 100:.1f}%"],
                ["Price elasticity coefficient", _num(results["price_elasticity"], 2)],
            ],
        )
    )
    lines.append("")
    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append(
        _md_table(
            ["Indicator", "Value"],
            [
                ["Average daily orders", _num(results["predicted_daily_orders"], 2)],
                ["Average item price", _num(results["avg_item_price"], 2)],
                ["Customer unit price (after subsidy)", _num(results["customer_unit_price"], 2)],
                ["Gross profit margin", f"{results['gross_profit_margin'] * 100:.2f}%"],
                ["Monthly net profit", _num(results["net_profit"], 2)],
                ["Payback period", payback_text],
            ],
        )
    )
    lines.append("")
    lines.append("## 3. Cost Structure")
    lines.append("")
    lines.append("### 3.1 Fixed Costs (monthly)")
    lines.append("")
    fixed_rows = [[name.capitalize(), _num(value, 2)] for name, value in fixed.items()]
    fixed_rows.append(["Total fixed costs", _num(results["monthly_fixed_cost"], 2)])
    lines.append(_md_table(["Cost item", "Amount"], fixed_rows))
    lines.append("")
    lines.append("### 3.2 Variable Costs (per order)")
    lines.append("")
    variable_rows = [
        [name.replace("_", " ").capitalize(), _num(value, 2)] for name, value in variable.items()
    ]
    variable_rows.append(["Contribution per order", _num(results["contribution_per_order"], 2)])
    lines.append(_md_table(["Cost item", "Amount"], variable_rows))
    lines.append("")
    lines.append("### 3.3 Contribution by Category (per order)")
    lines.append("")
    category_rows = [
        [name, _num(value, 2)] for name, value in results["category_unit_contribution"].items()
    ]
    lines.append(_md_table(["Category", "Unit contribution"], category_rows or [["Not provided", "-"]]))
    lines.append("")
    lines.append("## 4. Break-even Analysis")
    lines.append("")
    lines.append(
        _md_table(
            ["Metric", "Value"],
            [
                ["Break-even daily orders", breakeven_text],
                ["Break-even monthly revenue", _num(results["break_even_monthly_revenue"], 2)],
                ["Forecast daily orders", _num(results["predicted_daily_orders"], 2)],
                ["Margin of safety (%)", _num(results["margin_of_safety"] * 100, 2)],
            ],
        )
    )
    lines.append("")
    lines.append("### 4.1 Scenario Table")
    lines.append("")
    curve = results["break_even_curve"]
    scenario_rows = [
        [_num(row[0], 2), _num(row[1], 2), _num(row[2], 2), _num(row[3], 2)]
        for index, row in enumerate(curve)
        if index % 2 == 0
    ]
    lines.append(
        _md_table(
            ["Daily orders", "Monthly revenue", "Monthly total cost", "Monthly net profit"],
            scenario_rows,
        )
    )
    lines.append("")
    lines.append("## 5. Sensitivity Ranking")
    lines.append("")
    ranking_rows = [
        [rank, name, _num(value, 2)] for rank, (name, value) in enumerate(sensitivity, start=1)
    ]
    lines.append(
        _md_table(["Rank", "Factor", "Net profit impact of +10% change"], ranking_rows)
    )
    lines.append("")
    lines.append("## 6. Key Factors Affecting Profitability (in parameter entry order)")
    lines.append("")
    key_rows = []
    rank_map = {name: rank for rank, (name, _) in enumerate(sensitivity, start=1)}
    ordered_factors = [name for name in PARAMETER_ORDER if name in impact_map]
    ordered_factors += [name for name in impact_map if name not in ordered_factors]
    for name in ordered_factors:
        key_rows.append([name, _num(impact_map[name], 2), rank_map[name]])
    lines.append(_md_table(["Parameter", "Net profit impact", "Sensitivity rank"], key_rows))
    lines.append("")
    lines.append("## 7. Optimization Suggestions")
    lines.append("")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")
    lines.append("## 8. Feasibility Conclusion")
    lines.append("")
    if results["net_profit"] > 0 and payback < PAYBACK_NOT_REACHED and payback <= 24:
        verdict = "The store is financially feasible under the current assumptions, with payback within 24 months."
    elif results["net_profit"] > 0:
        verdict = "The store is profitable on a monthly basis, but payback is slow; review the investment and volume assumptions."
    else:
        verdict = "The store is not profitable under the current assumptions; revenue drivers or cost structure must change before investment."
    lines.append(verdict)
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Generate the Markdown feasibility report and break-even chart.

    Returns the path (as a string) of the written Markdown file.
    """
    results = analyze_costs_and_profits(
        project,
        {
            "predicted_daily_orders": analysis_results.get("predicted_daily_orders", 0.0),
            "subsidy_rate": analysis_results.get("subsidy_rate", project.platform_subsidy_rate),
            "price_elasticity": analysis_results.get("price_elasticity", project.price_elasticity),
        },
    )
    results.update(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    _save_break_even_chart(project, results)
    markdown = _build_markdown(project, results)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
