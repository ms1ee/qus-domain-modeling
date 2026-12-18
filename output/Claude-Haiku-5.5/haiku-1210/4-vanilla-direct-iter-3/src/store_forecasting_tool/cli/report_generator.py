"""Markdown feasibility report and break-even / sensitivity charts."""
from __future__ import annotations

from pathlib import Path
from typing import List, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    INFEASIBLE_VOLUME,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR: Path = Path(__file__).resolve().parents[3] / "evaluation"


def _render_break_even_chart(results: dict, path: Path) -> Path:
    orders = float(results["predicted_daily_orders"])
    price = float(results["avg_item_price"])
    fixed = float(results["fixed_costs_monthly"])
    variable_ratio = float(results["variable_cost_ratio"])
    break_even = float(results["break_even_orders_per_day"])

    x_max = max(orders, break_even, 1.0) * 2.0
    xs = [x_max * i / 199 for i in range(200)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    total_cost = [fixed + r * variable_ratio for r in revenue]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, color="tab:green", label="Revenue")
    ax.plot(xs, total_cost, color="tab:orange", label="Total cost")
    ax.axhline(fixed, color="gray", linestyle="--", label="Fixed cost")
    if break_even < INFEASIBLE_VOLUME:
        ax.axvline(
            break_even,
            color="red",
            linestyle=":",
            label=f"Break-even: {break_even:.1f} orders/day",
        )
    ax.scatter(
        [orders],
        [orders * DAYS_PER_MONTH * price],
        color="tab:blue",
        zorder=5,
        label=f"Forecast: {orders:.1f} orders/day",
    )
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title("Cost-Volume-Profit (Break-even) Analysis")
    ax.legend(loc="upper left")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _render_sensitivity_chart(sensitivity: Sequence[Tuple[str, float]], path: Path) -> Path:
    items = list(sensitivity)[::-1]
    labels = [name for name, _ in items]
    values = [value for _, value in items]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(labels, values, color="tab:purple")
    ax.set_xlabel("Net profit swing for +/-10% change (CNY/month)")
    ax.set_title("Sensitivity Ranking by Degree of Impact")
    ax.grid(True, axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _md_table(headers: List[str], rows: List[List[object]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a Markdown feasibility report and charts. Returns the report file path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    break_even_name = f"{project.name}_break_even_chart.png"
    sensitivity_name = f"{project.name}_sensitivity_chart.png"
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    _render_break_even_chart(results, EVALUATION_DIR / break_even_name)
    _render_sensitivity_chart(results["sensitivity_analysis"], EVALUATION_DIR / sensitivity_name)

    sensitivity = results["sensitivity_analysis"]
    lines: List[str] = []
    lines.append(f"# Store Feasibility Report: {project.name}")
    lines.append("")
    lines.append("## 1. Project Overview")
    lines.append("")
    lines.extend(
        _md_table(
            ["Item", "Value"],
            [
                ["City", project.city],
                ["Region", project.area],
                ["Business district type", project.business_circle_type],
                ["Longitude / Latitude", f"{project.longitude}, {project.latitude}"],
                ["Average menu price (CNY)", project.avg_item_price],
                ["Platform subsidy rate", f"{project.platform_subsidy_rate:.1%}"],
                ["Price elasticity", project.price_elasticity],
                ["Category influence factor", project.category_influence_factor],
            ],
        )
    )
    lines.append("")
    lines.append("### Category composition")
    lines.append("")
    lines.extend(
        _md_table(
            ["Category", "Ratio"],
            [[name, f"{share:.1%}"] for name, share in project.category_shares().items()],
        )
    )
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.extend(
        _md_table(
            ["KPI", "Value"],
            [
                ["Average daily orders", results["predicted_daily_orders"]],
                ["Customer unit price (CNY)", results["avg_item_price"]],
                ["Monthly revenue (CNY)", results["monthly_revenue"]],
                ["Gross profit margin", f"{float(results['gross_profit_margin']):.1%}"],
                ["Monthly gross profit (CNY)", results["gross_profit"]],
                ["Monthly net profit (CNY)", results["net_profit"]],
                ["Payback period (months)", results["payback_period_months"]],
            ],
        )
    )
    lines.append("")

    lines.append("## 3. Cost Structure")
    lines.append("")
    lines.append("### Fixed costs (monthly, CNY)")
    lines.append("")
    lines.extend(
        _md_table(
            ["Item", "Amount"],
            [[k, v] for k, v in results["fixed_cost_breakdown"].items()],
        )
    )
    lines.append("")
    lines.append("### Variable costs (monthly, CNY)")
    lines.append("")
    lines.extend(
        _md_table(
            ["Item", "Amount"],
            [[k, v] for k, v in results["variable_cost_breakdown"].items()],
        )
    )
    lines.append("")
    lines.append("### Unit contribution by category (CNY per item)")
    lines.append("")
    lines.extend(
        _md_table(
            ["Category", "Unit contribution"],
            [[k, v] for k, v in results["category_unit_contribution"].items()],
        )
    )
    lines.append("")

    lines.append("## 4. Break-even (Cost-Volume-Profit) Analysis")
    lines.append("")
    lines.append(f"- Unit contribution: {results['unit_contribution']} CNY per order")
    lines.append(f"- Monthly fixed costs: {results['fixed_costs_monthly']} CNY")
    lines.append(f"- Break-even volume: {results['break_even_orders_per_day']} orders/day")
    lines.append(f"- Safety margin over break-even: {results['safety_margin_pct']}%")
    lines.append("")
    lines.append(f"![Break-even chart]({break_even_name})")
    lines.append("")

    lines.append("## 5. Sensitivity Analysis")
    lines.append("")
    lines.append("Ranking by net profit swing for a +/-10% change in each driver:")
    lines.append("")
    lines.extend(
        _md_table(
            ["Rank", "Factor", "Net profit swing (CNY/month)"],
            [[i + 1, name, f"{value:.2f}"] for i, (name, value) in enumerate(sensitivity)],
        )
    )
    lines.append("")
    lines.append(f"![Sensitivity chart]({sensitivity_name})")
    lines.append("")
    lines.append("### Key factors affecting profitability")
    lines.append("")
    for name, value in sensitivity[:3]:
        lines.append(f"- **{name}**: swing of {value:.2f} CNY per month")
    lines.append("")

    lines.append("## 6. Recommendations")
    lines.append("")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
