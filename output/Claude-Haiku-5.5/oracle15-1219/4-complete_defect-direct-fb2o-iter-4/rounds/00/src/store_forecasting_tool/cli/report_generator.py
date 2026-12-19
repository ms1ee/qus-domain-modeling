"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    FACTOR_LABELS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.constants import DAYS_PER_MONTH, PAYBACK_NEVER_MONTHS  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _fmt_money(value: float) -> str:
    return f"{value:,.2f}"


def _fmt_payback(value: float) -> str:
    return "never pays back" if value >= PAYBACK_NEVER_MONTHS else f"{value:.1f} months"


def _fmt_orders(value: float) -> str:
    return "unreachable" if not math.isfinite(value) else f"{value:,.1f}"


def _plot_break_even(project: Project, results: dict, path: Path) -> None:
    daily = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    fixed = float(results["monthly_fixed_costs"])
    contribution = float(results["contribution_per_order"])

    upper_candidates = [daily * 1.6, 10.0]
    if math.isfinite(break_even):
        upper_candidates.append(break_even * 1.6)
    upper = max(upper_candidates)

    xs = [upper * i / 100.0 for i in range(101)]
    ys = [x * DAYS_PER_MONTH * contribution - fixed for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, ys, label="Monthly net profit")
    ax.axhline(0.0, color="grey", linestyle="--", linewidth=1)

    scenarios = ((0.7, "Pessimistic (-30%)"), (1.0, "Base case"), (1.3, "Optimistic (+30%)"))
    for factor, label in scenarios:
        x = daily * factor
        y = x * DAYS_PER_MONTH * contribution - fixed
        ax.scatter([x], [y], zorder=3)
        ax.annotate(label, (x, y), textcoords="offset points", xytext=(5, 5))

    if math.isfinite(break_even):
        ax.axvline(break_even, color="red", linestyle=":", label=f"Break-even ({break_even:.1f} orders/day)")

    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit (currency)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a feasibility analysis report in Markdown and return its path.

    ``analysis_results`` is the dictionary returned by
    ``analyze_costs_and_profits``, optionally merged with the keys returned by
    ``perform_sensitivity_analysis``.  Missing values are recomputed.  The
    break-even chart is written to ``EVALUATION_DIR / f"{project.name}_break_even_chart.png"``.
    """
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    prediction = predict_daily_orders(project)
    base = analyze_costs_and_profits(project, prediction)
    results = {**base, **analysis_results}
    sensitivity = perform_sensitivity_analysis(project, base)
    results.setdefault("sensitivity_analysis", sensitivity["sensitivity_analysis"])
    results.setdefault("suggestions", sensitivity["suggestions"])

    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _plot_break_even(project, results, chart_path)

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    lines = [
        f"# Feasibility Analysis Report: {project.name}",
        "",
        "## 1. Store Overview",
        "",
        "| Item | Value |",
        "| --- | --- |",
        f"| City | {project.city} |",
        f"| Region | {project.area} |",
        f"| Business circle type | {project.business_circle_type} |",
        f"| Coordinates (lon, lat) | {project.longitude:.4f}, {project.latitude:.4f} |",
        "",
        "## 2. Key Performance Indicators",
        "",
        "| KPI | Value |",
        "| --- | --- |",
        f"| Average daily orders | {results['predicted_daily_orders']:,.1f} |",
        f"| Customer unit price (after subsidy) | {_fmt_money(results['avg_item_price'])} |",
        f"| Gross profit margin | {results['gross_profit_margin']:.1f}% |",
        f"| Monthly net profit | {_fmt_money(results['net_profit'])} |",
        f"| Payback period | {_fmt_payback(results['payback_period_months'])} |",
        "",
        "## 3. Order Volume Forecast",
        "",
        f"- Exposure (location-adjusted traffic): {prediction['exposure']:,.1f}",
        f"- Category match score: {prediction['category_match']:.3f}",
        f"- In-store conversion rate: {prediction['in_store_conversion']:.1%}",
        f"- Order conversion rate: {prediction['order_conversion']:.1%}",
        f"- Subsidy demand uplift: {prediction['subsidy_uplift']:.3f}",
        "",
        "| Period | Average daily orders |",
        "| --- | --- |",
        f"| Weekday | {prediction['period_orders']['weekday']:,.1f} |",
        f"| Weekend | {prediction['period_orders']['weekend']:,.1f} |",
        f"| Holiday | {prediction['period_orders']['holiday']:,.1f} |",
        "",
        "## 4. Cost Structure",
        "",
        f"- Monthly revenue: {_fmt_money(results['monthly_revenue'])}",
        f"- Monthly variable costs (ingredients, packaging, commission, platform fee): "
        f"{_fmt_money(results['monthly_variable_costs'])}",
        f"- Monthly fixed costs (rent, labor, marketing, depreciation): "
        f"{_fmt_money(results['monthly_fixed_costs'])}",
        f"- Ingredient bulk discount applied: {results['ingredient_discount']:.0%}",
        f"- Delivery subsidy fee relief applied: {results['platform_fee_relief']:.1%}",
        "",
        "## 5. Contribution Margin",
        "",
        f"- Contribution per order: {_fmt_money(results['contribution_per_order'])}",
        "",
        "| Category | Unit contribution |",
        "| --- | --- |",
    ]
    for name, value in results.get("category_contribution", {}).items():
        lines.append(f"| {name} | {_fmt_money(value)} |")

    lines += [
        "",
        "## 6. Break-even Analysis",
        "",
        f"- Break-even average daily orders: {_fmt_orders(results['break_even_daily_orders'])}",
        f"- Margin of safety: {results['margin_of_safety']:.1%}",
        "",
        f"![Break-even chart]({chart_path.name})",
        "",
        "## 7. Sensitivity Ranking",
        "",
        "Impact = change in monthly net profit for a +10% change of the factor.",
        "",
        "| Rank | Factor | Impact on monthly net profit |",
        "| --- | --- | --- |",
    ]
    for rank, (factor, impact) in enumerate(results["sensitivity_analysis"], start=1):
        label = FACTOR_LABELS.get(factor, factor)
        lines.append(f"| {rank} | {label} | {_fmt_money(impact)} |")

    lines += ["", "## 8. Suggestions", ""]
    for suggestion in results["suggestions"]:
        lines.append(f"- {suggestion}")
    lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
