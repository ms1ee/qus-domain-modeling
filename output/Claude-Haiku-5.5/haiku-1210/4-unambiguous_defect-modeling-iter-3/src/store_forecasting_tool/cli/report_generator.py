"""Markdown feasibility report generation with a break-even chart."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import build_break_even_scenarios, perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import NOT_PAID_BACK, Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _draw_break_even_chart(project: Project, scenario: dict[str, Any],
                           current_orders: float, path: Path) -> None:
    xs = [item["order_volume"] for item in scenario["scenarios"]]
    ys = [item["profit"] for item in scenario["scenarios"]]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, ys, marker="o", color="tab:blue", label="Monthly net profit")
    ax.axhline(0.0, color="gray", linestyle="--", linewidth=1)
    break_even = float(scenario["break_even_daily_orders"])
    if break_even > 0:
        ax.axvline(break_even, color="red", linestyle=":",
                   label=f"Break-even: {break_even:.1f} orders/day")
    ax.axvline(current_orders, color="green", linestyle="-.",
               label=f"Forecast: {current_orders:.1f} orders/day")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit")
    ax.set_title(f"Break-even analysis - {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _render_markdown(project: Project, results: dict[str, Any],
                     scenario: dict[str, Any], chart_name: str) -> str:
    payback = float(results["payback_period_months"])
    payback_text = f"{payback:.2f} months" if payback >= 0 else "Not paid back under current assumptions"
    break_even = float(scenario["break_even_daily_orders"])
    break_even_text = f"{break_even:.2f} orders/day" if break_even > 0 else "Not reachable (non-positive contribution)"
    net_profit = float(results["net_profit"])
    feasible = net_profit > 0 and payback >= 0

    lines: list[str] = [
        f"# Store Feasibility Report: {project.name}",
        "",
        f"*Generated at {datetime.now():%Y-%m-%d %H:%M:%S}*",
        "",
        "## 1. Store Profile",
        "",
        "| Item | Value |",
        "| --- | --- |",
        f"| City | {project.city or 'N/A'} |",
        f"| Region | {project.area or 'N/A'} |",
        f"| Business district type | {project.business_circle_type or 'N/A'} |",
        f"| Longitude / Latitude | {project.longitude:.4f} / {project.latitude:.4f} |",
        f"| Category composition | {', '.join(f'{k} {v:.0%}' for k, v in project.categories.items()) or 'N/A'} |",
        f"| Initial investment | {_money(project.initial_investment)} |",
        f"| Platform subsidy rate | {project.subsidy_rate:.2%} |",
        f"| Price elasticity | {project.price_elasticity:.2f} |",
        f"| Category influence factor | {project.category_influence:.2f} |",
        "",
        "## 2. Key Performance Indicators",
        "",
        "| KPI | Value |",
        "| --- | --- |",
        f"| Average daily orders | {float(results['predicted_daily_orders']):.2f} |",
        f"| Customer unit price | {float(results['avg_item_price']):.2f} |",
        f"| Gross profit margin | {float(results['gross_profit_margin']):.2f}% |",
        f"| Monthly revenue | {_money(float(results['monthly_revenue']))} |",
        f"| Monthly net profit | {_money(net_profit)} |",
        f"| Payback period | {payback_text} |",
        f"| Unit contribution | {float(results['unit_contribution']):.2f} |",
        f"| Contribution margin ratio | {float(results['contribution_margin_ratio']):.2f}% |",
        "",
        "## 3. Cost Structure",
        "",
        "### Fixed costs (monthly)",
        "",
        "| Item | Amount |",
        "| --- | --- |",
    ]
    for key, value in results.get("fixed_costs", {}).items():
        lines.append(f"| {key.replace('_', ' ').capitalize()} | {_money(float(value))} |")
    lines += ["", "### Variable costs (monthly)", "", "| Item | Amount |", "| --- | --- |"]
    for key, value in results.get("variable_costs", {}).items():
        lines.append(f"| {key.replace('_', ' ').capitalize()} | {_money(float(value))} |")

    lines += [
        "",
        "## 4. Break-even Analysis",
        "",
        f"- Break-even order volume: {break_even_text}",
        f"- Break-even monthly revenue: {_money(float(results['break_even_monthly_revenue']))}"
        if float(results["break_even_monthly_revenue"]) != NOT_PAID_BACK else
        "- Break-even monthly revenue: not reachable",
        "",
        f"![Break-even chart]({chart_name})",
        "",
        "| Daily orders | Monthly net profit |",
        "| --- | --- |",
    ]
    for item in scenario["scenarios"]:
        lines.append(f"| {item['order_volume']:.2f} | {_money(item['profit'])} |")

    sensitivity = results.get("sensitivity_analysis", [])
    lines += [
        "",
        "## 5. Sensitivity Ranking",
        "",
        "Impact is the change of monthly net profit (%) when the factor increases by 10%.",
        "",
        "| Rank | Factor | Impact on net profit (%) |",
        "| --- | --- | --- |",
    ]
    for rank, (name, impact) in enumerate(sensitivity, start=1):
        lines.append(f"| {rank} | {name} | {float(impact):+.2f} |")

    lines += ["", "## 6. Key Factors Affecting Profitability", ""]
    top_factors = sensitivity[:3]
    if top_factors:
        for name, impact in top_factors:
            lines.append(f"- **{name}**: {float(impact):+.2f}% net profit impact per 10% change")
    else:
        lines.append("- No sensitivity data available.")

    lines += ["", "## 7. Improvement Suggestions", ""]
    for index, suggestion in enumerate(results.get("suggestions", []), start=1):
        lines.append(f"{index}. {suggestion}")

    curves = results.get("order_volume_curves") or {}
    if curves:
        lines += ["", "## 8. Order Volume Fluctuation (STL)", "", "| Period | Daily order volumes |", "| --- | --- |"]
        for period, curve in curves.items():
            values = ", ".join(f"{float(v):.1f}" for v in curve.get("values", []))
            lines.append(f"| {period.capitalize()} | {values} |")

    lines += [
        "",
        "## 9. Conclusion",
        "",
        ("The project is financially feasible under the current assumptions."
         if feasible else
         "The project is not financially feasible under the current assumptions; "
         "review the suggestions above before committing investment."),
        "",
    ]
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict[str, Any]) -> str:
    """Generate the Markdown feasibility report and the break-even chart.

    Args:
        project: The analyzed project.
        analysis_results: The analyze_costs_and_profits dictionary, with or without the
            perform_sensitivity_analysis keys merged in.

    Returns:
        The path (string) of the written Markdown file.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    orders = float(results["predicted_daily_orders"])
    unit_price = float(results["avg_item_price"])
    scenario = build_break_even_scenarios(project, orders, unit_price)

    _draw_break_even_chart(project, scenario, orders, chart_path)
    markdown = _render_markdown(project, results, scenario, chart_path.name)
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
