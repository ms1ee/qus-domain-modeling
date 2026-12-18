"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    NEVER_PAYBACK_MONTHS,
    UNREACHABLE_BREAK_EVEN,
    perform_sensitivity_analysis,
    select_key_factors,
)
from ..core.project_models import KEY_FACTOR_ORDER, Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _format_payback(months: float) -> str:
    if months >= NEVER_PAYBACK_MONTHS:
        return "Never (store does not pay back)"
    return f"{months:.1f} months"


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _draw_break_even_chart(project: Project, results: Dict[str, Any]) -> Path:
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    contribution = float(results["contribution_per_order"])
    fixed = float(results["monthly_fixed_costs"])
    net = float(results["net_profit"])

    x_max = max(2.0 * orders, 10.0)
    if break_even < UNREACHABLE_BREAK_EVEN:
        x_max = max(x_max, 1.5 * break_even)

    steps = 100
    xs = [x_max * i / steps for i in range(steps + 1)]
    ys = [x * DAYS_PER_MONTH * contribution - fixed for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, ys, label="Monthly net profit")
    ax.axhline(0.0, color="gray", linestyle="--", linewidth=1)
    if break_even < UNREACHABLE_BREAK_EVEN:
        ax.axvline(
            break_even,
            color="red",
            linestyle=":",
            label=f"Break-even: {break_even:.1f} orders/day",
        )
    ax.scatter([orders], [net], color="green", zorder=5, label="Predicted operating point")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return chart_path


def _build_markdown(project: Project, results: Dict[str, Any]) -> str:
    sensitivity: List[tuple] = list(results["sensitivity_analysis"])
    impact_map = {name: value for name, value in sensitivity}
    key_factors = select_key_factors(sensitivity)
    curves = results["fluctuation_curves"]
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    safety = (orders - break_even) / orders if orders > 0 and break_even < UNREACHABLE_BREAK_EVEN else 0.0

    out: List[str] = []
    out.append(f"# Store Feasibility Report: {project.name}")
    out.append("")
    out.append("## 1. Store Profile")
    out.append("")
    out.append(
        _table(
            ["Item", "Value"],
            [
                ["City", project.city],
                ["Region / area", project.area],
                ["Business district type", project.business_circle_type],
                ["Longitude", f"{project.longitude:.6f}"],
                ["Latitude", f"{project.latitude:.6f}"],
                ["List unit price", f"{project.avg_item_price:.2f}"],
                ["Subsidy rate", f"{project.subsidy_rate:.1%}"],
                ["Price elasticity", f"{project.price_elasticity:.2f}"],
                ["Category influence factor", f"{project.category_influence_factor:.2f}"],
            ],
        )
    )
    out.append("")
    out.append("### Category composition")
    out.append("")
    out.append(
        _table(
            ["Category", "Share"],
            [[name, f"{ratio:.1%}"] for name, ratio in project.categories.items()],
        )
    )
    out.append("")

    out.append("## 2. Key Performance Indicators")
    out.append("")
    out.append(
        _table(
            ["KPI", "Value"],
            [
                ["Average daily orders", f"{orders:.2f}"],
                ["Customer unit price (after subsidy)", f"{results['avg_item_price']:.2f}"],
                ["Gross profit margin", f"{results['gross_profit_margin']:.1%}"],
                ["Monthly net profit", f"{results['net_profit']:,.2f}"],
                ["Payback period", _format_payback(float(results["payback_period_months"]))],
            ],
        )
    )
    out.append("")

    out.append("## 3. Cost Structure")
    out.append("")
    cost_rows: List[List[Any]] = []
    for name, value in results["fixed_costs"].items():
        cost_rows.append([f"Fixed: {name}", f"{value:,.2f}"])
    for name, value in results["variable_costs"].items():
        cost_rows.append([f"Variable: {name}", f"{value:,.2f}"])
    cost_rows.append(["Total monthly fixed costs", f"{results['monthly_fixed_costs']:,.2f}"])
    cost_rows.append(["Total monthly variable costs", f"{results['monthly_variable_costs']:,.2f}"])
    cost_rows.append(["Monthly revenue", f"{results['monthly_revenue']:,.2f}"])
    out.append(_table(["Cost item (monthly)", "Amount"], cost_rows))
    out.append("")

    out.append("## 4. Break-even Analysis")
    out.append("")
    out.append(
        _table(
            ["Metric", "Value"],
            [
                ["Predicted daily orders", f"{orders:.2f}"],
                ["Break-even daily orders", f"{break_even:.2f}"],
                ["Safety margin (orders)", f"{safety:.1%}"],
                ["Break-even monthly revenue", f"{results['break_even_monthly_revenue']:,.2f}"],
                ["Contribution per order", f"{results['contribution_per_order']:.2f}"],
                ["Contribution margin ratio", f"{results['contribution_margin_ratio']:.1%}"],
                ["Monthly fixed costs", f"{results['monthly_fixed_costs']:,.2f}"],
            ],
        )
    )
    out.append("")

    out.append("## 5. Order Fluctuation Curves")
    out.append("")
    out.append(
        _table(
            ["Period", "Average daily orders"],
            [
                ["Weekday", f"{curves['weekday']:.2f}"],
                ["Weekend", f"{curves['weekend']:.2f}"],
                ["Holiday", f"{curves['holiday']:.2f}"],
            ],
        )
    )
    out.append("")
    out.append(
        _table(
            ["Day", "Orders per day"],
            [[day, f"{value:.2f}"] for day, value in curves["weekly_profile"].items()],
        )
    )
    out.append("")

    out.append("## 6. Category Contribution")
    out.append("")
    out.append(
        _table(
            ["Category", "Share", "Daily orders", "Unit contribution", "Monthly contribution"],
            [
                [
                    name,
                    f"{info['share']:.1%}",
                    f"{info['daily_orders']:.2f}",
                    f"{info['unit_contribution']:.2f}",
                    f"{info['monthly_contribution']:,.2f}",
                ]
                for name, info in results["category_contribution"].items()
            ],
        )
    )
    out.append("")

    out.append("## 7. Sensitivity Ranking")
    out.append("")
    out.append("Each parameter is varied by +/-10%; impact is the spread of monthly net profit.")
    out.append("")
    out.append(
        _table(
            ["Rank", "Factor", "Impact on monthly net profit"],
            [
                [rank, name, f"{value:,.2f}"]
                for rank, (name, value) in enumerate(sensitivity, start=1)
            ],
        )
    )
    out.append("")

    out.append("## 8. Key Profitability Factors")
    out.append("")
    out.append("Listed in the order the parameters are entered:")
    out.append("")
    for factor in key_factors:
        out.append(f"- {factor}: impact {impact_map.get(factor, 0.0):,.2f}")
    out.append("")

    out.append("## 9. Improvement Suggestions")
    out.append("")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        out.append(f"{index}. {suggestion}")
    out.append("")

    out.append("## 10. Applied Cost Tiers")
    out.append("")
    tiers = results.get("applied_tiers", [])
    if tiers:
        for tier in tiers:
            out.append(f"- {tier}")
    else:
        out.append("- None")
    out.append("")

    return "\n".join(out)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report as Markdown and return the file path.

    ``analysis_results`` is the output of analyze_costs_and_profits, optionally
    merged with the output of perform_sensitivity_analysis. The break-even chart
    is written to EVALUATION_DIR; the Markdown contains text and tables only.
    """
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    _draw_break_even_chart(project, results)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(_build_markdown(project, results), encoding="utf-8")
    return str(md_path)
