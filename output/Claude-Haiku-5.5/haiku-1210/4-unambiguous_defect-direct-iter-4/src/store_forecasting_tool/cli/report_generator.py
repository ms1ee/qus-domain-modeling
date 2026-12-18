"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import normalize_categories, predict_daily_orders  # noqa: E402
from ..core.paths import EVALUATION_DIR  # noqa: E402
from ..core.project_models import Project  # noqa: E402

__all__ = ["EVALUATION_DIR", "generate_md_report"]


def _finite(value: float) -> bool:
    return math.isfinite(float(value))


def _fmt_money(value: float) -> str:
    return f"{float(value):,.2f}" if _finite(value) else "N/A"


def _fmt_orders(value: float) -> str:
    return f"{float(value):,.1f}" if _finite(value) else "Not reachable"


def _fmt_months(value: float) -> str:
    return f"{float(value):.1f} months" if _finite(value) else "Never pays back"


def _draw_break_even_chart(project: Project, results: dict) -> Path:
    price = float(results["avg_item_price"])
    variable = float(results["variable_cost_per_order"])
    fixed = float(results["fixed_costs_monthly"])
    predicted = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    upper = max(predicted * 2.0, 10.0)
    if _finite(break_even):
        upper = max(upper, break_even * 1.5)
    steps = 60
    xs = [upper * i / steps for i in range(steps + 1)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + x * DAYS_PER_MONTH * variable for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, color="tab:green", label="Monthly revenue")
    ax.plot(xs, cost, color="tab:red", label="Monthly total cost")
    ax.axhline(fixed, color="tab:gray", linestyle=":", label="Monthly fixed cost")
    ax.axvline(predicted, color="tab:blue", linestyle="--",
               label=f"Predicted volume ({predicted:.0f} orders/day)")
    if _finite(break_even):
        ax.scatter([break_even], [break_even * DAYS_PER_MONTH * price], color="black",
                   zorder=5, label=f"Break-even ({break_even:.0f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _build_markdown(project: Project, results: dict, prediction: dict, chart_name: str) -> str:
    lines: list[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"Generated on {datetime.now():%Y-%m-%d %H:%M}")
    add("")

    add("## 1. Project Overview")
    add("")
    add("| Item | Value |")
    add("|------|-------|")
    add(f"| City | {project.city} |")
    add(f"| Area | {project.area} |")
    add(f"| Business circle type | {project.business_circle_type} |")
    add(f"| Coordinates (lon, lat) | {project.longitude:.5f}, {project.latitude:.5f} |")
    add(f"| Initial investment | {_fmt_money(project.initial_investment)} |")
    add(f"| Platform subsidy rate | {project.platform_subsidy_rate:.1%} |")
    add(f"| Price elasticity | {project.price_elasticity:.2f} |")
    add(f"| Category influence factor | {project.category_influence_factor:.2f} |")
    add("")
    add("### Category composition")
    add("")
    add("| Category | Share |")
    add("|----------|-------|")
    for name, share in normalize_categories(project.categories).items():
        add(f"| {name} | {share:.1%} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("|-----|-------|")
    add(f"| Average daily orders | {_fmt_orders(results['predicted_daily_orders'])} |")
    add(f"| Customer unit price | {_fmt_money(results['avg_item_price'])} |")
    add(f"| Gross profit margin | {results['gross_profit_margin']:.1%} |")
    add(f"| Monthly revenue | {_fmt_money(results['monthly_revenue'])} |")
    add(f"| Monthly net profit | {_fmt_money(results['net_profit'])} |")
    add(f"| Net profit margin | {results['net_profit_margin']:.1%} |")
    add(f"| Payback period | {_fmt_months(results['payback_period_months'])} |")
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    add("| Stage | Value |")
    add("|-------|-------|")
    add(f"| Daily exposure | {prediction['daily_exposure']:,.1f} |")
    add(f"| Location factor | {prediction['location_factor']:.2f} |")
    add(f"| Category match factor | {prediction['category_match_factor']:.3f} |")
    add(f"| In-store conversion rate | {prediction['in_store_rate']:.2%} |")
    add(f"| Price multiplier from subsidy | {prediction['price_multiplier']:.4f} |")
    add(f"| Order conversion rate | {prediction['order_conversion_rate']:.2%} |")
    add(f"| Weekday average orders | {prediction['weekday_orders']:,.1f} |")
    add(f"| Weekend average orders | {prediction['weekend_orders']:,.1f} |")
    add(f"| Holiday average orders | {prediction['holiday_orders']:,.1f} |")
    add("")

    add("## 4. Cost Structure")
    add("")
    add("### Variable costs (monthly)")
    add("")
    add("| Item | Amount |")
    add("|------|--------|")
    for name, amount in results["variable_cost_breakdown"].items():
        add(f"| {name.replace('_', ' ').title()} | {_fmt_money(amount)} |")
    add(f"| **Total variable costs** | {_fmt_money(results['variable_costs_monthly'])} |")
    add("")
    add("### Fixed costs (monthly)")
    add("")
    add("| Item | Amount |")
    add("|------|--------|")
    for name, amount in results["fixed_cost_breakdown"].items():
        add(f"| {name.replace('_', ' ').title()} | {_fmt_money(amount)} |")
    add(f"| **Total fixed costs** | {_fmt_money(results['fixed_costs_monthly'])} |")
    add("")
    add(f"Contribution per order: {_fmt_money(results['contribution_per_order'])} "
        f"({results['contribution_margin_ratio']:.1%} of unit price)")
    add("")
    add("### Category contributions")
    add("")
    add("| Category | Share | Monthly contribution |")
    add("|----------|-------|----------------------|")
    for name, info in results.get("category_contributions", {}).items():
        add(f"| {name} | {info['share']:.1%} | {_fmt_money(info['monthly_contribution'])} |")
    add("")

    add("## 5. Break-Even Analysis")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")
    add(f"- Break-even daily orders: {_fmt_orders(results['break_even_daily_orders'])}")
    add(f"- Break-even monthly orders: {_fmt_orders(results['break_even_monthly_orders'])}")
    add(f"- Predicted average daily orders: {_fmt_orders(results['predicted_daily_orders'])}")
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    add("Elasticity = relative change in monthly net profit per 1% change in the factor.")
    add("")
    add("| Rank | Factor | Elasticity | Direction |")
    add("|------|--------|------------|-----------|")
    for rank, (factor, value) in enumerate(results.get("sensitivity_analysis", []), start=1):
        direction = "profit rises with factor" if value > 0 else (
            "profit falls with factor" if value < 0 else "no effect")
        add(f"| {rank} | {factor} | {value:+.3f} | {direction} |")
    add("")

    add("## 7. Key Factors Affecting Profitability")
    add("")
    for factor, value in results.get("sensitivity_analysis", [])[:5]:
        add(f"- **{factor}**: elasticity {value:+.3f}")
    add("")

    add("## 8. Suggestions")
    add("")
    for index, suggestion in enumerate(results.get("suggestions", []), start=1):
        add(f"{index}. {suggestion}")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a Markdown feasibility report plus break-even chart; return the .md path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)
    chart_path = _draw_break_even_chart(project, results)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    content = _build_markdown(project, results, prediction, chart_path.name)
    md_path.write_text(content, encoding="utf-8")
    return str(md_path)
