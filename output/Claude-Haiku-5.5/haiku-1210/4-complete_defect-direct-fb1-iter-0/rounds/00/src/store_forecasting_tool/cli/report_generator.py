"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR: Path = Path(__file__).resolve().parents[3] / "evaluation"

SCENARIO_PRICE_MULTIPLIERS: tuple[tuple[float, str], ...] = (
    (0.9, "Price -10%"),
    (1.0, "Base price"),
    (1.1, "Price +10%"),
)


def _fmt_money(value: float) -> str:
    return f"{value:,.2f}"


def _fmt_payback(value: float) -> str:
    if math.isinf(value):
        return "Not paid back under current assumptions"
    return f"{value:.1f} months"


def _fmt_orders(value: float) -> str:
    if math.isinf(value):
        return "Not reachable (no positive unit contribution)"
    return f"{value:.1f} orders/day"


def draw_break_even_chart(project: Project, results: dict) -> Path:
    """Draw revenue vs. total cost lines under three price scenarios and mark break-even points."""
    days = float(results["operating_days_per_month"])
    fixed = float(results["monthly_fixed_costs"])
    price = float(results["avg_item_price"])
    variable_ratio = float(results["variable_cost_ratio"])
    predicted = float(results["predicted_daily_orders"])

    breakevens: list[float] = []
    for multiplier, _ in SCENARIO_PRICE_MULTIPLIERS:
        margin = price * multiplier * (1.0 - variable_ratio)
        breakevens.append(fixed / (margin * days) if margin > 0 and days > 0 else math.inf)

    finite_breakevens = [value for value in breakevens if math.isfinite(value)]
    max_x = max([predicted * 2.0, 10.0, *(value * 1.5 for value in finite_breakevens)])
    xs = [max_x * i / 50.0 for i in range(51)]

    fig, ax = plt.subplots(figsize=(8, 5))
    colors = ["tab:blue", "tab:green", "tab:orange"]
    for (multiplier, label), breakeven, color in zip(SCENARIO_PRICE_MULTIPLIERS, breakevens, colors):
        unit = price * multiplier
        revenue = [x * days * unit for x in xs]
        cost = [fixed + x * days * unit * variable_ratio for x in xs]
        ax.plot(xs, revenue, color=color, label=f"Revenue ({label})")
        ax.plot(xs, cost, color=color, linestyle="--", label=f"Total cost ({label})")
        if math.isfinite(breakeven):
            y_value = breakeven * days * unit
            ax.scatter([breakeven], [y_value], color=color, zorder=5)
            ax.annotate(
                f"BE {breakeven:.0f}/day",
                (breakeven, y_value),
                textcoords="offset points",
                xytext=(5, 8),
                fontsize=8,
            )
    ax.axvline(predicted, color="gray", linestyle=":", label=f"Predicted orders ({predicted:.0f}/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=7)
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _build_markdown(project: Project, results: dict, chart_name: str) -> str:
    lines: list[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business circle type | {project.business_circle_type} |")
    add(f"| Coordinates (longitude, latitude) | {project.longitude:.6f}, {project.latitude:.6f} |")
    add(f"| Operating days per month | {project.operating_days_per_month} |")
    add("")

    add("## 2. Category Composition")
    add("")
    add("| Category | Ratio | Mix-weighted unit contribution (CNY) |")
    add("| --- | --- | --- |")
    unit_contrib = results.get("category_unit_contribution", {})
    for category, ratio in project.categories.items():
        add(f"| {category} | {ratio:.1%} | {_fmt_money(float(unit_contrib.get(category, 0.0)))} |")
    add("")

    add("## 3. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("| --- | --- |")
    add(f"| Average daily orders | {results['predicted_daily_orders']:.1f} |")
    add(f"| Customer unit price (CNY) | {_fmt_money(float(results['avg_item_price']))} |")
    add(f"| Gross profit margin | {float(results['gross_profit_margin']):.1%} |")
    add(f"| Monthly revenue (CNY) | {_fmt_money(float(results['monthly_revenue']))} |")
    add(f"| Monthly net profit (CNY) | {_fmt_money(float(results['net_profit']))} |")
    add(f"| Payback period | {_fmt_payback(float(results['payback_period_months']))} |")
    add("")

    add("## 4. Cost Structure")
    add("")
    add("### Fixed costs (monthly, CNY)")
    add("")
    add("| Item | Amount |")
    add("| --- | --- |")
    for key, value in results.get("fixed_cost_breakdown", {}).items():
        add(f"| {key.replace('_', ' ').capitalize()} | {_fmt_money(float(value))} |")
    add(f"| **Total fixed costs** | **{_fmt_money(float(results['monthly_fixed_costs']))}** |")
    add("")
    add("### Variable costs (monthly, CNY)")
    add("")
    add("| Item | Amount |")
    add("| --- | --- |")
    for key, value in results.get("variable_cost_breakdown", {}).items():
        add(f"| {key.replace('_', ' ').capitalize()} | {_fmt_money(float(value))} |")
    add(f"| **Total variable costs** | **{_fmt_money(float(results['monthly_variable_costs']))}** |")
    add("")
    add(f"- Contribution margin per order: {_fmt_money(float(results['contribution_margin_per_order']))} CNY "
        f"({float(results['contribution_margin_ratio']):.1%} of price)")
    add(f"- Ingredient bulk discount applied: {float(results.get('ingredient_discount_rate', 0.0)):.0%}")
    add("")

    add("## 5. Break-even Analysis")
    add("")
    add(f"- Break-even volume at base price: {_fmt_orders(float(results['break_even_daily_orders']))}")
    add(f"- Predicted volume: {results['predicted_daily_orders']:.1f} orders/day")
    add("- The chart shows three unit-price scenarios; the break-even points are marked on each line. "
        "Tiered ingredient discounts are approximated at the forecast volume.")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    add("Impact of a +10% change in each driver on monthly net profit (percent of |base net profit|).")
    add("")
    add("| Rank | Factor | Impact on net profit (%) |")
    add("| --- | --- | --- |")
    for rank, (factor, impact) in enumerate(results.get("sensitivity_analysis", []), start=1):
        add(f"| {rank} | {factor} | {float(impact):+.2f} |")
    add("")

    add("## 7. Recommendations")
    add("")
    for suggestion in results.get("suggestions", []):
        add(f"- {suggestion}")
    add("")

    add("## 8. Input Notes")
    add("")
    warnings = project.consistency_warnings()
    if warnings:
        for warning in warnings:
            add(f"- {warning}")
    else:
        add("- All inputs are within the benchmark ranges.")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart; return the report path."""
    merged = dict(analysis_results)
    if "sensitivity_analysis" not in merged or "suggestions" not in merged:
        merged.update(perform_sensitivity_analysis(project, merged))
    merged["sensitivity_analysis"] = [
        (str(name), float(value)) for name, value in merged["sensitivity_analysis"]
    ]

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = draw_break_even_chart(project, merged)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    content = _build_markdown(project, merged, chart_path.name)
    report_path.write_text(content, encoding="utf-8")
    return str(report_path)
