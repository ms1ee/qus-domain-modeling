"""Feasibility report generation: Markdown report plus break-even chart."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    UNRECOVERABLE,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _payback_text(value: float) -> str:
    if value < 0:
        return "Not recoverable under current assumptions"
    return f"{value:.1f} months"


def _break_even_text(value: float) -> str:
    if value < 0:
        return "Not reachable (non-positive contribution)"
    return f"{value:.1f} orders/day"


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return lines


def _draw_break_even_chart(project: Project, results: dict[str, Any], path: Path) -> None:
    daily = float(results["predicted_daily_orders"])
    price = float(results["avg_item_price"])
    contribution = float(results["contribution_per_order"])
    fixed = float(results["monthly_fixed_costs"])
    break_even = float(results["break_even_daily_orders"])
    variable_per_order = price - contribution

    x_max = max(daily * 2.0, (break_even if break_even > 0 else daily) * 1.5, 10.0)
    steps = 100
    xs = [x_max * i / steps for i in range(steps + 1)]
    revenue = [x * price * DAYS_PER_MONTH for x in xs]
    cost = [fixed + x * variable_per_order * DAYS_PER_MONTH for x in xs]
    profit = [r - c for r, c in zip(revenue, cost)]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Revenue", color="tab:blue")
    ax.plot(xs, cost, label="Total cost", color="tab:orange")
    ax.plot(xs, profit, label="Net profit", color="tab:green", linestyle="--")

    for label, factor in (("Low (-30%)", 0.7), ("Base", 1.0), ("High (+30%)", 1.3)):
        x = daily * factor
        ax.scatter([x], [x * price * DAYS_PER_MONTH], zorder=5)
        ax.annotate(label, (x, x * price * DAYS_PER_MONTH), textcoords="offset points",
                    xytext=(5, 5), fontsize=8)

    if break_even > 0:
        ax.axvline(break_even, color="red", linestyle=":",
                   label=f"Break-even: {break_even:.1f} orders/day")
    ax.axhline(0.0, color="grey", linewidth=0.8)
    ax.set_title(f"Break-even Analysis: {project.name}")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _build_markdown(project: Project, r: dict[str, Any], chart_name: str) -> str:
    lines: list[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("## 1. Store Overview")
    add("")
    lines += _table(["Item", "Value"], [
        ["City", project.city],
        ["Region", project.area],
        ["Business circle type", project.business_circle_type],
        ["Coordinates (lon, lat)", f"{project.longitude:.4f}, {project.latitude:.4f}"],
    ])
    add("")

    add("## 2. Key Input Parameters")
    add("")
    categories_text = ", ".join(f"{k} {v:.0%}" for k, v in project.categories.items())
    lines += _table(["Parameter", "Value"], [
        ["Category composition", categories_text],
        ["List average item price (CNY)", f"{project.avg_item_price:,.2f}"],
        ["Daily customer exposure", f"{project.daily_customers:,.0f}"],
        ["Order conversion rate", f"{project.conversion_rate:.1%}"],
        ["Ingredient cost ratio", f"{project.ingredient_cost_ratio:.1%}"],
        ["Packaging cost ratio", f"{project.packaging_cost_ratio:.1%}"],
        ["Commission rate", f"{project.commission_rate:.1%}"],
        ["Platform fee rate", f"{project.platform_fee_rate:.1%}"],
        ["Monthly rent (CNY)", f"{project.monthly_rent:,.2f}"],
        ["Monthly labor cost (CNY)", f"{project.monthly_labor_cost:,.2f}"],
        ["Monthly marketing cost (CNY)", f"{project.monthly_marketing_cost:,.2f}"],
        ["Initial investment (CNY)", f"{project.initial_investment:,.2f}"],
        ["Platform subsidy rate", f"{project.platform_subsidy_rate:.1%}"],
        ["Price elasticity coefficient", f"{project.price_elasticity:.2f}"],
        ["Category influence factor", f"{project.category_influence_factor:.2f}"],
    ])
    add("")

    add("## 3. Key Performance Indicators")
    add("")
    lines += _table(["KPI", "Value"], [
        ["Average daily orders", f"{r['predicted_daily_orders']:.1f}"],
        ["Customer unit price (CNY)", f"{r['avg_item_price']:.2f}"],
        ["Gross profit margin", f"{r['gross_profit_margin']:.1f}%"],
        ["Net profit (CNY/month)", f"{r['net_profit']:,.2f}"],
        ["Payback period", _payback_text(float(r["payback_period_months"]))],
        ["Break-even volume", _break_even_text(float(r["break_even_daily_orders"]))],
    ])
    add("")

    add("## 4. Cost Structure")
    add("")
    add("### Fixed costs (CNY/month)")
    add("")
    lines += _table(["Item", "Amount"], [
        ["Rent", f"{r['monthly_rent']:,.2f}"],
        ["Labor", f"{r['monthly_labor_cost']:,.2f}"],
        ["Marketing", f"{r['monthly_marketing_cost']:,.2f}"],
        ["Equipment depreciation", f"{r['monthly_depreciation']:,.2f}"],
        ["**Total fixed**", f"**{r['monthly_fixed_costs']:,.2f}**"],
    ])
    add("")
    add("### Variable costs (CNY/month)")
    add("")
    lines += _table(["Item", "Amount"], [
        ["Ingredients", f"{r['monthly_ingredient_cost']:,.2f}"],
        ["Packaging", f"{r['monthly_packaging_cost']:,.2f}"],
        ["Commission", f"{r['monthly_commission']:,.2f}"],
        ["Platform fee", f"{r['monthly_platform_fee']:,.2f}"],
        ["**Total variable**", f"**{r['monthly_variable_costs']:,.2f}**"],
    ])
    add("")
    add(f"Ingredient tier multiplier: {r['ingredient_tier_multiplier']:.2f}; "
        f"platform fee tier multiplier: {r['platform_fee_tier_multiplier']:.2f}.")
    add("")
    add("### Category contribution")
    add("")
    cat_rows = [
        [name, f"{info['share']:.1%}", f"{info['unit_contribution']:.2f}"]
        for name, info in r.get("category_contribution", {}).items()
    ]
    lines += _table(["Category", "Share", "Unit contribution (CNY)"], cat_rows or [["-", "-", "-"]])
    add("")

    add("## 5. Break-even Analysis")
    add("")
    add(f"Contribution per order: {r['contribution_per_order']:.2f} CNY "
        f"({r['contribution_margin_pct']:.1f}% of unit price).")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 6. Sensitivity Analysis")
    add("")
    sens = r.get("sensitivity_analysis", [])
    lines += _table(["Rank", "Factor", "Net profit impact (+10% factor change)"], [
        [str(i), name, f"{value:+.2f}%"] for i, (name, value) in enumerate(sens, start=1)
    ] or [["-", "-", "-"]])
    add("")
    if sens:
        top = sens[:3]
        add("Key factors affecting profitability: " + ", ".join(
            f"{name} ({value:+.2f}%)" for name, value in top) + ".")
        add("")

    add("## 7. Optimization Suggestions")
    add("")
    for idx, text in enumerate(r.get("suggestions", []), start=1):
        add(f"{idx}. {text}")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the Markdown feasibility report and break-even chart; return the report path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_name = f"{project.name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    _draw_break_even_chart(project, results, chart_path)

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(_build_markdown(project, results, chart_name), encoding="utf-8")
    return str(md_path)
