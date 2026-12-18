"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    NO_BREAK_EVEN_ORDERS,
    PAYBACK_TARGET_MONTHS,
    SENSITIVITY_FACTORS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402

# src/store_forecasting_tool/cli/report_generator.py -> task root / evaluation
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

SCENARIO_RATIOS = (0.5, 0.8, 1.0, 1.2, 1.5)
TOP_KEY_FACTORS = 5


def _fmt(value, digits: int = 2) -> str:
    return f"{float(value):,.{digits}f}"


def _md_table(headers: List[str], rows: List[Tuple]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _complete_analysis(project, analysis_results: dict) -> dict:
    """Ensure all analysis keys are available, computing missing ones."""
    prediction = predict_daily_orders(project)
    base = analyze_costs_and_profits(project, prediction)
    merged = dict(base)
    merged.update(analysis_results or {})
    return merged


def _valid_sensitivity(analysis: dict) -> bool:
    """True when the sensitivity keys are present and meet the PRD requirements."""
    impacts = analysis.get("sensitivity_analysis")
    suggestions = analysis.get("suggestions")
    if not impacts or not suggestions:
        return False
    if not (3 <= len(suggestions) <= 5):
        return False
    try:
        return all(isinstance(name, str) and float(value) >= 0 for name, value in impacts)
    except (TypeError, ValueError):
        return False


def _scenario_rows(analysis: dict) -> List[Tuple]:
    price = float(analysis["avg_item_price"])
    variable = float(analysis["variable_cost_per_order"])
    fixed = float(analysis["monthly_fixed_cost"])
    predicted = float(analysis["predicted_daily_orders"])
    rows = []
    for ratio in SCENARIO_RATIOS:
        orders = predicted * ratio
        monthly_orders = orders * DAYS_PER_MONTH
        revenue = monthly_orders * price
        cost = monthly_orders * variable + fixed
        rows.append((
            f"{ratio * 100:.0f}%",
            _fmt(orders),
            _fmt(revenue),
            _fmt(cost),
            _fmt(revenue - cost),
        ))
    return rows


def _save_break_even_chart(project, analysis: dict) -> Path:
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    price = float(analysis["avg_item_price"])
    variable = float(analysis["variable_cost_per_order"])
    fixed = float(analysis["monthly_fixed_cost"])
    predicted = float(analysis["predicted_daily_orders"])
    break_even = float(analysis["break_even_daily_orders"])
    has_break_even = break_even < NO_BREAK_EVEN_ORDERS

    upper_candidates = [predicted]
    if has_break_even:
        upper_candidates.append(break_even)
    upper = max(upper_candidates) * 1.5
    if upper <= 0:
        upper = 10.0

    xs = [upper * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + x * DAYS_PER_MONTH * variable for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, cost, label="Monthly total cost", color="tab:orange")
    if has_break_even:
        ax.axvline(break_even, linestyle="--", color="red",
                   label=f"Break-even ({break_even:.1f} orders/day)")
    ax.axvline(predicted, linestyle=":", color="green",
               label=f"Forecast ({predicted:.1f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()

    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return chart_path


def _conclusion(analysis: dict) -> str:
    net = float(analysis["net_profit"])
    payback = float(analysis["payback_period_months"])
    if net > 0 and payback <= PAYBACK_TARGET_MONTHS:
        return (
            f"The project is financially feasible under current assumptions: monthly net profit is "
            f"{_fmt(net)} with a payback period of {_fmt(payback, 1)} months, within the "
            f"{PAYBACK_TARGET_MONTHS:.0f}-month target."
        )
    if net > 0:
        return (
            f"The project is marginally feasible: monthly net profit is {_fmt(net)}, but the payback "
            f"period of {_fmt(payback, 1)} months exceeds the {PAYBACK_TARGET_MONTHS:.0f}-month target."
        )
    return (
        f"The project is not feasible under current assumptions: monthly net profit is {_fmt(net)} "
        "and the investment is not recovered."
    )


def _build_markdown(project, prediction: dict, analysis: dict, sensitivity: dict) -> str:
    impacts = sensitivity.get("sensitivity_analysis", [])
    suggestions = sensitivity.get("suggestions", [])

    top_names = {name for name, _ in impacts[:TOP_KEY_FACTORS]}
    key_factors_in_entry_order = [f for f in SENSITIVITY_FACTORS if f in top_names]
    impact_lookup = dict(impacts)

    parts: List[str] = []
    parts.append(f"# Feasibility Analysis Report: {project.name}\n")

    parts.append("## 1. Project Overview\n")
    parts.append(_md_table(
        ["Item", "Value"],
        [
            ("Store name", project.name),
            ("City", project.city),
            ("Region", project.area),
            ("Business district type", project.business_circle_type),
            ("Longitude", f"{project.longitude}"),
            ("Latitude", f"{project.latitude}"),
        ],
    ))
    parts.append("")

    parts.append("## 2. Input Parameters\n")
    parts.append(_md_table(
        ["Parameter", "Value"],
        [
            ("Average item price", _fmt(project.avg_item_price)),
            ("Daily customer flow", _fmt(project.daily_customers)),
            ("Conversion rate", _fmt(project.conversion_rate, 4)),
            ("Ingredient cost ratio", _fmt(project.ingredient_cost_ratio, 4)),
            ("Packaging cost ratio", _fmt(project.packaging_cost_ratio, 4)),
            ("Monthly rent", _fmt(project.monthly_rent)),
            ("Monthly labor cost", _fmt(project.monthly_labor_cost)),
            ("Monthly marketing cost", _fmt(project.monthly_marketing_cost)),
            ("Commission rate", _fmt(project.commission_rate, 4)),
            ("Platform fee rate", _fmt(project.platform_fee_rate, 4)),
            ("Initial investment", _fmt(project.initial_investment)),
            ("Platform subsidy rate", _fmt(project.subsidy_rate, 4)),
            ("Price elasticity coefficient", _fmt(project.price_elasticity)),
            ("Category influence factor", _fmt(project.category_influence)),
        ],
    ))
    parts.append("")
    parts.append(_md_table(
        ["Category", "Share of sales"],
        [(name, _fmt(ratio, 4)) for name, ratio in project.categories.items()],
    ))
    parts.append("")

    parts.append("## 3. Order Volume Forecast\n")
    parts.append(_md_table(
        ["Stage", "Value"],
        [
            ("Exposure (location-adjusted customer flow)", _fmt(prediction["exposure"])),
            ("Location factor", _fmt(prediction["location_factor"], 4)),
            ("In-store conversion rate", _fmt(prediction["in_store_conversion"], 4)),
            ("Category match score", _fmt(prediction["category_match"], 4)),
            ("Order conversion rate", _fmt(prediction["order_conversion"], 4)),
            ("Effective customer unit price", _fmt(prediction["effective_unit_price"])),
            ("Price demand multiplier", _fmt(prediction["demand_multiplier"], 4)),
            ("Predicted average daily orders", _fmt(prediction["predicted_daily_orders"])),
        ],
    ))
    parts.append("")
    parts.append(_md_table(
        ["Day type", "Day factor", "Daily orders"],
        [
            ("Weekday", _fmt(prediction["weekday_factor"], 4), _fmt(prediction["weekday_orders"])),
            ("Weekend", _fmt(prediction["weekend_factor"], 4), _fmt(prediction["weekend_orders"])),
            ("Holiday", _fmt(prediction["holiday_factor"], 4), _fmt(prediction["holiday_orders"])),
        ],
    ))
    parts.append("")

    parts.append("## 4. Key Performance Indicators\n")
    parts.append(_md_table(
        ["KPI", "Value"],
        [
            ("Average daily orders", _fmt(analysis["predicted_daily_orders"])),
            ("Customer unit price", _fmt(analysis["avg_item_price"])),
            ("Gross profit margin (%)", _fmt(analysis["gross_profit_margin"])),
            ("Monthly net profit", _fmt(analysis["net_profit"])),
            ("Payback period (months)", _fmt(analysis["payback_period_months"], 1)),
        ],
    ))
    parts.append("")

    parts.append("## 5. Cost Structure\n")
    fixed = analysis["fixed_cost_breakdown"]
    variable = analysis["variable_cost_breakdown"]
    parts.append(_md_table(
        ["Cost item", "Type", "Monthly amount"],
        [
            ("Rent", "Fixed", _fmt(fixed["rent"])),
            ("Core personnel salaries", "Fixed", _fmt(fixed["labor"])),
            ("Promotional expenses", "Fixed", _fmt(fixed["marketing"])),
            ("Equipment depreciation", "Fixed", _fmt(fixed["depreciation"])),
            ("Ingredients", "Variable", _fmt(variable["ingredient"])),
            ("Packaging", "Variable", _fmt(variable["packaging"])),
            ("Commissions", "Variable", _fmt(variable["commission"])),
            ("Platform fees", "Variable", _fmt(variable["platform_fee"])),
        ],
    ))
    parts.append("")
    parts.append(_md_table(
        ["Unit economics", "Value"],
        [
            ("Variable cost per order", _fmt(analysis["variable_cost_per_order"])),
            ("Contribution per order", _fmt(analysis["contribution_per_order"])),
            ("Contribution margin (%)", _fmt(analysis["contribution_margin"])),
            ("Ingredient discount tier applied", _fmt(analysis["tier_ingredient_discount"], 4)),
            ("Platform fee reduction tier applied", _fmt(analysis["tier_platform_fee_cut"], 4)),
        ],
    ))
    parts.append("")
    parts.append(_md_table(
        ["Category", "Unit contribution"],
        [(name, _fmt(value)) for name, value in analysis["unit_contribution_by_category"].items()],
    ))
    parts.append("")

    parts.append("## 6. Break-even Analysis\n")
    parts.append(_md_table(
        ["Measure", "Value"],
        [
            ("Monthly fixed cost", _fmt(analysis["monthly_fixed_cost"])),
            ("Break-even daily orders", _fmt(analysis["break_even_daily_orders"])),
            ("Break-even monthly orders", _fmt(analysis["break_even_monthly_orders"])),
            ("Safety margin (%)", _fmt(analysis["safety_margin"])),
        ],
    ))
    parts.append("")
    parts.append(_md_table(
        ["Scenario (% of forecast)", "Daily orders", "Monthly revenue", "Monthly total cost", "Monthly net profit"],
        _scenario_rows(analysis),
    ))
    parts.append("")

    parts.append("## 7. Sensitivity Analysis\n")
    parts.append("Each factor is increased by 10%; impact is the absolute change in monthly net profit.\n")
    parts.append(_md_table(
        ["Rank", "Factor", "Impact on monthly net profit"],
        [(i + 1, name, _fmt(value)) for i, (name, value) in enumerate(impacts)],
    ))
    parts.append("")
    parts.append("### Key factors affecting profitability (in parameter entry order)\n")
    parts.append(_md_table(
        ["Factor", "Impact on monthly net profit"],
        [(name, _fmt(impact_lookup.get(name, 0.0))) for name in key_factors_in_entry_order],
    ))
    parts.append("")

    parts.append("## 8. Improvement Suggestions\n")
    for index, suggestion in enumerate(suggestions, start=1):
        parts.append(f"{index}. {suggestion}")
    parts.append("")

    parts.append("## 9. Conclusion\n")
    parts.append(_conclusion(analysis))
    parts.append("")
    return "\n".join(parts)


def generate_md_report(project, analysis_results) -> str:
    """Write the feasibility report (Markdown, tables and text only) and the break-even chart.

    Args:
        project: the Project being evaluated.
        analysis_results: the analyze_costs_and_profits dict, optionally merged with
            the perform_sensitivity_analysis keys.

    Returns:
        Path (as str) of the written .md file in EVALUATION_DIR.
    """
    analysis = _complete_analysis(project, analysis_results or {})
    if _valid_sensitivity(analysis):
        sensitivity = {
            "sensitivity_analysis": analysis["sensitivity_analysis"],
            "suggestions": analysis["suggestions"],
        }
    else:
        sensitivity = perform_sensitivity_analysis(project, analysis)

    prediction = predict_daily_orders(project)
    _save_break_even_chart(project, analysis)

    markdown = _build_markdown(project, prediction, analysis, sensitivity)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
