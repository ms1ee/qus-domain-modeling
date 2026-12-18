"""Markdown feasibility report with break-even (CVP) and sensitivity charts."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import DAYS_PER_MONTH, perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _md_table(headers: List[str], rows: List[List[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |"]
    lines.append("| " + " | ".join("---" for _ in headers) + " |")
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _money(value: float) -> str:
    return "{:,.2f}".format(float(value))


def _render_break_even_chart(project: Project, results: Dict[str, Any]) -> Path:
    """Cost-volume-profit chart: revenue and total cost versus daily order volume."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    price = float(results["avg_item_price"])
    variable_ratio = float(results["variable_cost_ratio"])
    fixed = float(results["monthly_fixed_costs"])
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    max_orders = max(orders * 2.0, break_even * 1.5, 50.0)
    steps = 100
    xs = [max_orders * i / steps for i in range(steps + 1)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    total_cost = [fixed + r * variable_ratio for r in revenue]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, total_cost, label="Monthly total cost", color="tab:orange")
    if break_even > 0:
        ax.axvline(break_even, linestyle="--", color="red",
                   label="Break-even: %.1f orders/day" % break_even)
    ax.scatter([orders], [orders * DAYS_PER_MONTH * price], color="green", zorder=5,
               label="Predicted: %.1f orders/day" % orders)
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title("Cost-Volume-Profit Analysis: %s" % project.name)
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    out_path = EVALUATION_DIR / ("%s_break_even_chart.png" % project.name)
    fig.savefig(out_path, dpi=120)
    plt.close(fig)
    return out_path


def _render_sensitivity_chart(project: Project, sensitivity: List[Any]) -> Path:
    """Horizontal bar chart (tornado-style ranking) of sensitivity swings."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    labels = [str(item[0]) for item in sensitivity][::-1]
    values = [float(item[1]) for item in sensitivity][::-1]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(labels, values, color="steelblue")
    ax.set_xlabel("Net profit swing for a +/-10% change (monthly)")
    ax.set_title("Sensitivity Ranking: %s" % project.name)
    ax.grid(True, axis="x", alpha=0.3)
    fig.tight_layout()
    out_path = EVALUATION_DIR / ("%s_sensitivity_chart.png" % project.name)
    fig.savefig(out_path, dpi=120)
    plt.close(fig)
    return out_path


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a feasibility report in Markdown under EVALUATION_DIR and return its path."""
    merged: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in merged or "suggestions" not in merged:
        merged.update(perform_sensitivity_analysis(project, analysis_results))
    sensitivity = merged["sensitivity_analysis"]
    suggestions = merged["suggestions"]

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = _render_break_even_chart(project, merged)
    sens_chart_path = _render_sensitivity_chart(project, sensitivity)

    payback = float(merged["payback_period_months"])
    payback_text = (
        "Not reached under current assumptions" if payback < 0 else "%.1f months" % payback
    )
    break_even = float(merged["break_even_daily_orders"])
    break_even_text = (
        "Not reachable (non-positive contribution per order)"
        if break_even < 0 else "%.1f orders/day" % break_even
    )

    categories_rows = [
        [name, "%.1f%%" % (info["ratio"] * 100), _money(info["unit_price"]),
         _money(info["unit_contribution"])]
        for name, info in merged.get("unit_contribution_by_category", {}).items()
    ]
    if not categories_rows:
        categories_rows = [["-", "-", "-", "-"]]

    fixed_rows = [[k, _money(v)] for k, v in merged.get("fixed_cost_breakdown", {}).items()]
    variable_rows = [[k, _money(v)] for k, v in merged.get("variable_cost_breakdown", {}).items()]

    sens_rows = [[i + 1, name, _money(value)] for i, (name, value) in enumerate(sensitivity)]
    top_three = sensitivity[:3]
    top_lines = [
        "%d. **%s** (swing %s per month)" % (i + 1, name, _money(value))
        for i, (name, value) in enumerate(top_three)
    ]

    categories_text = ", ".join(
        "%s %.0f%%" % (k, v * 100) for k, v in project.categories.items()
    )

    lines: List[str] = []
    lines.append("# Feasibility Report: %s" % project.name)
    lines.append("")
    lines.append("## 1. Project Profile")
    lines.append("")
    lines.append(_md_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Coordinates (lon, lat)", "%.6f, %.6f" % (project.longitude, project.latitude)],
            ["Category mix", categories_text],
            ["Platform subsidy rate", "%.1f%%" % (project.platform_subsidy_rate * 100)],
            ["Price elasticity", "%.2f" % project.price_elasticity],
            ["Category influence factor", "%.2f" % project.category_influence_factor],
        ],
    ))
    lines.append("")
    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append(_md_table(
        ["KPI", "Value"],
        [
            ["Average daily orders", "%.1f" % float(merged["predicted_daily_orders"])],
            ["Customer unit price", _money(merged["avg_item_price"])],
            ["Gross profit margin", "%.1f%%" % float(merged["gross_profit_margin"])],
            ["Net profit (monthly)", _money(merged["net_profit"])],
            ["Payback period", payback_text],
            ["Monthly revenue", _money(merged["monthly_revenue"])],
        ],
    ))
    lines.append("")
    lines.append("## 3. Cost Structure")
    lines.append("")
    lines.append("### Fixed costs (monthly)")
    lines.append("")
    lines.append(_md_table(["Item", "Amount"], fixed_rows))
    lines.append("")
    lines.append("### Variable costs (monthly)")
    lines.append("")
    lines.append(_md_table(["Item", "Amount"], variable_rows))
    lines.append("")
    lines.append("## 4. Break-even (Cost-Volume-Profit) Analysis")
    lines.append("")
    lines.append("- Break-even volume: **%s**" % break_even_text)
    lines.append("- Contribution per order: **%s**" % _money(merged["contribution_per_order"]))
    lines.append("- Monthly fixed costs: **%s**" % _money(merged["monthly_fixed_costs"]))
    lines.append("")
    lines.append("![Break-even chart](%s)" % chart_path.name)
    lines.append("")
    lines.append("## 5. Sensitivity Ranking")
    lines.append("")
    lines.append(_md_table(["Rank", "Factor", "Net profit swing (+/-10%)"], sens_rows))
    lines.append("")
    lines.append("### Key factors affecting profitability")
    lines.append("")
    lines.extend(top_lines)
    lines.append("")
    lines.append("![Sensitivity ranking](%s)" % sens_chart_path.name)
    lines.append("")
    lines.append("## 6. Category Unit Contribution")
    lines.append("")
    lines.append(_md_table(["Category", "Mix ratio", "Unit price", "Unit contribution"],
                           categories_rows))
    lines.append("")
    lines.append("## 7. Optimization Suggestions")
    lines.append("")
    for i, text in enumerate(suggestions, start=1):
        lines.append("%d. %s" % (i, text))
    lines.append("")

    report_path = EVALUATION_DIR / ("%s_feasibility_report.md" % project.name)
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
