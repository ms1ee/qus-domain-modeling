"""Markdown feasibility reports and break-even charts."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    NEVER_PAYS_BACK_MONTHS,
    UNREACHABLE_BREAK_EVEN_DAILY_ORDERS,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _draw_break_even_chart(project: Project, analysis: Dict[str, Any]) -> Path:
    daily = float(analysis["predicted_daily_orders"])
    price = float(analysis["avg_item_price"])
    fixed = float(analysis["fixed_costs_monthly"])
    variable = float(analysis["variable_cost_per_order"])
    break_even = float(analysis["break_even_daily_orders"])

    x_max = max(daily * 2.0, 10.0)
    if 0 < break_even < UNREACHABLE_BREAK_EVEN_DAILY_ORDERS:
        x_max = max(x_max, break_even * 1.3)

    xs = [x_max * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + x * DAYS_PER_MONTH * variable for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, cost, label="Monthly total cost", color="tab:red")
    if 0 < break_even < UNREACHABLE_BREAK_EVEN_DAILY_ORDERS:
        ax.scatter([break_even], [break_even * DAYS_PER_MONTH * price],
                   color="black", zorder=5, label=f"Break-even ({break_even:.0f} orders/day)")
    ax.scatter([daily], [daily * DAYS_PER_MONTH * price],
               color="green", zorder=5, label=f"Forecast ({daily:.0f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _payback_text(payback: float) -> str:
    if payback >= NEVER_PAYS_BACK_MONTHS:
        return "Not recovered within the model horizon"
    return f"{payback:.1f} months"


def _break_even_text(value: float) -> str:
    if value >= UNREACHABLE_BREAK_EVEN_DAILY_ORDERS:
        return "Unreachable (non-positive unit contribution)"
    return f"{value:.1f}"


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a Markdown feasibility report and break-even chart.

    Returns the path of the written .md file as a string.
    """
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    chart_path = _draw_break_even_chart(project, results)
    chart_name = chart_path.name

    lines: List[str] = []
    lines.append(f"# Feasibility Report: {project.name}")
    lines.append("")
    lines.append("## 1. Store Profile")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("|---|---|")
    lines.append(f"| City | {project.city} |")
    lines.append(f"| Region | {project.area} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Coordinates (lon, lat) | {project.longitude:.5f}, {project.latitude:.5f} |")
    lines.append(f"| List average item price (CNY) | {_money(project.avg_item_price)} |")
    lines.append(f"| Initial investment (CNY) | {_money(project.initial_investment)} |")
    lines.append("")
    lines.append("### Category composition")
    lines.append("")
    lines.append("| Category | Share |")
    lines.append("|---|---|")
    for name, share in project.categories.items():
        lines.append(f"| {name} | {_pct(share)} |")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value |")
    lines.append("|---|---|")
    lines.append(f"| Average daily orders | {results['predicted_daily_orders']:.1f} |")
    lines.append(f"| Customer unit price (CNY) | {_money(results['avg_item_price'])} |")
    lines.append(f"| Gross profit margin | {_pct(results['gross_profit_margin'])} |")
    lines.append(f"| Monthly net profit (CNY) | {_money(results['net_profit'])} |")
    lines.append(f"| Net margin | {_pct(results['net_margin'])} |")
    lines.append(f"| Payback period | {_payback_text(results['payback_period_months'])} |")
    lines.append(f"| Monthly revenue (CNY) | {_money(results['monthly_revenue'])} |")
    lines.append(f"| Contribution margin per order (CNY) | {_money(results['contribution_margin_per_order'])} |")
    lines.append("")

    lines.append("## 3. Cost Structure (monthly, CNY)")
    lines.append("")
    lines.append("| Cost item | Type | Amount |")
    lines.append("|---|---|---|")
    cost_types = {
        "ingredient": "Variable", "packaging": "Variable",
        "commission": "Variable", "platform_fee": "Variable",
        "rent": "Fixed", "labor": "Fixed", "marketing": "Fixed", "depreciation": "Fixed",
    }
    for item, amount in results["cost_breakdown"].items():
        lines.append(f"| {item.replace('_', ' ').capitalize()} | {cost_types.get(item, '-')} | {_money(amount)} |")
    lines.append("")
    lines.append(f"- Ingredient tier discount applied: {_pct(results['ingredient_tier_discount'])}")
    lines.append(f"- Platform fee relief applied: {results['platform_fee_relief'] * 100:.1f} points")
    lines.append("")

    lines.append("## 4. Contribution by Category")
    lines.append("")
    lines.append("| Category | Share | Unit price (CNY) | Unit contribution (CNY) | Contribution margin |")
    lines.append("|---|---|---|---|---|")
    for name, info in results["category_contribution"].items():
        lines.append(
            f"| {name} | {_pct(info['share'])} | {info['unit_price']:.2f} | "
            f"{info['unit_contribution']:.2f} | {_pct(info['contribution_margin_ratio'])} |"
        )
    lines.append("")

    curves = results.get("fluctuation_curves") or {}
    if curves:
        lines.append("## 5. Order Volume Fluctuation")
        lines.append("")
        lines.append("| Day type | Index | Daily orders |")
        lines.append("|---|---|---|")
        for key in ("weekday", "weekend", "holiday"):
            if key in curves:
                lines.append(f"| {key.capitalize()} | {curves[key]['index']:.3f} | "
                             f"{curves[key]['daily_orders']:.1f} |")
        lines.append("")

    lines.append("## 6. Break-even Analysis")
    lines.append("")
    lines.append(f"- Fixed costs (monthly): {_money(results['fixed_costs_monthly'])} CNY")
    lines.append(f"- Variable cost per order: {_money(results['variable_cost_per_order'])} CNY")
    lines.append(f"- Break-even daily orders: {_break_even_text(results['break_even_daily_orders'])}")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")

    lines.append("## 7. Sensitivity Ranking")
    lines.append("")
    lines.append("Impact of a +10% change in each factor on monthly net profit.")
    lines.append("")
    lines.append("| Rank | Factor | Net profit impact |")
    lines.append("|---|---|---|")
    impacts = results["sensitivity_analysis"]
    for rank, (factor, value) in enumerate(impacts, start=1):
        lines.append(f"| {rank} | {factor} | {value:+.2f}% |")
    lines.append("")
    top = [factor for factor, _ in impacts[:3]]
    lines.append("Key factors affecting profitability: " + ", ".join(top) + ".")
    lines.append("")

    lines.append("## 8. Optimisation Suggestions")
    lines.append("")
    for index, text in enumerate(results["suggestions"], start=1):
        lines.append(f"{index}. {text}")
    lines.append("")

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return str(md_path)
