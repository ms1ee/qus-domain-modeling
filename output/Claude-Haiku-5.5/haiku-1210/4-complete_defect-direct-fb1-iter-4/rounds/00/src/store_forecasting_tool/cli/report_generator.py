"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    BREAK_EVEN_CAP,
    build_break_even_scenarios,
    perform_sensitivity_analysis,
)
from ..core.project_models import (  # noqa: E402
    DAYS_PER_MONTH,
    Project,
    normalize_categories,
)

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _save_break_even_chart(analysis: dict[str, Any], path: Path) -> None:
    price = float(analysis["customer_unit_price"])
    unit_variable = float(analysis["unit_variable_cost"])
    fixed = float(analysis["monthly_fixed_cost"])
    predicted = float(analysis["predicted_daily_orders"])
    break_even = float(analysis["break_even_daily_orders"])

    max_orders = max(predicted * 1.6, 1.0)
    if break_even < BREAK_EVEN_CAP:
        max_orders = max(max_orders, break_even * 1.2)
    xs = [max_orders * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + x * DAYS_PER_MONTH * unit_variable for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, cost, label="Monthly total cost", color="tab:orange")
    if break_even < BREAK_EVEN_CAP:
        ax.axvline(break_even, linestyle="--", color="gray",
                   label=f"Break-even ({break_even:.1f} orders/day)")
    ax.scatter([predicted], [predicted * DAYS_PER_MONTH * price], color="red", zorder=5,
               label=f"Predicted ({predicted:.1f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title("Break-even analysis")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _payback_text(analysis: dict[str, Any]) -> str:
    if analysis["never_pays_back"]:
        return "Never (under current assumptions)"
    return f"{float(analysis['payback_period_months']):.1f} months"


def _render(project: Project, a: dict[str, Any], chart_name: str) -> str:
    out: list[str] = []
    add = out.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("## 1. Store Profile")
    add("")
    shares = normalize_categories(project.categories)
    category_text = ", ".join(f"{k}: {v:.1%}" for k, v in shares.items()) or "n/a"
    out.extend(_table(["Item", "Value"], [
        ["City", project.city],
        ["Region", project.area],
        ["Business district type", project.business_circle_type],
        ["Longitude", f"{project.longitude:.6f}"],
        ["Latitude", f"{project.latitude:.6f}"],
        ["Category composition", category_text],
        ["Initial investment", f"{project.initial_investment:,.2f}"],
    ]))
    add("")

    add("## 2. Key Input Parameters")
    add("")
    out.extend(_table(["Parameter", "Value"], [
        ["Average item price (list)", f"{project.avg_item_price:,.2f}"],
        ["Daily customers (exposure base)", f"{project.daily_customers:,.1f}"],
        ["Conversion rate (in-store)", f"{project.conversion_rate:.1%}"],
        ["Ingredient cost ratio", f"{project.ingredient_cost_ratio:.1%}"],
        ["Packaging cost ratio", f"{project.packaging_cost_ratio:.1%}"],
        ["Commission rate", f"{project.commission_rate:.1%}"],
        ["Platform fee rate", f"{project.platform_fee_rate:.1%}"],
        ["Monthly rent", f"{project.monthly_rent:,.2f}"],
        ["Monthly labor cost", f"{project.monthly_labor_cost:,.2f}"],
        ["Monthly marketing cost", f"{project.monthly_marketing_cost:,.2f}"],
        ["Platform subsidy rate", f"{project.platform_subsidy_rate:.1%}"],
        ["Price elasticity coefficient", f"{project.price_elasticity:.2f}"],
        ["Category influence factor", f"{project.category_influence:.2f}"],
    ]))
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    add("Conversion chain: exposure -> in-store conversion -> order conversion.")
    add("")
    out.extend(_table(["Stage", "Value"], [
        ["Exposure (daily customers x location factor)", f"{a['exposure']:,.2f}"],
        ["Location factor", f"{a['location_factor']:.2f}"],
        ["Category match factor", f"{a['category_match_factor']:.3f}"],
        ["In-store conversion", f"{a['in_store_conversion']:.2%}"],
        ["Demand uplift from subsidy", f"{a['demand_uplift']:.3f}"],
        ["Order conversion", f"{a['order_conversion']:.2%}"],
        ["Customer unit price (after subsidy)", f"{a['customer_unit_price']:,.2f}"],
        ["Predicted average daily orders", f"{a['predicted_daily_orders']:,.1f}"],
    ]))
    add("")
    add("### Time-period order fluctuation (STL-based)")
    add("")
    out.extend(_table(["Period", "Factor", "Orders per day"], [
        ["Weekday", f"{a['time_curve_factors']['weekday']:.3f}", f"{a['weekday_orders']:,.1f}"],
        ["Weekend", f"{a['time_curve_factors']['weekend']:.3f}", f"{a['weekend_orders']:,.1f}"],
        ["Holiday", f"{a['time_curve_factors']['holiday']:.3f}", f"{a['holiday_orders']:,.1f}"],
    ]))
    add("")
    weekly = a.get("weekly_seasonal_index", [])
    if weekly:
        days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        out.extend(_table(["Day of week", "Seasonal index"],
                          [[days[i], f"{weekly[i]:.4f}"] for i in range(min(7, len(weekly)))]))
        add("")

    add("## 4. Key Performance Indicators")
    add("")
    out.extend(_table(["KPI", "Value"], [
        ["Average daily orders", f"{a['predicted_daily_orders']:,.1f}"],
        ["Customer unit price", f"{a['customer_unit_price']:,.2f}"],
        ["Gross profit margin", f"{a['gross_profit_margin']:.1%}"],
        ["Monthly net profit", f"{a['net_profit']:,.2f}"],
        ["Payback period", _payback_text(a)],
        ["Break-even daily orders", f"{a['break_even_daily_orders']:,.1f}"],
    ]))
    add("")

    add("## 5. Cost Structure")
    add("")
    out.extend(_table(["Cost item", "Type", "Monthly amount"], [
        ["Ingredients", "Variable", f"{a['monthly_ingredient_cost']:,.2f}"],
        ["Packaging", "Variable", f"{a['monthly_packaging_cost']:,.2f}"],
        ["Commission", "Variable", f"{a['monthly_commission']:,.2f}"],
        ["Platform fee", "Variable", f"{a['monthly_platform_fee']:,.2f}"],
        ["Rent", "Fixed", f"{a['monthly_rent']:,.2f}"],
        ["Core personnel salaries", "Fixed", f"{a['monthly_labor_cost']:,.2f}"],
        ["Promotional expenses", "Fixed", f"{a['monthly_marketing_cost']:,.2f}"],
        ["Equipment depreciation", "Fixed", f"{a['monthly_depreciation']:,.2f}"],
        ["Total variable cost", "Variable", f"{a['monthly_variable_cost']:,.2f}"],
        ["Total fixed cost", "Fixed", f"{a['monthly_fixed_cost']:,.2f}"],
    ]))
    add("")
    if a.get("tier_adjustments"):
        add("Tiered cost adjustments applied:")
        add("")
        for note in a["tier_adjustments"]:
            add(f"- {note}")
        add("")

    add("## 6. Contribution Margin by Category")
    add("")
    contributions = a.get("category_contribution", {})
    if contributions:
        out.extend(_table(["Category", "Share", "Unit price", "Unit contribution"], [
            [name, f"{info['share']:.1%}", f"{info['unit_price']:,.2f}",
             f"{info['unit_contribution']:,.2f}"]
            for name, info in contributions.items()
        ]))
    else:
        add("No category data available.")
    add("")
    add(f"Contribution per order (blended): {a['contribution_per_order']:,.2f} "
        f"({a['contribution_margin_ratio']:.1%} of unit price).")
    add("")

    add("## 7. Break-even Analysis")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")
    out.extend(_table(["Scenario", "Daily orders", "Monthly revenue", "Monthly total cost",
                       "Monthly net profit"],
                      [[r["scenario"], f"{r['daily_orders']:,.1f}", f"{r['monthly_revenue']:,.2f}",
                        f"{r['monthly_total_cost']:,.2f}", f"{r['monthly_net_profit']:,.2f}"]
                       for r in build_break_even_scenarios(a)]))
    add("")

    add("## 8. Sensitivity Ranking")
    add("")
    add("Change in monthly net profit caused by a +10% change in each factor, ranked by impact.")
    add("")
    sensitivity = a.get("sensitivity_analysis", [])
    out.extend(_table(["Rank", "Factor", "Impact on monthly net profit"],
                      [[i + 1, factor, f"{delta:+,.2f}"]
                       for i, (factor, delta) in enumerate(sensitivity)]))
    add("")

    add("## 9. Suggestions")
    add("")
    for suggestion in a.get("suggestions", []):
        add(f"- {suggestion}")
    add("")

    add("## 10. Methodology Notes")
    add("")
    add("- Order forecast: exposure x in-store conversion x order conversion; subsidy effect via price elasticity.")
    add("- Time fluctuations: synthetic daily history decomposed with an STL-style algorithm (trend, seasonal, residual).")
    add("- Monthly figures assume 30 operating days; depreciation spreads initial investment over 36 months.")
    add("- A payback value of 999 months indicates the store never pays back under current assumptions.")
    add("")
    return "\n".join(out)


def generate_md_report(project: Project, analysis_results: dict[str, Any]) -> str:
    """Write the feasibility report (Markdown) and break-even chart; return the .md path."""
    analysis = dict(analysis_results)
    if "sensitivity_analysis" not in analysis or "suggestions" not in analysis:
        analysis.update(perform_sensitivity_analysis(project, analysis))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _save_break_even_chart(analysis, chart_path)

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    content = _render(project, analysis, chart_path.name)
    report_path.write_text(content, encoding="utf-8")
    return str(report_path)
