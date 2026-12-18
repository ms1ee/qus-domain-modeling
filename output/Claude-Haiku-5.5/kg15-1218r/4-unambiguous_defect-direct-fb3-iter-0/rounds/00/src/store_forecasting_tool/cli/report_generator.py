"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from pathlib import Path
from typing import Dict

from ..analysis.cost_analyzer import (
    DAYS_PER_MONTH,
    NO_BREAK_EVEN_SENTINEL,
    NO_PAYBACK_SENTINEL,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _build_break_even_chart(project: Project, results: Dict, chart_path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    orders = float(results["predicted_daily_orders"])
    price = float(results["avg_item_price"])
    var_ratio = float(results["variable_cost_ratio"])
    fixed = float(results["monthly_fixed_costs"])
    break_even = float(results["break_even_daily_orders"])

    x_max = orders * 2.0 if orders > 0 else 100.0
    if break_even < NO_BREAK_EVEN_SENTINEL and break_even * 1.5 > x_max:
        x_max = break_even * 1.5
    xs = [x_max * i / 100.0 for i in range(101)]
    revenue = [x * price * DAYS_PER_MONTH for x in xs]
    total_cost = [fixed + var_ratio * r for r in revenue]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue")
    ax.plot(xs, total_cost, label="Monthly total cost")
    if break_even < NO_BREAK_EVEN_SENTINEL:
        ax.scatter([break_even], [break_even * price * DAYS_PER_MONTH], color="red",
                   zorder=5, label=f"Break-even ({break_even:.0f} orders/day)")
    ax.axvline(orders, linestyle="--", color="gray", label=f"Predicted ({orders:.0f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)


def _payback_text(months: float) -> str:
    if months >= NO_PAYBACK_SENTINEL:
        return "Not recovered within the modelled horizon"
    return f"{months:.1f} months"


def _break_even_text(value: float) -> str:
    if value >= NO_BREAK_EVEN_SENTINEL:
        return "Not reachable (contribution per order is not positive)"
    return f"{value:.1f} orders/day"


def _build_markdown(project: Project, r: Dict, chart_name: str) -> str:
    lines = []
    lines.append(f"# Store Feasibility Report: {project.name}")
    lines.append("")
    lines.append("## 1. Store Overview")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("|---|---|")
    lines.append(f"| City | {project.city} |")
    lines.append(f"| Area (region) | {project.area} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Coordinates (lon, lat) | {project.longitude}, {project.latitude} |")
    lines.append("")
    lines.append("### Category composition")
    lines.append("")
    lines.append("| Category | Ratio |")
    lines.append("|---|---|")
    for cat, ratio in project.categories.items():
        lines.append(f"| {cat} | {ratio:.1%} |")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value |")
    lines.append("|---|---|")
    lines.append(f"| Average daily orders | {r['predicted_daily_orders']:.1f} |")
    lines.append(f"| Customer unit price (after subsidy) | {_money(r['avg_item_price'])} |")
    lines.append(f"| Gross profit margin | {r['gross_profit_margin']:.1%} |")
    lines.append(f"| Monthly net profit | {_money(r['net_profit'])} |")
    lines.append(f"| Payback period | {_payback_text(r['payback_period_months'])} |")
    lines.append(f"| Break-even daily orders | {_break_even_text(r['break_even_daily_orders'])} |")
    lines.append("")

    lines.append("## 3. Order Volume Fluctuation")
    lines.append("")
    lines.append(f"- Weekday average orders: {r.get('weekday_orders', 0.0):.1f}")
    lines.append(f"- Weekend average orders: {r.get('weekend_orders', 0.0):.1f}")
    lines.append(f"- Holiday average orders: {r.get('holiday_orders', 0.0):.1f}")
    lines.append("")
    curve = r.get("fluctuation_curve", {})
    if curve:
        lines.append("| Day | Forecast orders |")
        lines.append("|---|---|")
        for day, value in curve.items():
            lines.append(f"| {day} | {value:.1f} |")
        lines.append("")

    lines.append("## 4. Cost Structure (monthly)")
    lines.append("")
    lines.append("| Item | Amount | Share of revenue |")
    lines.append("|---|---|---|")
    revenue = r["monthly_revenue"]
    lines.append(f"| Revenue | {_money(revenue)} | 100.0% |")
    for key, value in r["cost_breakdown"].items():
        share = value / revenue if revenue > 0 else 0.0
        lines.append(f"| {key.replace('_', ' ').capitalize()} | {_money(value)} | {share:.1%} |")
    lines.append("")
    lines.append(f"- Variable cost ratio: {r['variable_cost_ratio']:.1%}")
    lines.append(f"- Contribution per order: {_money(r['contribution_per_order'])}")
    lines.append(f"- Contribution margin ratio: {r['contribution_margin_ratio']:.1%}")
    lines.append("")

    lines.append("## 5. Break-even Analysis")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")
    lines.append("| Daily orders | Monthly revenue | Monthly total cost | Monthly net profit |")
    lines.append("|---|---|---|---|")
    for sc in r.get("break_even_scenarios", []):
        lines.append(f"| {sc['daily_orders']:.1f} | {_money(sc['revenue'])} | "
                     f"{_money(sc['total_cost'])} | {_money(sc['net_profit'])} |")
    lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    lines.append("Relative change in monthly net profit for a +10% change in each factor.")
    lines.append("")
    lines.append("| Rank | Factor | Net profit change |")
    lines.append("|---|---|---|")
    for idx, (name, change) in enumerate(r.get("sensitivity_analysis", []), start=1):
        lines.append(f"| {idx} | {name} | {change:+.2%} |")
    lines.append("")

    lines.append("## 7. Key Factors and Suggestions")
    lines.append("")
    for text in r.get("suggestions", []):
        lines.append(f"- {text}")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and the break-even chart.

    Returns the path of the written .md file as a string.
    """
    results = dict(analysis_results)
    if "suggestions" not in results or "sensitivity_analysis" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _build_break_even_chart(project, results, chart_path)

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    text = _build_markdown(project, results, chart_path.name)
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return str(md_path)
