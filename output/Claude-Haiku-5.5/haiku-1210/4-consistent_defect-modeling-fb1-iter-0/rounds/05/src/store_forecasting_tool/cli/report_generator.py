"""Feasibility report (Markdown, text and tables only) and break-even chart generation."""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..config import TASK_ROOT  # noqa: E402
from ..analysis.cost_analyzer import (  # noqa: E402
    NEVER_PAYS_BACK_MONTHS,
    PARAMETER_LABELS,
    analyze_costs_and_profits,
    key_factors_in_input_order,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402

EVALUATION_DIR = TASK_ROOT / "evaluation"

SCENARIO_MULTIPLIERS = (0.5, 0.75, 1.0, 1.25, 1.5)
WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def _md_table(headers: list[str], rows: list[list]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _orders(value: float) -> str:
    return f"{value:,.2f}" if math.isfinite(value) else "Not reachable"


def _payback(value: float) -> str:
    if not math.isfinite(value) or value >= NEVER_PAYS_BACK_MONTHS:
        return "Never pays back"
    return f"{value:.1f} months"


def _scenario_rows(results: dict) -> list[list]:
    price = float(results["customer_unit_price"])
    variable = float(results["variable_cost_per_order"])
    fixed = float(results["monthly_fixed_costs"])
    days = float(results["days_per_month"])
    predicted = float(results["predicted_daily_orders"])
    rows = []
    for multiplier in SCENARIO_MULTIPLIERS:
        orders = predicted * multiplier
        revenue = orders * price * days
        variable_total = orders * variable * days
        net = revenue - variable_total - fixed
        rows.append([f"{multiplier:.0%}", f"{orders:,.2f}", _money(revenue), _money(net)])
    return rows


def _save_break_even_chart(project, results: dict) -> Path:
    """Write the break-even chart PNG to EVALUATION_DIR and return its path."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"

    price = float(results["customer_unit_price"])
    variable = float(results["variable_cost_per_order"])
    fixed = float(results["monthly_fixed_costs"])
    days = float(results["days_per_month"])
    predicted = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_order_volume"])

    upper = max(predicted * 1.8, 10.0)
    if math.isfinite(break_even):
        upper = max(upper, break_even * 1.3)
    xs = [upper * i / 100.0 for i in range(101)]
    revenue_line = [x * price * days for x in xs]
    cost_line = [fixed + x * variable * days for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue_line, label="Monthly revenue", color="tab:green")
    ax.plot(xs, cost_line, label="Monthly total cost", color="tab:red")

    scenario_x = [predicted * m for m in SCENARIO_MULTIPLIERS]
    scenario_y = [x * price * days for x in scenario_x]
    ax.scatter(scenario_x, scenario_y, color="tab:blue", zorder=3, label="Order-volume scenarios")

    ax.scatter(
        [predicted], [predicted * price * days],
        marker="*", s=180, color="tab:orange", zorder=4,
        label=f"Forecast ({predicted:.1f} orders/day)",
    )
    if math.isfinite(break_even):
        ax.axvline(break_even, linestyle="--", color="gray")
        ax.scatter(
            [break_even], [break_even * price * days],
            marker="o", s=60, color="black", zorder=5,
            label=f"Break-even ({break_even:.1f} orders/day)",
        )

    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="upper left")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _render_markdown(project, results: dict) -> str:
    sections: list[str] = []
    sections.append(f"# Feasibility Analysis Report: {project.name}\n")

    sections.append("## 1. Store Overview\n")
    sections.append(_md_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Coordinates (latitude, longitude)", f"{project.latitude:.6f}, {project.longitude:.6f}"],
            ["Initial investment", _money(project.initial_investment)],
            ["Category mix", ", ".join(f"{k} {v:.0%}" for k, v in project.categories.items())],
        ],
    ))

    sections.append("\n## 2. Key Performance Indicators\n")
    sections.append(_md_table(
        ["Indicator", "Value"],
        [
            ["Average daily orders", f"{results['predicted_daily_orders']:,.2f}"],
            ["Customer unit price (after platform subsidy)", _money(results["customer_unit_price"])],
            ["Gross profit margin", _pct(results["gross_profit_margin"])],
            ["Net profit (monthly)", _money(results["net_profit"])],
            ["Payback period", _payback(results["payback_period_months"])],
        ],
    ))

    sections.append("\n## 3. Cost Structure\n")
    revenue = float(results["monthly_revenue"])
    cost_rows = []
    for item in results["cost_items"]:
        share = item["monthly_amount"] / revenue if revenue > 0 else 0.0
        cost_rows.append([
            item["name"],
            item["behavior"],
            _money(item["monthly_amount"]),
            _pct(share),
        ])
    sections.append(_md_table(["Cost item", "Behavior", "Monthly amount", "Share of revenue"], cost_rows))
    sections.append(
        f"\nDiscounts applied: ingredient bulk discount {_pct(results['ingredient_discount_rate'])}, "
        f"delivery subsidy {_pct(results['delivery_subsidy_rate'])}.\n"
    )

    sections.append("\n## 4. Contribution Analysis\n")
    sections.append(_md_table(
        ["Per-order item", "Amount"],
        [
            ["Customer unit price", _money(results["customer_unit_price"])],
            ["Ingredient cost", _money(results["ingredient_cost_per_order"])],
            ["Packaging cost", _money(results["packaging_cost_per_order"])],
            ["Commission", _money(results["commission_per_order"])],
            ["Platform fee", _money(results["platform_fee_per_order"])],
            ["Unit contribution", _money(results["contribution_per_order"])],
            ["Contribution margin ratio", _pct(results["contribution_margin_ratio"])],
        ],
    ))
    sections.append("")
    category_rows = [
        [name, _pct(info["proportion"]), _money(info["unit_contribution"]), _money(info["weighted_contribution"])]
        for name, info in results["category_contribution"].items()
    ]
    sections.append(_md_table(
        ["Category", "Share", "Unit contribution", "Weighted contribution"], category_rows
    ))

    sections.append("\n## 5. Break-even Analysis\n")
    predicted = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_order_volume"])
    forecast_revenue = float(results["monthly_revenue"])
    if math.isfinite(break_even) and predicted > 0:
        safety = (predicted - break_even) / predicted
        safety_text = _pct(safety)
    else:
        safety_text = "N/A"
    break_even_revenue = float(results["break_even_revenue"])
    sections.append(_md_table(
        ["Measure", "Value"],
        [
            ["Break-even order volume (orders/day)", _orders(break_even)],
            ["Break-even monthly revenue", _money(break_even_revenue) if math.isfinite(break_even_revenue) else "Not reachable"],
            ["Forecast monthly revenue", _money(forecast_revenue)],
            ["Monthly fixed costs", _money(results["monthly_fixed_costs"])],
            ["Margin of safety", safety_text],
        ],
    ))
    sections.append("\n### Order-volume scenarios\n")
    sections.append(_md_table(
        ["Scenario (vs. forecast)", "Daily orders", "Monthly revenue", "Monthly net profit"],
        _scenario_rows(results),
    ))

    sections.append("\n## 6. Sensitivity Analysis\n")
    ranking = results.get("sensitivity_analysis", [])
    sections.append(_md_table(
        ["Rank", "Parameter", "Impact on monthly net profit"],
        [
            [rank, PARAMETER_LABELS.get(name, name), _money(value)]
            for rank, (name, value) in enumerate(ranking, start=1)
        ],
    ))
    key_factors = results.get("key_factors") or key_factors_in_input_order(ranking)
    sections.append("\n### Key factors affecting profitability (listed in input order)\n")
    for name, value in key_factors:
        sections.append(f"- {PARAMETER_LABELS.get(name, name)}: impact {_money(value)}")

    sections.append("\n## 7. Demand Fluctuation\n")
    sections.append(_md_table(
        ["Period type", "Fluctuation factor (1.00 = average)"],
        [[p["period_type"], f"{p['fluctuation_value']:.2f}"] for p in results.get("demand_patterns", [])],
    ))
    sections.append("")
    curve = results.get("weekly_curve", [])
    if curve:
        sections.append(_md_table(
            ["Day of week", "Relative demand"],
            [[WEEKDAY_NAMES[i], f"{value:.2f}"] for i, value in enumerate(curve)],
        ))

    sections.append("\n## 8. Improvement Suggestions\n")
    for index, suggestion in enumerate(results.get("suggestions", []), start=1):
        sections.append(f"{index}. {suggestion}")

    if project.warnings:
        sections.append("\n## 9. Input Warnings\n")
        for warning in project.warnings:
            sections.append(f"- {warning}")

    return "\n".join(sections) + "\n"


def _complete_results(project, analysis_results: dict) -> dict:
    """Fill in every key the report needs, letting caller-supplied values take precedence."""
    full = analyze_costs_and_profits(project, predict_daily_orders(project))
    full.update(analysis_results)
    return full


def generate_md_report(project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and the break-even chart.

    analysis_results is the analyze_costs_and_profits dict (or any dict with at least the
    headline KPI keys), optionally merged with the perform_sensitivity_analysis keys.
    Missing values are filled in from the project. Returns the path of the written .md file.
    """
    results = _complete_results(project, analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))
    if "key_factors" not in results:
        results["key_factors"] = key_factors_in_input_order(results["sensitivity_analysis"])

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    _save_break_even_chart(project, results)

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(_render_markdown(project, results), encoding="utf-8")
    return str(report_path)
