"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
DAYS_PER_MONTH = 30


def _save_break_even_chart(project: Project, results: Dict[str, Any]) -> Path:
    import matplotlib.pyplot as plt

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"

    price = float(results["avg_item_price"])
    ratio = float(results["variable_cost_ratio"])
    fixed = float(results["total_fixed_costs"])
    base_orders = float(results["predicted_daily_orders"])
    break_even_orders = float(results["break_even_daily_orders"])

    upper = max(base_orders * 2.0, 10.0)
    if math.isfinite(break_even_orders):
        upper = max(upper, break_even_orders * 1.5)
    xs = [upper * i / 99.0 for i in range(100)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + ratio * rv for rv in revenue]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax1.plot(xs, cost, label="Total cost", color="tab:red")
    if math.isfinite(break_even_orders):
        ax1.axvline(
            break_even_orders,
            color="gray",
            linestyle="--",
            label=f"Break-even {break_even_orders:.0f} orders/day",
        )
    ax1.scatter(
        [base_orders],
        [base_orders * DAYS_PER_MONTH * price],
        color="green",
        zorder=5,
        label="Forecast",
    )
    ax1.set_xlabel("Average daily orders")
    ax1.set_ylabel("Monthly amount")
    ax1.set_title("Break-even analysis")
    ax1.legend()
    ax1.grid(alpha=0.3)

    scenarios = (0.6, 0.8, 1.0, 1.2, 1.4)
    labels = [f"{int(s * 100)}%" for s in scenarios]
    nets = [base_orders * s * DAYS_PER_MONTH * price * (1.0 - ratio) - fixed for s in scenarios]
    colors = ["tab:red" if value < 0 else "tab:green" for value in nets]
    ax2.bar(labels, nets, color=colors)
    ax2.axhline(0, color="black", linewidth=0.8)
    ax2.set_xlabel("Order volume scenario (share of forecast)")
    ax2.set_ylabel("Monthly net profit")
    ax2.set_title("Net profit under order volume scenarios")
    ax2.grid(axis="y", alpha=0.3)

    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _months(value: float) -> str:
    if math.isinf(value):
        return "No payback under current assumptions"
    return f"{value:.1f} months"


def _days(value: float) -> str:
    if math.isinf(value):
        return "Not reachable (non-positive contribution)"
    return f"{value:.1f} orders/day"


def _table(headers: List[str], rows: List[List[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")
    return lines


def _build_markdown(project: Project, results: Dict[str, Any], chart_name: str) -> List[str]:
    forecast = results["forecast"]
    revenue = float(results["monthly_revenue"])
    lines: List[str] = [
        f"# Store Feasibility Report: {project.name}",
        "",
        f"Generated: {datetime.now():%Y-%m-%d %H:%M}",
        "",
        "## 1. Basic Information",
        "",
    ]
    lines += _table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Coordinates (longitude, latitude)", f"{project.longitude:.6f}, {project.latitude:.6f}"],
        ],
    )

    lines += ["## 2. Key Performance Indicators", ""]
    lines += _table(
        ["Indicator", "Value"],
        [
            ["Average daily orders", f"{results['predicted_daily_orders']:.1f}"],
            ["Customer unit price (after subsidy)", _money(results["avg_item_price"])],
            ["Monthly revenue", _money(revenue)],
            ["Gross profit margin", f"{results['gross_profit_margin']:.1%}"],
            ["Monthly net profit", _money(results["net_profit"])],
            ["Payback period", _months(float(results["payback_period_months"]))],
        ],
    )

    lines += ["## 3. Order Volume Forecast", ""]
    lines += _table(
        ["Stage", "Value"],
        [
            ["Exposure (location-adjusted customers/day)", f"{forecast['exposure']:.1f}"],
            ["Location factor", f"{forecast['location_factor']:.2f}"],
            ["Category match score", f"{forecast['category_match']:.3f}"],
            ["In-store conversion rate", f"{forecast['in_store_conversion']:.1%}"],
            ["Order conversion rate", f"{forecast['order_conversion']:.1%}"],
            ["Subsidy rate / price elasticity", f"{forecast['subsidy_rate']:.1%} / {forecast['price_elasticity']:.2f}"],
            ["Category influence factor", f"{forecast['category_influence_factor']:.2f}"],
            ["Weekday daily orders", f"{forecast['daily_orders_by_period']['weekday']:.1f}"],
            ["Weekend daily orders", f"{forecast['daily_orders_by_period']['weekend']:.1f}"],
            ["Holiday daily orders", f"{forecast['daily_orders_by_period']['holiday']:.1f}"],
        ],
    )

    lines += ["## 4. Cost Structure", ""]
    fixed = results["fixed_costs"]
    lines += _table(
        ["Cost item", "Type", "Monthly amount", "Share of revenue"],
        [
            ["Ingredients", "Variable", _money(results["ingredient_cost"]), f"{_share(results['ingredient_cost'], revenue)}"],
            ["Packaging", "Variable", _money(results["packaging_cost"]), f"{_share(results['packaging_cost'], revenue)}"],
            ["Commission", "Variable", _money(results["commission_cost"]), f"{_share(results['commission_cost'], revenue)}"],
            ["Platform fees", "Variable", _money(results["platform_fee_cost"]), f"{_share(results['platform_fee_cost'], revenue)}"],
            ["Rent", "Fixed", _money(fixed["rent"]), _share(fixed["rent"], revenue)],
            ["Core labor", "Fixed", _money(fixed["core_labor"]), _share(fixed["core_labor"], revenue)],
            ["Marketing", "Fixed", _money(fixed["marketing"]), _share(fixed["marketing"], revenue)],
            ["Equipment depreciation", "Fixed", _money(fixed["equipment_depreciation"]), _share(fixed["equipment_depreciation"], revenue)],
        ],
    )
    lines += [
        f"- Ingredient tier discount applied: {results['ingredient_discount']:.0%}",
        f"- Platform fee rebate applied: {results['platform_rebate']:.0%}",
        f"- Contribution margin ratio: {results['contribution_margin_ratio']:.1%}",
        f"- Unit contribution per order: {_money(results['unit_contribution'])}",
        "",
    ]
    if results.get("category_unit_contribution"):
        lines += _table(
            ["Category", "Unit contribution per order"],
            [[name, _money(value)] for name, value in results["category_unit_contribution"].items()],
        )

    lines += ["## 5. Break-even Analysis", ""]
    lines += _table(
        ["Indicator", "Value"],
        [
            ["Break-even monthly revenue", _money(results["break_even_monthly_revenue"]) if math.isfinite(results["break_even_monthly_revenue"]) else "N/A"],
            ["Break-even daily orders", _days(results["break_even_daily_orders"])],
            ["Safety margin (forecast / break-even)", f"{results['safety_margin_ratio']:.2f}x"],
        ],
    )
    lines += [f"![Break-even chart]({chart_name})", ""]

    lines += ["## 6. Sensitivity Ranking", ""]
    sensitivity = results.get("sensitivity_analysis", [])
    lines += _table(
        ["Rank", "Factor", "Change in monthly net profit for +10%", "Direction"],
        [
            [
                str(rank),
                factor,
                _money(delta),
                "Favorable" if delta > 0 else ("Unfavorable" if delta < 0 else "Neutral"),
            ]
            for rank, (factor, delta) in enumerate(sensitivity, start=1)
        ],
    )

    lines += ["## 7. Key Factors Affecting Profitability", ""]
    for factor, delta in sensitivity[:5]:
        lines.append(f"- **{factor}**: a 10% increase changes monthly net profit by {_money(delta)}")
    lines.append("")

    lines += ["## 8. Optimization Suggestions", ""]
    for index, suggestion in enumerate(results.get("suggestions", []), start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")
    return lines


def _share(part: float, revenue: float) -> str:
    return f"{part / revenue:.1%}" if revenue > 0 else "N/A"


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write a Markdown feasibility report and break-even chart; return the report path."""
    results = dict(analysis_results)
    if "suggestions" not in results or "sensitivity_analysis" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    chart_path = _save_break_even_chart(project, results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    lines = _build_markdown(project, results, chart_path.name)
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
