"""Markdown feasibility reports and break-even charts."""
from __future__ import annotations

from pathlib import Path
from typing import List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..config import DAYS_PER_MONTH, EVALUATION_DIR, MAX_PAYBACK_MONTHS  # noqa: E402
from ..core.project_models import Project  # noqa: E402


def _safe_name(name: str) -> str:
    cleaned = str(name).replace("/", "_").replace("\\", "_").strip()
    return cleaned or "project"


def _money(value: float) -> str:
    return f"{float(value):,.2f}"


def _md_table(headers: List[str], rows: List[tuple]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _plot_break_even_chart(project: Project, analysis: dict, chart_path: Path) -> Path:
    """Plot cost and revenue lines for several price (subsidy) scenarios with break-even points."""
    price = float(analysis["avg_item_price"])
    variable_ratio = float(analysis["variable_cost_ratio"])
    fixed = float(analysis["fixed_costs_monthly"])
    orders_now = float(analysis["predicted_daily_orders"])
    subsidy = float(analysis.get("platform_subsidy_rate", project.platform_subsidy_rate))

    scenarios = [
        ("Full price", float(project.avg_item_price)),
        ("Current subsidy", price),
        ("Double subsidy", float(project.avg_item_price) * (1.0 - min(1.0, 2.0 * subsidy))),
    ]

    break_evens = []
    for _, scenario_price in scenarios:
        contribution = scenario_price * (1.0 - variable_ratio)
        if contribution > 0 and fixed > 0:
            break_evens.append(fixed / (DAYS_PER_MONTH * contribution))
    x_max = max([orders_now, 10.0] + break_evens) * 1.6
    x = np.linspace(0.0, x_max, 200)

    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.plot(
        x,
        fixed + x * DAYS_PER_MONTH * price * variable_ratio,
        color="black",
        linestyle="--",
        label="Total cost (current price)",
    )

    colors = ["tab:green", "tab:blue", "tab:orange"]
    for (label, scenario_price), color in zip(scenarios, colors):
        ax.plot(
            x,
            x * DAYS_PER_MONTH * scenario_price,
            color=color,
            label=f"Revenue - {label} (RMB {scenario_price:.2f})",
        )
        contribution = scenario_price * (1.0 - variable_ratio)
        if contribution > 0 and fixed > 0:
            be_orders = fixed / (DAYS_PER_MONTH * contribution)
            be_revenue = be_orders * DAYS_PER_MONTH * scenario_price
            ax.scatter([be_orders], [be_revenue], color=color, zorder=5)
            ax.annotate(
                f"{label}: {be_orders:.1f}/day",
                (be_orders, be_revenue),
                textcoords="offset points",
                xytext=(5, 8),
                fontsize=8,
            )

    ax.axvline(orders_now, color="gray", linestyle=":", label=f"Predicted orders ({orders_now:.1f}/day)")
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Monthly amount (RMB)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _build_markdown(
    project: Project,
    analysis: dict,
    chart_name: str,
    sensitivity: list,
    break_even_sensitivity: list,
    suggestions: list,
) -> str:
    curve = analysis.get("fluctuation_curve", {}) or {}
    payback = float(analysis.get("payback_period_months", 0.0))
    payback_text = "Not paid back within horizon" if payback >= MAX_PAYBACK_MONTHS else f"{payback:.1f} months"
    predicted = float(analysis.get("predicted_daily_orders", 0.0))
    break_even = float(analysis.get("break_even_daily_orders", 0.0))
    safety = (predicted - break_even) / predicted * 100.0 if predicted > 0 else 0.0

    out: List[str] = []
    out.append(f"# Store Feasibility Report: {project.name}")
    out.append("")
    out.append("## 1. Store Profile")
    out.append("")
    out.append(_md_table(
        ["Item", "Value"],
        [
            ("City", project.city),
            ("Region", project.area),
            ("Business district type", project.business_circle_type),
            ("Coordinates (longitude, latitude)", f"{project.longitude:.5f}, {project.latitude:.5f}"),
            ("Initial investment (RMB)", _money(project.initial_investment)),
        ],
    ))
    out.append("")
    out.append("### Category composition")
    out.append("")
    out.append(_md_table(
        ["Category", "Proportion"],
        [(name, f"{ratio * 100:.1f}%") for name, ratio in project.categories.items()],
    ))
    out.append("")

    out.append("## 2. Key Performance Indicators")
    out.append("")
    out.append(_md_table(
        ["KPI", "Value"],
        [
            ("Average daily orders", f"{predicted:.2f}"),
            ("Customer unit price (RMB)", _money(analysis.get("avg_item_price", 0.0))),
            ("Gross profit margin", f"{float(analysis.get('gross_profit_margin', 0.0)) * 100:.2f}%"),
            ("Net profit (monthly, RMB)", _money(analysis.get("net_profit", 0.0))),
            ("Payback period", payback_text),
            ("Break-even daily orders", f"{break_even:.2f}"),
        ],
    ))
    out.append("")

    out.append("## 3. Order Volume Forecast")
    out.append("")
    out.append(_md_table(
        ["Stage / Parameter", "Value"],
        [
            ("Location exposure factor", analysis.get("location_factor", 0.0)),
            ("Exposure (customers/day)", analysis.get("exposure", 0.0)),
            ("In-store conversion rate", analysis.get("in_store_conversion", 0.0)),
            ("Category influence factor", analysis.get("category_influence", 0.0)),
            ("Platform subsidy rate", f"{float(analysis.get('platform_subsidy_rate', 0.0)) * 100:.1f}%"),
            ("Price elasticity coefficient", analysis.get("price_elasticity", 0.0)),
            ("Order conversion rate", analysis.get("order_conversion", 0.0)),
            ("Predicted monthly orders", analysis.get("predicted_monthly_orders", 0.0)),
        ],
    ))
    out.append("")
    out.append("### Order fluctuation curve (STL)")
    out.append("")
    out.append(_md_table(
        ["Period", "Factor", "Expected daily orders"],
        [
            ("Weekday", curve.get("weekday_factor", 0.0), curve.get("weekday_orders", 0.0)),
            ("Weekend", curve.get("weekend_factor", 0.0), curve.get("weekend_orders", 0.0)),
            ("Holiday", curve.get("holiday_factor", 0.0), curve.get("holiday_orders", 0.0)),
        ],
    ))
    out.append("")

    out.append("## 4. Cost Structure")
    out.append("")
    out.append(_md_table(
        ["Item", "Monthly value (RMB)"],
        [
            ("Revenue", _money(analysis.get("monthly_revenue", 0.0))),
            ("Variable costs", _money(analysis.get("monthly_variable_costs", 0.0))),
            ("Fixed costs (incl. depreciation)", _money(analysis.get("fixed_costs_monthly", 0.0))),
            ("  of which depreciation", _money(analysis.get("depreciation_monthly", 0.0))),
            ("Gross profit", _money(analysis.get("gross_profit_monthly", 0.0))),
            ("Net profit", _money(analysis.get("net_profit", 0.0))),
        ],
    ))
    out.append("")
    out.append(f"- Variable cost ratio: {float(analysis.get('variable_cost_ratio', 0.0)) * 100:.2f}% of revenue")
    out.append(f"- Contribution per order: RMB {float(analysis.get('contribution_per_order', 0.0)):.2f}")
    out.append(f"- Ingredient tier factor: {analysis.get('ingredient_tier_factor', 1.0)}")
    out.append("")
    category_contrib = analysis.get("category_unit_contribution", {}) or {}
    if category_contrib:
        out.append("### Category unit contribution")
        out.append("")
        out.append(_md_table(
            ["Category", "Unit contribution (RMB)"],
            [(name, f"{value:.2f}") for name, value in category_contrib.items()],
        ))
        out.append("")

    out.append("## 5. Break-even Analysis")
    out.append("")
    out.append(f"- Break-even daily orders: **{break_even:.2f}**")
    out.append(f"- Predicted daily orders: **{predicted:.2f}**")
    out.append(f"- Safety margin above break-even: **{safety:.1f}%**")
    out.append("")
    out.append(f"![Break-even chart]({chart_name})")
    out.append("")

    out.append("## 6. Sensitivity Ranking")
    out.append("")
    out.append("### Net profit sensitivity (+10% change in factor)")
    out.append("")
    out.append(_md_table(
        ["Rank", "Factor", "Net profit change (%)"],
        [(i + 1, name, f"{value:+.2f}") for i, (name, value) in enumerate(sensitivity)],
    ))
    out.append("")
    out.append("### Break-even sensitivity (+10% change in factor)")
    out.append("")
    out.append(_md_table(
        ["Rank", "Factor", "Break-even change (%)"],
        [(i + 1, name, f"{value:+.2f}") for i, (name, value) in enumerate(break_even_sensitivity)],
    ))
    out.append("")

    out.append("## 7. Recommendations")
    out.append("")
    for suggestion in suggestions:
        out.append(f"- {suggestion}")
    out.append("")
    return "\n".join(out)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a Markdown feasibility report and break-even chart; return the report path."""
    merged = dict(analysis_results)
    if "sensitivity_analysis" not in merged or "suggestions" not in merged:
        merged.update(perform_sensitivity_analysis(project, merged))
    sensitivity = list(merged.get("sensitivity_analysis", []))
    break_even_sensitivity = list(merged.get("break_even_sensitivity", []))
    if not break_even_sensitivity:
        break_even_sensitivity = list(perform_sensitivity_analysis(project, merged).get("break_even_sensitivity", []))
    suggestions = list(merged.get("suggestions", []))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    base_name = _safe_name(project.name)
    chart_name = f"{base_name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    _plot_break_even_chart(project, merged, chart_path)

    markdown = _build_markdown(
        project, merged, chart_name, sensitivity, break_even_sensitivity, suggestions
    )
    report_path = EVALUATION_DIR / f"{base_name}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
