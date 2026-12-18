"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..core.config import DAYS_PER_MONTH, TASK_ROOT  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validation import validate_project  # noqa: E402

EVALUATION_DIR = TASK_ROOT / "evaluation"


def _file_stem(name: str) -> str:
    return name.replace("/", "_").replace("\\", "_")


def _fmt_money(value: float) -> str:
    return f"{value:,.2f}"


def _fmt_pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _fmt_payback(value: float) -> str:
    if math.isinf(value):
        return "Never pays back under current parameters"
    return f"{value:.1f} months"


def _fmt_break_even(value: float) -> str:
    if math.isinf(value):
        return "Not reachable (non-positive unit contribution)"
    return f"{value:,.2f} orders/day"


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _draw_break_even_chart(project: Project, results: dict, path: Path) -> None:
    orders = float(results.get("predicted_daily_orders", 0.0))
    price = float(results.get("avg_item_price", 0.0))
    fixed = float(results.get("monthly_fixed_cost", 0.0))
    variable_per_order = float(results.get("variable_cost_per_order", 0.0))
    break_even = float(results.get("break_even_daily_orders", float("inf")))

    limit = max(orders * 2.0, 10.0)
    if math.isfinite(break_even):
        limit = max(limit, break_even * 1.5)
    x = np.linspace(0.0, limit, 200)
    revenue = x * DAYS_PER_MONTH * price
    cost = fixed + x * DAYS_PER_MONTH * variable_per_order

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(x, revenue, label="Monthly revenue")
    ax.plot(x, cost, label="Monthly total cost")
    if math.isfinite(break_even):
        ax.axvline(break_even, color="gray", linestyle="--",
                   label=f"Break-even ({break_even:.1f} orders/day)")
        ax.scatter([break_even], [break_even * DAYS_PER_MONTH * price], color="red", zorder=5)
    ax.axvline(orders, color="green", linestyle=":", label=f"Predicted ({orders:.1f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _build_markdown(project: Project, results: dict, chart_name: str) -> str:
    errors, warnings = validate_project(project)
    lines: list[str] = []
    lines.append(f"# Feasibility Report: {project.name}")
    lines.append("")
    lines.append(f"- Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines += _table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Coordinates (longitude, latitude)", f"{project.longitude}, {project.latitude}"],
            ["Category composition",
             ", ".join(f"{k} {v * 100:.1f}%" for k, v in project.categories.items())],
            ["Platform subsidy rate", _fmt_pct(project.subsidy_rate)],
            ["Price elasticity coefficient", f"{project.price_elasticity:.2f}"],
            ["Category influence factor", f"{project.category_factor:.2f}"],
        ],
    )
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines += _table(
        ["Indicator", "Value"],
        [
            ["Average daily order volume", f"{results['predicted_daily_orders']:,.2f}"],
            ["Customer unit price (after subsidy)", _fmt_money(results["avg_item_price"])],
            ["Gross profit margin", _fmt_pct(results["gross_profit_margin"])],
            ["Net profit (monthly)", _fmt_money(results["net_profit"])],
            ["Payback period", _fmt_payback(results["payback_period_months"])],
        ],
    )
    lines.append("")

    lines.append("## 3. Cost Structure")
    lines.append("")
    fixed = results.get("fixed_cost_breakdown", {})
    variable = results.get("variable_cost_breakdown_per_order", {})
    lines.append("### Fixed monthly costs")
    lines.append("")
    lines += _table(["Cost item", "Amount"], [[k.replace("_", " ").capitalize(), _fmt_money(v)] for k, v in fixed.items()]
                    + [["Total fixed", _fmt_money(results["monthly_fixed_cost"])]])
    lines.append("")
    lines.append("### Variable costs per order")
    lines.append("")
    lines += _table(["Cost item", "Amount per order"],
                    [[k.replace("_", " ").capitalize(), _fmt_money(v)] for k, v in variable.items()]
                    + [["Total variable", _fmt_money(results["variable_cost_per_order"])]])
    lines.append("")
    lines.append(f"- Unit contribution: {_fmt_money(results['unit_contribution'])}")
    lines.append(f"- Contribution margin rate: {_fmt_pct(results['contribution_margin_rate'])}")
    lines.append(f"- Ingredient bulk discount applied: {_fmt_pct(results.get('ingredient_bulk_discount', 0.0))}")
    lines.append(f"- Delivery subsidy discount applied: {_fmt_pct(results.get('delivery_subsidy_discount', 0.0))}")
    lines.append("")

    lines.append("## 4. Break-Even Analysis")
    lines.append("")
    lines.append(f"- Break-even daily orders: {_fmt_break_even(results['break_even_daily_orders'])}")
    be_revenue = results["break_even_monthly_revenue"]
    be_revenue_text = "Not reachable" if math.isinf(be_revenue) else _fmt_money(be_revenue)
    lines.append(f"- Break-even monthly revenue: {be_revenue_text}")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")
    lines.append("### Sensitivity Ranking (net profit impact of a 10% change)")
    lines.append("")
    ranking = results.get("sensitivity_analysis", [])
    lines += _table(
        ["Rank", "Factor", "Net profit impact"],
        [[i, name, _fmt_money(impact)] for i, (name, impact) in enumerate(ranking, start=1)],
    )
    lines.append("")

    lines.append("## 5. Parameter Validation")
    lines.append("")
    lines.append("### Errors")
    lines.append("")
    lines += [f"- {msg}" for msg in errors] or ["- None"]
    lines.append("")
    lines.append("### Warnings and benchmark deviations")
    lines.append("")
    lines += [f"- {msg}" for msg in warnings] or ["- None"]
    lines.append("")

    lines.append("## 6. Recommendations")
    lines.append("")
    lines += [f"- {msg}" for msg in results.get("suggestions", [])] or ["- None"]
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart.

    Returns the path of the written .md file as a string.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    stem = _file_stem(project.name)
    chart_name = f"{stem}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    md_path = EVALUATION_DIR / f"{stem}_feasibility_report.md"

    _draw_break_even_chart(project, results, chart_path)
    markdown = _build_markdown(project, results, chart_name)
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
