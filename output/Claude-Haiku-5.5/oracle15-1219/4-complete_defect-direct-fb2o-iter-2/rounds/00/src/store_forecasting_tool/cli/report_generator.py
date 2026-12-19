"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    SCENARIO_RATIOS,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _months(value: float) -> str:
    if value is None or not math.isfinite(value):
        return "Not recovered under current assumptions"
    return f"{value:.1f} months"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    lines.append("")
    return lines


def _draw_break_even_chart(project: Project, analysis: dict, chart_path: Path) -> None:
    orders = float(analysis["predicted_daily_orders"])
    price = float(analysis["avg_item_price"])
    variable = float(analysis["variable_cost_per_order"])
    fixed = float(analysis["daily_fixed_cost"])
    break_even = float(analysis["break_even_daily_orders"])

    upper_candidates = [orders * 2.0, 10.0]
    if math.isfinite(break_even):
        upper_candidates.append(break_even * 1.5)
    upper = max(upper_candidates)
    xs = [upper * i / 99.0 for i in range(100)]
    revenue = [x * price for x in xs]
    cost = [fixed + x * variable for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Revenue", color="tab:green")
    ax.plot(xs, cost, label="Total cost", color="tab:red")

    for ratio in SCENARIO_RATIOS:
        x = orders * ratio
        profit = x * (price - variable) - fixed
        ax.scatter([x], [x * price], color="tab:blue", zorder=5)
        ax.annotate(f"{ratio:.0%}: {profit:,.0f}/day", (x, x * price),
                    textcoords="offset points", xytext=(5, 8), fontsize=8)

    if math.isfinite(break_even):
        ax.axvline(break_even, linestyle="--", color="gray", alpha=0.8)
        ax.scatter([break_even], [break_even * price], marker="*", s=150,
                   color="gold", edgecolor="black", zorder=6,
                   label=f"Break-even: {break_even:.1f} orders/day")
    else:
        ax.text(0.02, 0.95, "No break-even: unit contribution <= 0",
                transform=ax.transAxes, color="red")

    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Daily amount (CNY)")
    ax.set_title(f"Break-even analysis - {project.name}")
    ax.legend(loc="upper left")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)


def _build_markdown(project: Project, analysis: dict, sensitivity: list,
                    suggestions: List[str], chart_name: str) -> str:
    pred = analysis.get("prediction", {})
    lines: List[str] = [
        f"# Store Feasibility Report: {project.name}",
        "",
        f"_Generated: {datetime.now():%Y-%m-%d %H:%M}_",
        "",
        "## 1. Project Overview",
        "",
    ]
    categories = ", ".join(f"{k}: {v:.1%}" for k, v in project.normalized_categories().items())
    lines += _table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Coordinates (lon, lat)", f"{project.longitude:.4f}, {project.latitude:.4f}"],
            ["Category mix", categories],
            ["Initial investment (CNY)", _money(project.initial_investment)],
        ],
    )

    lines += ["## 2. Key Performance Indicators", ""]
    lines += _table(
        ["KPI", "Value"],
        [
            ["Average daily orders", f"{analysis['predicted_daily_orders']:.1f}"],
            ["Customer unit price (CNY, after subsidy)", _money(analysis["avg_item_price"])],
            ["Gross profit margin", f"{analysis['gross_profit_margin']:.1%}"],
            ["Contribution margin rate", f"{analysis['contribution_margin_rate']:.1%}"],
            ["Monthly net profit (CNY)", _money(analysis["net_profit"])],
            ["Payback period", _months(analysis["payback_period_months"])],
            ["Break-even daily orders", (f"{analysis['break_even_daily_orders']:.1f}"
                                         if math.isfinite(analysis["break_even_daily_orders"])
                                         else "N/A")],
        ],
    )

    lines += ["## 3. Order Volume Forecast", ""]
    lines += _table(
        ["Parameter", "Value"],
        [
            ["Location factor", f"{pred.get('location_factor', 1.0):.3f}"],
            ["Exposure (customers/day)", f"{pred.get('exposure', 0.0):.1f}"],
            ["Category match", f"{pred.get('category_match', 1.0):.3f}"],
            ["In-store conversion", f"{pred.get('in_store_conversion', 0.0):.1%}"],
            ["Order conversion", f"{pred.get('order_conversion', 0.0):.1%}"],
            ["Platform subsidy rate", f"{pred.get('platform_subsidy_rate', 0.0):.1%}"],
            ["Price elasticity", f"{pred.get('price_elasticity', 0.0):.2f}"],
            ["Price demand factor", f"{pred.get('price_demand_factor', 1.0):.3f}"],
            ["Category influence factor", f"{pred.get('category_influence_factor', 1.0):.2f}"],
        ],
    )
    day_names = pred.get("day_names", ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
    curve = pred.get("weekday_curve", [0.0] * 7)
    lines += _table(["Day"] + list(day_names), [["Orders"] + [f"{v:.1f}" for v in curve]])
    period = pred.get("period_orders", {})
    lines += _table(
        ["Period", "Average daily orders"],
        [[name.capitalize(), f"{period.get(name, 0.0):.1f}"]
         for name in ("weekday", "weekend", "holiday")],
    )

    lines += ["## 4. Cost Structure", ""]
    lines += _table(
        ["Cost item", "Value"],
        [
            ["Variable cost per order (CNY)", _money(analysis["variable_cost_per_order"])],
            ["  - Ingredients per order", _money(analysis["ingredient_cost_per_order"])],
            ["  - Packaging per order", _money(analysis["packaging_cost_per_order"])],
            ["  - Commission per order", _money(analysis["commission_cost_per_order"])],
            ["  - Platform fee per order", _money(analysis["platform_fee_per_order"])],
            ["Unit contribution (CNY)", _money(analysis["unit_contribution"])],
            ["Monthly fixed cost (incl. depreciation)", _money(analysis["monthly_fixed_cost"])],
            ["Monthly depreciation", _money(analysis["depreciation_monthly"])],
        ],
    )
    lines += _table(
        ["Category", "Unit contribution (CNY/order share)"],
        [[k, _money(v)] for k, v in analysis["category_unit_contribution"].items()],
    )
    tiers = analysis.get("tier_adjustments", [])
    lines += ["### Tiered cost adjustments", ""]
    lines += [f"- {t}" for t in tiers] if tiers else ["- None applied at the predicted volume."]
    lines.append("")

    lines += ["## 5. Break-even Analysis", ""]
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")
    price = analysis["avg_item_price"]
    variable = analysis["variable_cost_per_order"]
    fixed = analysis["daily_fixed_cost"]
    scenario_rows = []
    for ratio in SCENARIO_RATIOS:
        orders = analysis["predicted_daily_orders"] * ratio
        daily_profit = orders * (price - variable) - fixed
        scenario_rows.append([
            f"{ratio:.0%}",
            f"{orders:.1f}",
            _money(orders * price),
            _money(daily_profit),
            _money(daily_profit * DAYS_PER_MONTH),
        ])
    lines += _table(
        ["Volume scenario", "Daily orders", "Daily revenue", "Daily profit", "Monthly profit"],
        scenario_rows,
    )

    lines += ["## 6. Sensitivity Ranking", ""]
    lines += _table(
        ["Rank", "Factor", "Monthly profit swing (CNY, ±10%)"],
        [[i + 1, name, _money(swing)] for i, (name, swing) in enumerate(sensitivity)],
    )

    lines += ["## 7. Suggestions", ""]
    lines += [f"- {s}" for s in suggestions]
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Generate the Markdown feasibility report and break-even chart.

    ``analysis_results`` is the ``analyze_costs_and_profits`` dict, optionally
    merged with the ``perform_sensitivity_analysis`` keys. Returns the path of
    the written ``.md`` file as a string.
    """
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    if "sensitivity_analysis" in analysis_results and "suggestions" in analysis_results:
        sensitivity = list(analysis_results["sensitivity_analysis"])
        suggestions = list(analysis_results["suggestions"])
    else:
        result = perform_sensitivity_analysis(project, analysis_results)
        sensitivity = result["sensitivity_analysis"]
        suggestions = result["suggestions"]

    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _draw_break_even_chart(project, analysis_results, chart_path)

    content = _build_markdown(project, analysis_results, sensitivity, suggestions, chart_path.name)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(content, encoding="utf-8")
    return str(md_path)
