"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import DAYS_PER_MONTH, perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _fmt_money(value: float) -> str:
    return f"{value:,.0f} CNY"


def _fmt_payback(value: float) -> str:
    return f"{value:.1f} months" if math.isfinite(value) else "Not paid back"


def _verdict(results: dict) -> str:
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    if net <= 0 or not math.isfinite(payback):
        return "Not feasible under current assumptions: the store does not reach payback."
    if payback <= 24:
        return "Feasible: payback within 24 months."
    if payback <= 36:
        return "Feasible with caution: payback within 36 months."
    return "Marginal: payback exceeds 36 months."


def save_break_even_chart(project: Project, results: dict) -> Path:
    """Draw revenue and total cost versus daily order volume, marking break-even and forecast."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"

    price = float(results["avg_item_price"])
    fixed = float(results["fixed_monthly_cost"])
    variable_per_order = float(results["variable_cost_per_order"])
    daily = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    finite_be = math.isfinite(break_even)

    x_max = max(daily, break_even if finite_be else 0.0, 10.0) * 2.0
    xs = [x_max * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + x * DAYS_PER_MONTH * variable_per_order for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, color="tab:blue", label="Revenue")
    ax.plot(xs, cost, color="tab:orange", label="Total cost")
    if finite_be:
        ax.axvline(break_even, linestyle="--", color="gray", label=f"Break-even {break_even:.1f} orders/day")
        ax.scatter([break_even], [break_even * DAYS_PER_MONTH * price], color="red", zorder=5)
    ax.axvline(daily, linestyle=":", color="green", label=f"Forecast {daily:.1f} orders/day")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Break-even analysis - {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _build_markdown(project: Project, r: dict, chart_name: str, sensitivity: list, suggestions: list) -> str:
    lines: list[str] = []
    add = lines.append
    total_share = sum(project.categories.values()) or 1.0

    add(f"# Store Feasibility Report: {project.name}")
    add("")
    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("|---|---|")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Coordinates (lon, lat) | {project.longitude:.5f}, {project.latitude:.5f} |")
    add(f"| List average item price | {project.avg_item_price:.2f} CNY |")
    add(f"| Platform subsidy rate | {project.platform_subsidy_rate:.1%} |")
    add(f"| Price elasticity | {project.price_elasticity:.2f} |")
    add(f"| Category influence factor | {project.category_influence_factor:.2f} |")
    add(f"| Initial investment | {_fmt_money(project.initial_investment)} |")
    add("")

    add("## 2. Category Composition")
    add("")
    add("| Category | Share |")
    add("|---|---|")
    for name, ratio in project.categories.items():
        add(f"| {name} | {ratio / total_share:.1%} |")
    add("")

    add("## 3. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("|---|---|")
    add(f"| Average daily orders | {r['predicted_daily_orders']:.1f} |")
    add(f"| Customer unit price (after subsidy) | {r['avg_item_price']:.2f} CNY |")
    add(f"| Monthly revenue | {_fmt_money(r['monthly_revenue'])} |")
    add(f"| Gross profit margin | {r['gross_profit_margin']:.1%} |")
    add(f"| Monthly net profit | {_fmt_money(r['net_profit'])} |")
    add(f"| Annual net profit | {_fmt_money(r['annual_net_profit'])} |")
    add(f"| Payback period | {_fmt_payback(r['payback_period_months'])} |")
    add("")

    add("## 4. Cost Structure")
    add("")
    add("| Cost item | Monthly amount (CNY) |")
    add("|---|---|")
    for key, value in r.get("monthly_cost_breakdown", {}).items():
        add(f"| {key.replace('_', ' ').capitalize()} | {value:,.0f} |")
    add("")
    add(f"- Fixed monthly cost: {_fmt_money(r['fixed_monthly_cost'])}")
    add(f"- Variable cost per order (base ratios): {r['variable_cost_per_order']:.2f} CNY")
    add(f"- Contribution per order: {r['contribution_per_order']:.2f} CNY "
        f"({r['contribution_margin_ratio']:.1%} of price)")
    add(f"- Active cost tier: {r['tier_name']}")
    add("")
    add("| Category | Share | Unit price (CNY) | Unit contribution (CNY) | Contribution margin |")
    add("|---|---|---|---|---|")
    for row in r.get("category_contribution", []):
        add(
            f"| {row['category']} | {row['share']:.1%} | {row['unit_price']:.2f} | "
            f"{row['unit_contribution']:.2f} | {row['contribution_margin']:.1%} |"
        )
    add("")

    add("## 5. Break-even Analysis")
    add("")
    be_daily = r["break_even_daily_orders"]
    be_text = f"{be_daily:.1f} orders/day" if math.isfinite(be_daily) else "Not reachable"
    add(f"- Break-even daily orders: {be_text}")
    add(f"- Forecast daily orders: {r['predicted_daily_orders']:.1f}")
    add(f"- Margin of safety: {r['safety_margin']:.1%}")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 6. Demand Fluctuation")
    add("")
    curve = r.get("fluctuation_curve", {})
    add("| Period | Average daily orders |")
    add("|---|---|")
    for key in ("weekday", "weekend", "holiday"):
        if key in curve:
            add(f"| {key.capitalize()} | {curve[key]:.1f} |")
    add("")

    add("## 7. Sensitivity Ranking")
    add("")
    add("Monthly net profit swing for a +/-10% change in each factor.")
    add("")
    add("| Rank | Factor | Net profit swing (CNY/month) |")
    add("|---|---|---|")
    for rank, (factor, swing) in enumerate(sensitivity, start=1):
        add(f"| {rank} | {factor} | {swing:,.0f} |")
    add("")

    add("## 8. Key Improvement Suggestions")
    add("")
    for index, text in enumerate(suggestions, start=1):
        add(f"{index}. {text}")
    add("")

    add("## 9. Feasibility Verdict")
    add("")
    add(_verdict(r))
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a Markdown feasibility report and the break-even chart. Returns the Markdown file path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = save_break_even_chart(project, results)
    markdown = _build_markdown(
        project,
        results,
        chart_path.name,
        list(results["sensitivity_analysis"]),
        list(results["suggestions"]),
    )
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
