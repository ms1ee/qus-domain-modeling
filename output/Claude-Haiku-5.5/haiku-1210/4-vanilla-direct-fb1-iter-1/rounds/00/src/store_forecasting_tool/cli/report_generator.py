"""Markdown feasibility report and break-even / sensitivity chart generation."""

from __future__ import annotations

import math
from pathlib import Path
from typing import TYPE_CHECKING, Dict, List, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    OPERATING_DAYS_PER_MONTH,
    PAYBACK_TARGET_MONTHS,
    perform_sensitivity_analysis,
)

if TYPE_CHECKING:
    from ..core.project_models import Project

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _fmt_money(value: float) -> str:
    return f"{float(value):,.2f}"


def _fmt_months(value: float) -> str:
    if math.isinf(value):
        return "Never (non-positive cash flow)"
    return f"{value:.1f} months"


def _fmt_orders(value: float) -> str:
    if math.isinf(value):
        return "Not reachable (non-positive unit contribution)"
    return f"{value:,.0f} orders/month"


def _plot_break_even(project: "Project", results: Dict[str, object], path: Path) -> Path:
    price = float(results["avg_item_price"])  # type: ignore[arg-type]
    fixed = float(results["monthly_fixed_cost"])  # type: ignore[arg-type]
    variable = float(results["variable_cost_per_order"])  # type: ignore[arg-type]
    current_orders = float(results["predicted_daily_orders"]) * OPERATING_DAYS_PER_MONTH  # type: ignore[arg-type]
    break_even = float(results["break_even_monthly_orders"])  # type: ignore[arg-type]

    finite_be = break_even if math.isfinite(break_even) else 0.0
    upper = max(current_orders * 1.6, finite_be * 1.3, 100.0)
    xs = [upper * i / 100.0 for i in range(101)]
    revenue = [x * price for x in xs]
    cost = [fixed + x * variable for x in xs]
    profit = [r - c for r, c in zip(revenue, cost)]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, color="tab:blue", label="Revenue")
    ax.plot(xs, cost, color="tab:orange", label="Total cost")
    ax.plot(xs, profit, color="tab:gray", linestyle="--", label="Net profit")
    ax.axhline(0.0, color="black", linewidth=0.8)

    if math.isfinite(break_even):
        ax.scatter([break_even], [break_even * price], color="red", zorder=5,
                   label=f"Break-even point ({break_even:,.0f} orders/mo)")

    scenarios = [(0.6, "60%"), (0.8, "80%"), (1.0, "100%"), (1.2, "120%")]
    for factor, label in scenarios:
        x = current_orders * factor
        y = x * price - (fixed + x * variable)
        ax.scatter([x], [y], color="purple", s=25, zorder=6)
        ax.annotate(f"{label}: {y:,.0f}", (x, y), textcoords="offset points", xytext=(4, 6), fontsize=8)

    ax.scatter([current_orders], [current_orders * price], color="green", zorder=5,
               label=f"Forecast operating point ({current_orders:,.0f} orders/mo)")
    ax.set_xlabel("Monthly orders")
    ax.set_ylabel("Amount (currency units)")
    ax.set_title(f"Cost-Volume-Profit Analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _plot_sensitivity(project: "Project", sensitivity: List, path: Path) -> Path:
    ordered = list(reversed(sensitivity))
    labels = [str(item[0]) for item in ordered]
    values = [float(item[1]) for item in ordered]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(labels, values, color="steelblue")
    ax.set_xlabel("Impact on monthly net profit (+/-10% change)")
    ax.set_title(f"Sensitivity Ranking: {project.name}")
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _table(rows: List[tuple], headers: tuple) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def _render_markdown(project: "Project", results: Dict[str, object],
                     chart_name: str, sens_chart_name: Optional[str]) -> str:
    lines: List[str] = []
    add = lines.append

    orders = float(results["predicted_daily_orders"])  # type: ignore[arg-type]
    price = float(results["avg_item_price"])  # type: ignore[arg-type]
    gross_margin = float(results["gross_profit_margin"])  # type: ignore[arg-type]
    net_profit = float(results["net_profit"])  # type: ignore[arg-type]
    payback = float(results["payback_period_months"])  # type: ignore[arg-type]
    sensitivity: List = list(results.get("sensitivity_analysis", []))  # type: ignore[arg-type]
    suggestions: List[str] = list(results.get("suggestions", []))  # type: ignore[arg-type]

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("## 1. Store Profile")
    add("")
    lines += _table([
        ("City", project.city),
        ("Region", project.area),
        ("Business district type", project.business_circle_type),
        ("Longitude", f"{project.longitude:.6f}"),
        ("Latitude", f"{project.latitude:.6f}"),
    ], ("Item", "Value"))
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    lines += _table([
        ("Average daily order volume", f"{orders:,.1f} orders/day"),
        ("Customer unit price (after subsidy)", _fmt_money(price)),
        ("Gross profit margin", f"{gross_margin:.1%}"),
        ("Net profit (monthly)", _fmt_money(net_profit)),
        ("Payback period", _fmt_months(payback)),
    ], ("KPI", "Value"))
    add("")

    add("## 3. Input Parameters")
    add("")
    lines += _table([
        ("Average item list price", _fmt_money(project.avg_item_price)),
        ("Daily potential customers", f"{project.daily_customers:,.1f}"),
        ("Base conversion rate", f"{project.conversion_rate:.1%}"),
        ("Ingredient cost ratio", f"{project.ingredient_cost_ratio:.1%}"),
        ("Packaging cost ratio", f"{project.packaging_cost_ratio:.1%}"),
        ("Commission rate", f"{project.commission_rate:.1%}"),
        ("Platform fee rate", f"{project.platform_fee_rate:.1%}"),
        ("Platform subsidy rate", f"{project.platform_subsidy_rate:.1%}"),
        ("Price elasticity", f"{project.price_elasticity:.2f}"),
        ("Category influence factor", f"{project.category_influence_factor:.2f}"),
        ("Monthly rent", _fmt_money(project.monthly_rent)),
        ("Monthly labor cost", _fmt_money(project.monthly_labor_cost)),
        ("Monthly marketing cost", _fmt_money(project.monthly_marketing_cost)),
        ("Initial investment", _fmt_money(project.initial_investment)),
    ], ("Parameter", "Value"))
    add("")
    add("Category mix:")
    add("")
    lines += _table([(k, f"{v:.1%}") for k, v in project.categories.items()], ("Category", "Share"))
    add("")

    add("## 4. Cost Structure")
    add("")
    fixed_breakdown = results.get("fixed_cost_breakdown", {})
    variable_breakdown = results.get("variable_cost_breakdown", {})
    lines += _table([(k, _fmt_money(v)) for k, v in dict(fixed_breakdown).items()]  # type: ignore[arg-type]
                    + [("Total fixed (monthly)", _fmt_money(float(results["monthly_fixed_cost"])))],  # type: ignore[arg-type]
                    ("Fixed cost item", "Monthly amount"))
    add("")
    lines += _table([(k, _fmt_money(v)) for k, v in dict(variable_breakdown).items()]  # type: ignore[arg-type]
                    + [("Total variable (monthly)", _fmt_money(float(results["monthly_variable_cost"])))],  # type: ignore[arg-type]
                    ("Variable cost item", "Monthly amount"))
    add("")
    add(f"- Contribution per order: {_fmt_money(float(results['contribution_per_order']))} "  # type: ignore[arg-type]
        f"({float(results['contribution_margin_ratio']):.1%} of unit price)")  # type: ignore[arg-type]
    add(f"- Monthly revenue: {_fmt_money(float(results['monthly_revenue']))}")  # type: ignore[arg-type]
    add("")
    add("Category contribution per order (equal-price assumption):")
    add("")
    lines += _table([(k, _fmt_money(v)) for k, v in dict(results.get("category_contribution", {})).items()],  # type: ignore[arg-type]
                    ("Category", "Contribution per order"))
    add("")

    add("## 5. Break-even (Cost-Volume-Profit) Analysis")
    add("")
    be_monthly = float(results["break_even_monthly_orders"])  # type: ignore[arg-type]
    be_daily = float(results["break_even_daily_orders"])  # type: ignore[arg-type]
    lines += _table([
        ("Break-even volume", _fmt_orders(be_monthly)),
        ("Break-even volume (daily)", "Not reachable" if math.isinf(be_daily) else f"{be_daily:,.1f} orders/day"),
        ("Forecast volume (daily)", f"{orders:,.1f} orders/day"),
        ("Margin of safety", f"{float(results['margin_of_safety']):.1%}"),  # type: ignore[arg-type]
    ], ("Metric", "Value"))
    add("")
    add("Tier adjustments:")
    add("")
    for note in results.get("tier_adjustments", []):  # type: ignore[union-attr]
        add(f"- {note}")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 6. Sensitivity Analysis")
    add("")
    if sensitivity:
        rows = [(i + 1, name, _fmt_money(value)) for i, (name, value) in enumerate(sensitivity)]
        lines += _table(rows, ("Rank", "Factor", "Impact on monthly net profit (+/-10%)"))
        add("")
        add("Key factors affecting profitability:")
        add("")
        for i, (name, value) in enumerate(sensitivity[:3]):
            add(f"{i + 1}. **{name}** (impact {_fmt_money(value)})")
        add("")
        if sens_chart_name:
            add(f"![Sensitivity chart]({sens_chart_name})")
            add("")
    else:
        add("No sensitivity data available.")
        add("")

    add("## 7. Improvement Suggestions")
    add("")
    for i, text in enumerate(suggestions):
        add(f"{i + 1}. {text}")
    add("")

    add("## 8. Validation Notes")
    add("")
    notes = project.consistency_warnings()
    if notes:
        for note in notes:
            add(f"- {note}")
    else:
        add("- No consistency warnings; all parameters are within benchmark ranges.")
    add("")
    add(f"_Payback target: {PAYBACK_TARGET_MONTHS:.0f} months._")
    add("")
    return "\n".join(lines)


def generate_md_report(project: "Project", analysis_results: Dict[str, object]) -> str:
    """Write the feasibility report (Markdown) plus chart PNGs to EVALUATION_DIR.

    Returns the path of the written .md file as a string.
    """
    results = dict(analysis_results)
    if "suggestions" not in results or "sensitivity_analysis" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _plot_break_even(project, results, chart_path)

    sensitivity = list(results.get("sensitivity_analysis", []))  # type: ignore[arg-type]
    sens_chart_name: Optional[str] = None
    if sensitivity:
        sens_path = EVALUATION_DIR / f"{project.name}_sensitivity_chart.png"
        _plot_sensitivity(project, sensitivity, sens_path)
        sens_chart_name = sens_path.name

    markdown = _render_markdown(project, results, chart_path.name, sens_chart_name)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
