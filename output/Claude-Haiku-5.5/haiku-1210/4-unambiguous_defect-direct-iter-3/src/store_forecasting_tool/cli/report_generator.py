"""Break-even charts and Markdown feasibility reports."""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    OPERATING_DAYS_PER_MONTH,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402

# <task root>/evaluation/ (sibling of src/)
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

SCENARIO_FACTORS = (0.5, 0.8, 1.0, 1.2)


def format_payback(months: float) -> str:
    """Human-readable payback period."""
    if not math.isfinite(months):
        return "Never (no payback)"
    return f"{months:.1f} months"


def format_break_even(daily_orders: float) -> str:
    """Human-readable break-even volume."""
    if not math.isfinite(daily_orders):
        return "No break-even (contribution per order <= 0)"
    return f"{daily_orders:,.0f} orders/day"


def _file_stem(project: Project) -> str:
    return str(project.name).replace("/", "_").replace("\\", "_")


def build_break_even_chart(project: Project, analysis_results: dict) -> Path:
    """Draw revenue vs. total cost across order volumes and save it as PNG.

    The chart is written to ``EVALUATION_DIR / f"{project.name}_break_even_chart.png"``.
    """
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    price = float(analysis_results["avg_item_price"])
    fixed = float(analysis_results["fixed_costs_monthly"])
    variable = float(analysis_results["variable_cost_per_order"])
    daily = float(analysis_results["predicted_daily_orders"])
    breakeven = float(analysis_results["break_even_daily_orders"])
    breakeven_finite = math.isfinite(breakeven)

    top = max(daily * 2.0, (breakeven * 1.5) if breakeven_finite else 0.0, 10.0)
    xs = [top * i / 100.0 for i in range(101)]
    revenue = [x * OPERATING_DAYS_PER_MONTH * price for x in xs]
    total_cost = [fixed + x * OPERATING_DAYS_PER_MONTH * variable for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:green")
    ax.plot(xs, total_cost, label="Monthly total cost", color="tab:red")

    if breakeven_finite:
        be_revenue = breakeven * OPERATING_DAYS_PER_MONTH * price
        ax.axvline(breakeven, linestyle="--", color="gray")
        ax.scatter([breakeven], [be_revenue], color="black", zorder=5)
        ax.annotate(
            f"Break-even: {breakeven:,.0f} orders/day",
            xy=(breakeven, be_revenue),
            xytext=(10, 15),
            textcoords="offset points",
        )

    for factor in SCENARIO_FACTORS:
        x = daily * factor
        scenario_revenue = x * OPERATING_DAYS_PER_MONTH * price
        scenario_profit = x * OPERATING_DAYS_PER_MONTH * (price - variable) - fixed
        ax.scatter([x], [scenario_revenue], color="tab:blue", zorder=5)
        ax.annotate(
            f"{factor:.0%} volume: net {scenario_profit:,.0f}",
            xy=(x, scenario_revenue),
            xytext=(5, -18 if factor >= 1.0 else 8),
            textcoords="offset points",
            fontsize=8,
        )

    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"{project.name} - break-even analysis")
    ax.legend(loc="upper left")
    ax.grid(alpha=0.3)

    path = EVALUATION_DIR / f"{_file_stem(project)}_break_even_chart.png"
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return path


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a Markdown feasibility report and return the path of the written file."""
    results = dict(analysis_results)
    if "suggestions" not in results or "sensitivity_analysis" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)
    chart_path = build_break_even_chart(project, results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{_file_stem(project)}_feasibility_report.md"

    sensitivity = list(results["sensitivity_analysis"])
    suggestions = list(results["suggestions"])
    cost_breakdown = results.get("cost_breakdown", {})
    classification = results.get("cost_classification", {})
    fixed_items = set(classification.get("fixed", []))
    variable_items = set(classification.get("variable", []))

    lines: list[str] = []
    lines.append(f"# Feasibility Report: {project.name}")
    lines.append("")
    lines.append("## 1. Store Profile")
    lines.append("")
    lines.extend(_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region / area", project.area],
            ["Business circle type", project.business_circle_type],
            ["Coordinates (lon, lat)", f"{float(project.longitude):.4f}, {float(project.latitude):.4f}"],
            ["Initial investment", f"{float(project.initial_investment):,.0f}"],
        ],
    ))
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.extend(_table(
        ["Indicator", "Value"],
        [
            ["Average daily orders", f"{results['predicted_daily_orders']:,.1f}"],
            ["Customer unit price", f"{results['avg_item_price']:,.2f}"],
            ["Gross profit margin", f"{results['gross_profit_margin']:.1f}%"],
            ["Monthly net profit", f"{results['net_profit']:,.0f}"],
            ["Payback period", format_payback(results["payback_period_months"])],
            ["Break-even volume", format_break_even(results["break_even_daily_orders"])],
        ],
    ))
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    lines.extend(_table(
        ["Stage / parameter", "Value"],
        [
            ["Exposure (location-adjusted)", f"{prediction['exposure']:,.1f}"],
            ["Location factor", f"{prediction['location_factor']:.2f}"],
            ["Category match factor", f"{prediction['category_match']:.3f}"],
            ["In-store conversion", f"{prediction['in_store_conversion']:.3f}"],
            ["Order conversion", f"{prediction['order_conversion']:.3f}"],
            ["Platform subsidy rate", f"{prediction['platform_subsidy_rate']:.1%}"],
            ["Price elasticity", f"{prediction['price_elasticity']:.2f}"],
            ["Category influence factor", f"{prediction['category_influence_factor']:.2f}"],
            ["Weekday orders/day", f"{prediction['weekday_orders']:,.1f}"],
            ["Weekend orders/day", f"{prediction['weekend_orders']:,.1f}"],
            ["Holiday orders/day", f"{prediction['holiday_orders']:,.1f}"],
        ],
    ))
    lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    cost_rows = []
    for item, amount in cost_breakdown.items():
        if item in fixed_items:
            kind = "Fixed"
        elif item in variable_items:
            kind = "Variable"
        else:
            kind = "Income"
        cost_rows.append([item.replace("_", " ").capitalize(), kind, f"{amount:,.0f}"])
    lines.extend(_table(["Item", "Type", "Monthly amount"], cost_rows))
    lines.append("")
    lines.append(f"- Variable cost per order: {results['variable_cost_per_order']:,.2f}")
    lines.append(f"- Contribution per order: {results['contribution_per_order']:,.2f}")
    for note in results.get("tier_notes", []):
        lines.append(f"- {note}")
    lines.append("")

    lines.append("## 5. Category Contribution")
    lines.append("")
    category_rows = [
        [name, f"{value:,.0f}"] for name, value in results.get("category_contribution", {}).items()
    ]
    if category_rows:
        lines.extend(_table(["Category", "Monthly contribution"], category_rows))
    else:
        lines.append("No category data available.")
    lines.append("")

    lines.append("## 6. Break-even Analysis")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_path.name})")
    lines.append("")
    lines.append(
        f"Break-even volume: {format_break_even(results['break_even_daily_orders'])}. "
        f"Predicted volume: {results['predicted_daily_orders']:,.1f} orders/day."
    )
    lines.append("")

    lines.append("## 7. Sensitivity Ranking")
    lines.append("")
    lines.append("Impact is the percentage change in monthly net profit when the factor rises by 10%.")
    lines.append("")
    lines.extend(_table(
        ["Rank", "Factor", "Net profit impact (%)"],
        [[str(i), name, f"{value:+.2f}"] for i, (name, value) in enumerate(sensitivity, 1)],
    ))
    lines.append("")

    lines.append("## 8. Key Factors Affecting Profitability")
    lines.append("")
    top_factors = sensitivity[:3]
    if top_factors:
        for name, value in top_factors:
            lines.append(f"- **{name}**: {value:+.2f}% net profit impact per 10% change")
    else:
        lines.append("No sensitivity data available.")
    lines.append("")

    lines.append("## 9. Suggestions")
    lines.append("")
    for index, text in enumerate(suggestions, 1):
        lines.append(f"{index}. {text}")
    lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
