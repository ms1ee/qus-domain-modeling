"""Markdown feasibility reports and break-even charts."""
from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

REQUIRED_BREAK_EVEN_KEYS = (
    "avg_item_price", "predicted_daily_orders", "variable_cost_ratio",
    "fixed_daily_cost", "delivery_subsidy_per_order",
)


def _complete_analysis(project: Project, analysis_results: dict) -> dict:
    analysis = dict(analysis_results)
    if any(k not in analysis for k in REQUIRED_BREAK_EVEN_KEYS):
        fresh = analyze_costs_and_profits(project, {
            "predicted_daily_orders": analysis.get("predicted_daily_orders", 0.0),
            "subsidy_adjusted_price": analysis.get("avg_item_price", project.avg_item_price),
        })
        for key, value in fresh.items():
            analysis.setdefault(key, value)
    if "sensitivity_analysis" not in analysis or "suggestions" not in analysis:
        analysis.update(perform_sensitivity_analysis(project, analysis))
    return analysis


def _draw_break_even_chart(project: Project, analysis: dict, path: Path) -> None:
    price = float(analysis["avg_item_price"])
    orders = float(analysis["predicted_daily_orders"])
    variable_ratio = float(analysis["variable_cost_ratio"])
    fixed_daily = float(analysis["fixed_daily_cost"])
    subsidy = float(analysis["delivery_subsidy_per_order"])

    scenarios = [(0.9, "price -10%"), (1.0, "base price"), (1.1, "price +10%")]
    break_evens = []
    for mult, _ in scenarios:
        p = price * mult
        cpo = p * (1.0 - variable_ratio) + subsidy
        if cpo > 0:
            break_evens.append((mult, fixed_daily / cpo))

    limit_candidates = [max(orders * 2.0, 100.0)]
    limit_candidates += [be * 1.5 for _, be in break_evens if math.isfinite(be)]
    x_max = max(limit_candidates)
    x = np.linspace(0, x_max, 200)

    fig, ax = plt.subplots(figsize=(8, 5))
    for mult, label in scenarios:
        p = price * mult
        revenue = x * (p + subsidy)
        ax.plot(x, revenue, label=f"Revenue ({label})")
    base_cost = fixed_daily + x * variable_ratio * price
    ax.plot(x, base_cost, "k--", label="Total cost (base price)")
    for mult, be in break_evens:
        p = price * mult
        cost_at_be = fixed_daily + be * variable_ratio * p
        ax.scatter([be], [cost_at_be], zorder=5)
        ax.annotate(f"BE {be:.1f}", (be, cost_at_be), textcoords="offset points", xytext=(5, 8))
    if orders > 0:
        ax.axvline(orders, linestyle=":", color="gray", label=f"Predicted orders ({orders:.1f}/day)")
    ax.set_title(f"Break-even Analysis: {project.name}")
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Daily amount (CNY)")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _fmt_payback(value: float) -> str:
    return "Not paid back under current assumptions" if not math.isfinite(value) else f"{value:.1f} months"


def _fmt_number(value: float, suffix: str = "") -> str:
    return "N/A (never breaks even)" if not math.isfinite(value) else f"{value:,.2f}{suffix}"


def _build_markdown(project: Project, analysis: dict, chart_name: str) -> str:
    lines = [
        f"# Store Feasibility Report: {project.name}",
        "",
        "## 1. Store Overview",
        "",
        "| Item | Value |",
        "|---|---|",
        f"| City | {project.city} |",
        f"| Region | {project.area} |",
        f"| Business circle type | {project.business_circle_type} |",
        f"| Coordinates (lon, lat) | {project.longitude}, {project.latitude} |",
        f"| Initial investment (CNY) | {project.initial_investment:,.2f} |",
        "",
        "## 2. Key Performance Indicators",
        "",
        "| Indicator | Value |",
        "|---|---|",
        f"| Average daily orders | {analysis['predicted_daily_orders']:.2f} |",
        f"| Customer unit price (CNY, after subsidy) | {analysis['avg_item_price']:.2f} |",
        f"| Gross profit margin | {analysis['gross_profit_margin']:.2f}% |",
        f"| Net profit (monthly, CNY) | {analysis['net_profit']:,.2f} |",
        f"| Payback period | {_fmt_payback(analysis['payback_period_months'])} |",
        f"| Daily revenue (CNY) | {analysis.get('daily_revenue', 0.0):,.2f} |",
        "",
        "## 3. Cost Structure",
        "",
        "| Item | Value |",
        "|---|---|",
    ]
    structure = analysis.get("cost_structure", {})
    for key, value in structure.items():
        label = key.replace("_", " ").capitalize()
        lines.append(f"| {label} | {value:,.2f} |")
    lines += [
        f"| Variable cost per order (CNY) | {analysis.get('variable_cost_per_order', 0.0):,.2f} |",
        f"| Variable cost ratio | {analysis.get('variable_cost_ratio', 0.0) * 100:.2f}% |",
        f"| Contribution per order (CNY) | {analysis.get('contribution_per_order', 0.0):,.2f} |",
        f"| Ingredient bulk discount applied | {analysis.get('ingredient_discount_rate', 0.0) * 100:.1f}% |",
        f"| Delivery subsidy per order (CNY) | {analysis.get('delivery_subsidy_per_order', 0.0):,.2f} |",
        "",
        "### Category contribution (CNY per order, mix-weighted)",
        "",
        "| Category | Contribution |",
        "|---|---|",
    ]
    for cat, value in analysis.get("category_contribution", {}).items():
        lines.append(f"| {cat} | {value:,.2f} |")

    lines += [
        "",
        "## 4. Break-even Analysis",
        "",
        f"- Break-even daily orders: {_fmt_number(analysis.get('break_even_daily_orders', math.inf))}",
        f"- Fixed daily cost (CNY): {analysis.get('fixed_daily_cost', 0.0):,.2f}",
        "",
        f"![Break-even chart]({chart_name})",
        "",
        "## 5. Sensitivity Ranking",
        "",
        "Impact of a 10% change in each factor on monthly net profit (percent change).",
        "",
        "| Rank | Factor | Impact on net profit (%) |",
        "|---|---|---|",
    ]
    for rank, (name, value) in enumerate(analysis.get("sensitivity_analysis", []), start=1):
        lines.append(f"| {rank} | {name} | {value:+.2f} |")

    lines += ["", "## 6. Suggestions", ""]
    for suggestion in analysis.get("suggestions", []):
        lines.append(f"- {suggestion}")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart; return the report path."""
    analysis = _complete_analysis(project, analysis_results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _draw_break_even_chart(project, analysis, chart_path)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(_build_markdown(project, analysis, chart_path.name), encoding="utf-8")
    return str(report_path)
