"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    FACTOR_LABELS,
    SENSITIVITY_FACTORS,
    build_cost_structure,
    perform_sensitivity_analysis,
)
from ..analysis.time_series import generate_fluctuation_curves  # noqa: E402
from ..core.project_models import DEFAULT_SUBSIDY_RATE  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
SCENARIO_MULTIPLIERS = (0.5, 0.75, 1.0, 1.25, 1.5)
KEY_FACTOR_COUNT = 5
TARGET_PAYBACK_FOR_REPORT = 24.0
PERIOD_LABELS = {"weekday": "weekdays", "weekend": "weekends", "holiday": "holidays"}


def _complete_results(project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(analysis_results)
    if "sensitivity_analysis" not in merged or "suggestions" not in merged:
        merged.update(perform_sensitivity_analysis(project, merged))
    return merged


def _structure_for(project, results: Dict[str, Any]) -> Dict[str, Any]:
    daily = float(results["predicted_daily_orders"])
    subsidy = float(results.get("subsidy_rate", getattr(project, "subsidy_rate", DEFAULT_SUBSIDY_RATE)))
    return build_cost_structure(project, daily, subsidy)


def write_break_even_chart(project, structure: Dict[str, Any]) -> Path:
    """Draw revenue and cost lines with the break-even point and save as PNG."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"

    price = float(structure["avg_item_price"])
    variable_per_order = price - float(structure["unit_contribution"])
    fixed = float(structure["monthly_fixed_costs"])
    daily = float(structure["daily_orders"])
    break_even = float(structure["break_even_daily_orders"])

    max_daily = max(daily * 2.0, break_even * 1.5, 1.0)
    xs = [max_daily * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    total_cost = [fixed + x * DAYS_PER_MONTH * variable_per_order for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue")
    ax.plot(xs, total_cost, label="Monthly total cost")

    if break_even >= 0:
        be_revenue = break_even * DAYS_PER_MONTH * price
        ax.axvline(break_even, linestyle="--", color="gray", linewidth=1)
        ax.scatter([break_even], [be_revenue], color="red", zorder=5, label="Break-even point")

    for multiplier in SCENARIO_MULTIPLIERS:
        x = daily * multiplier
        ax.scatter([x], [x * DAYS_PER_MONTH * price], color="green", s=18, zorder=4)

    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> List[str]:
    lines = [
        "| " + " | ".join(str(h) for h in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _money(value: float) -> str:
    return f"{float(value):.2f}"


def _pct(value: float) -> str:
    return f"{float(value) * 100:.2f}%"


def _payback_text(months: float) -> str:
    if months < 0:
        return "Not recoverable under current assumptions"
    return f"{months:.2f} months"


def _break_even_text(daily: float) -> str:
    if daily < 0:
        return "Not reachable (contribution per order is not positive)"
    return f"{daily:.2f} orders/day"


def generate_md_report(project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report as Markdown and return its path.

    KPI values are taken from ``analysis_results``. The report contains text
    and tables only; the break-even chart is saved separately as a PNG.
    """
    results = _complete_results(project, analysis_results)
    structure = _structure_for(project, results)
    write_break_even_chart(project, structure)

    base_daily = float(results.get("predicted_daily_orders", structure["daily_orders"]))
    price = float(results.get("avg_item_price", structure["avg_item_price"]))
    adjusted_price = float(results.get("adjusted_unit_price", structure["adjusted_unit_price"]))
    gross_margin = float(results.get("gross_profit_margin", structure["gross_profit_margin"]))
    net = float(results.get("net_profit", structure["monthly_net_profit"]))
    payback = float(results.get("payback_period_months", structure["payback_period_months"]))
    subsidy_rate = float(results.get("subsidy_rate", structure["subsidy_rate"]))

    variable_ratio = structure["variable_cost_ratio"]
    fixed = structure["monthly_fixed_costs"]
    lines: List[str] = []

    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")
    lines.append(
        "This feasibility report covers the business planning and forecasting of the satellite store: "
        "key performance indicators such as average daily order volume, customer unit price, gross profit "
        "margin, net profit and payback period, together with order volume fluctuation, fixed and variable "
        "costs, break-even analysis, sensitivity rankings and key factors affecting profitability."
    )
    lines.append("")

    # 1. Overview
    lines.append("## 1. Project Overview")
    lines.append("")
    lines.append("Store identity, location, category composition and simulation parameters.")
    lines.append("")
    categories_text = ", ".join(
        f"{name}: {share * 100:.1f}%" for name, share in project.categories.items()
    ) or "-"
    lines += _md_table(
        ["Item", "Value"],
        [
            ["Store name", project.name],
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Coordinates (latitude, longitude)", f"{project.latitude}, {project.longitude}"],
            ["Category composition", categories_text],
            ["Platform subsidy rate", _pct(subsidy_rate)],
            ["Price elasticity coefficient", f"{float(getattr(project, 'price_elasticity', 0)):.2f}"],
        ],
    )
    lines.append("")

    # 2. KPIs (PRD wording)
    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append(
        "Average daily order volume, customer unit price, gross profit margin, net profit and "
        "payback period for the evaluated store."
    )
    lines.append("")
    lines += _md_table(
        ["Indicator", "Value"],
        [
            ["Average daily order volume", f"{base_daily:.2f} orders"],
            ["Customer unit price", _money(price)],
            ["Customer unit price after subsidy", _money(adjusted_price)],
            ["Gross profit margin", f"{gross_margin:.4f} ({_pct(gross_margin)})"],
            ["Net profit (monthly)", _money(net)],
            ["Payback period", _payback_text(payback)],
        ],
    )
    lines.append("")

    # 3. Order volume fluctuation curves (STL)
    lines.append("## 3. Order Volume Fluctuation Curves")
    lines.append("")
    lines.append(
        "Order volume fluctuation curves for weekdays, weekends and holidays, generated with a "
        "time series (STL-style) decomposition into trend, seasonal and residual components."
    )
    lines.append("")
    curves = generate_fluctuation_curves(base_daily)
    curve_rows = []
    for period_type, curve in curves.items():
        values = [float(v) for v in curve["values"]]
        average = sum(values) / len(values) if values else 0.0
        curve_rows.append(
            [
                PERIOD_LABELS.get(period_type, period_type).capitalize(),
                curve["period"],
                f"{average:.2f}",
                f"{min(values):.2f}" if values else "-",
                f"{max(values):.2f}" if values else "-",
            ]
        )
    lines += _md_table(
        ["Period type", "Cycle length (days)", "Average orders/day", "Minimum orders/day", "Maximum orders/day"],
        curve_rows,
    )
    lines.append("")

    # 4. Cost structure
    lines.append("## 4. Cost Structure (Monthly)")
    lines.append("")
    lines.append(
        "Fixed costs (rent, labor, marketing, equipment depreciation) and variable costs "
        "(ingredients, packaging, commission, platform fee, subsidy share), with tiered cost rules applied."
    )
    lines.append("")
    revenue = structure["monthly_revenue"]
    breakdown = structure["cost_breakdown"]
    classification = {
        "ingredient": "Variable",
        "packaging": "Variable",
        "commission": "Variable",
        "platform_fee": "Variable",
        "platform_subsidy_share": "Variable",
        "rent": "Fixed",
        "labor": "Fixed",
        "marketing": "Fixed",
        "equipment_depreciation": "Fixed",
    }
    cost_rows = []
    for key, amount in breakdown.items():
        share = amount / revenue if revenue > 0 else 0.0
        cost_rows.append(
            [key.replace("_", " ").capitalize(), classification[key], _money(amount), _pct(share)]
        )
    lines += _md_table(["Cost item", "Type", "Monthly amount", "Share of revenue"], cost_rows)
    lines.append("")
    lines.append(f"Monthly revenue: {_money(revenue)}")
    lines.append("")
    lines.append("Tier rules applied (bulk purchasing discounts and delivery subsidy thresholds):")
    for note in structure["tier_notes"]:
        lines.append(f"- {note}")
    lines.append("")

    # 5. Contribution margin
    lines.append("## 5. Contribution Margin Analysis")
    lines.append("")
    lines.append("Unit contribution and contribution margin per order, and per category.")
    lines.append("")
    lines += _md_table(
        ["Metric", "Value"],
        [
            ["Unit contribution per order", _money(structure["unit_contribution"])],
            ["Contribution margin ratio", _pct(structure["contribution_margin_ratio"])],
            ["Variable cost ratio", _pct(variable_ratio)],
        ],
    )
    lines.append("")
    if structure["category_contributions"]:
        lines += _md_table(
            ["Category", "Proportion", "Unit contribution share"],
            [
                [name, _pct(project.categories.get(name, 0.0)), _money(value)]
                for name, value in structure["category_contributions"].items()
            ],
        )
        lines.append("")

    # 6. Break-even
    lines.append("## 6. Break-even Analysis")
    lines.append("")
    lines.append("Break-even points and margin of safety, expressed as numbers.")
    lines.append("")
    lines += _md_table(
        ["Metric", "Value"],
        [
            ["Monthly fixed costs", _money(fixed)],
            ["Break-even daily orders", _break_even_text(structure["break_even_daily_orders"])],
            ["Break-even monthly orders", f"{structure['break_even_monthly_orders']:.2f}"],
            ["Break-even monthly revenue", _money(structure["break_even_monthly_revenue"])],
            [
                "Margin of safety",
                _pct(structure["margin_of_safety"]) if structure["margin_of_safety"] >= 0 else "N/A",
            ],
        ],
    )
    lines.append("")

    # 7. Scenarios
    lines.append("## 7. Order Volume Scenario Analysis")
    lines.append("")
    lines.append("Break-even points under different order volume scenarios.")
    lines.append("")
    scenario_rows = []
    for multiplier in SCENARIO_MULTIPLIERS:
        daily = base_daily * multiplier
        monthly_revenue = daily * DAYS_PER_MONTH * price
        total_cost = fixed + monthly_revenue * variable_ratio
        scenario_rows.append(
            [
                f"{multiplier:.2f}x",
                f"{daily:.2f}",
                _money(monthly_revenue),
                _money(total_cost),
                _money(monthly_revenue - total_cost),
            ]
        )
    lines += _md_table(
        ["Scenario", "Daily orders", "Monthly revenue", "Monthly total cost", "Monthly net profit"],
        scenario_rows,
    )
    lines.append("")

    # 8. Sensitivity ranking
    lines.append("## 8. Sensitivity Ranking")
    lines.append("")
    lines.append("Sensitivity rankings ordered by degree of impact on profitability.")
    lines.append("")
    sensitivity = list(results["sensitivity_analysis"])
    lines += _md_table(
        ["Rank", "Factor", "Impact on monthly net profit (CNY, +/-10%)"],
        [
            [index, FACTOR_LABELS.get(name, name), _money(float(value))]
            for index, (name, value) in enumerate(sensitivity, start=1)
        ],
    )
    lines.append("")

    # 9. Key factors in input order
    lines.append("## 9. Key Factors Affecting Profitability (input order)")
    lines.append("")
    lines.append("The key factors affecting profitability are listed in the order the parameters were entered.")
    lines.append("")
    impact_map = {name: float(value) for name, value in sensitivity}
    top_names = [name for name, _ in sensitivity[:KEY_FACTOR_COUNT]]
    ordered = sorted(
        top_names,
        key=lambda name: SENSITIVITY_FACTORS.index(name)
        if name in SENSITIVITY_FACTORS
        else len(SENSITIVITY_FACTORS),
    )
    for name in ordered:
        lines.append(
            f"- {FACTOR_LABELS.get(name, name)}: impact {_money(impact_map[name])} CNY per month"
        )
    lines.append("")

    # 10. Suggestions
    lines.append("## 10. Improvement Suggestions")
    lines.append("")
    lines.append("Data-driven areas for operational improvement.")
    lines.append("")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")

    # 11. Conclusion
    lines.append("## 11. Feasibility Conclusion")
    lines.append("")
    if net > 0 and 0 <= payback <= TARGET_PAYBACK_FOR_REPORT:
        verdict = "Feasible: the store is profitable and pays back within the 24-month target."
    elif net > 0:
        verdict = "Feasible with caution: the store is profitable, but payback exceeds the 24-month target."
    else:
        verdict = "Not feasible under current assumptions: monthly net profit is negative."
    lines.append(verdict)
    lines.append("")

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
