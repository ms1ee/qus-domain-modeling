"""Markdown feasibility report generation with matplotlib charts."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    NOT_APPLICABLE,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.benchmarks import compare_with_benchmark, describe_benchmark  # noqa: E402
from ..core.project_models import OPERATING_DAYS_PER_MONTH, Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _plot_break_even_chart(results: Dict[str, Any], path: Path) -> None:
    price = float(results.get("avg_item_price", 0.0))
    daily = float(results.get("predicted_daily_orders", 0.0))
    contribution = float(results.get("contribution_margin_ratio", 0.0))
    fixed_net = float(results.get("monthly_fixed_costs", 0.0)) - float(results.get("subsidy_income", 0.0))
    break_even = float(results.get("break_even_daily_orders", NOT_APPLICABLE))

    x_max = max(daily * 2.0, break_even * 1.5 if break_even > 0 else 0.0, 10.0)
    xs = [x_max * i / 100.0 for i in range(101)]
    revenue = [x * price * OPERATING_DAYS_PER_MONTH for x in xs]
    total_cost = [fixed_net + (1.0 - contribution) * value for value in revenue]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, color="tab:blue", label="Monthly revenue")
    ax.plot(xs, total_cost, color="tab:red", label="Total cost")
    ax.axvline(daily, color="gray", linestyle="--", label="Predicted daily orders")
    if break_even > 0:
        ax.scatter(
            [break_even],
            [break_even * price * OPERATING_DAYS_PER_MONTH],
            color="black",
            zorder=5,
            label="Break-even point",
        )
    ax.set_title("Cost-Volume-Profit (Break-even) Analysis")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_sensitivity_chart(ranking: List[Any], path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 5))
    if ranking:
        names = [str(item[0]) for item in reversed(ranking)]
        impacts = [float(item[1]) for item in reversed(ranking)]
        ax.barh(names, impacts, color="tab:orange")
        ax.set_xlabel("Net-profit impact (relative swing for +/-10% change)")
    else:
        ax.text(0.5, 0.5, "No sensitivity data", ha="center", va="center")
    ax.set_title("Sensitivity Ranking")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_volume_curve(prediction: Dict[str, Any], path: Path) -> None:
    series = prediction.get("fluctuation_curve", [])
    decomposition = prediction.get("decomposition", {})
    fig, ax = plt.subplots(figsize=(9, 4.5))
    days = list(range(len(series)))
    ax.plot(days, series, color="tab:gray", alpha=0.7, label="Daily orders")
    if decomposition.get("trend"):
        ax.plot(days, decomposition["trend"], color="tab:green", label="STL trend")
    ax.set_title("Order Volume Fluctuation (weekday / weekend / holiday)")
    ax.set_xlabel("Simulated day")
    ax.set_ylabel("Orders per day")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _verdict(results: Dict[str, Any]) -> str:
    net = float(results.get("net_profit", 0.0))
    payback = float(results.get("payback_period_months", NOT_APPLICABLE))
    if net > 0 and 0 <= payback <= 36:
        return "FEASIBLE: the store is profitable and recovers its investment within 36 months."
    if net > 0:
        return "MARGINALLY FEASIBLE: the store is profitable but payback is slow or undefined."
    return "NOT FEASIBLE under current assumptions: monthly net profit is not positive."


def _build_markdown(project: Project, results: Dict[str, Any], prediction: Dict[str, Any], charts: Dict[str, Path]) -> str:
    payback = float(results.get("payback_period_months", NOT_APPLICABLE))
    payback_text = "not recovered under current assumptions" if payback < 0 else f"{payback:.1f} months"
    break_even = float(results.get("break_even_daily_orders", NOT_APPLICABLE))
    break_even_text = "not reachable" if break_even < 0 else f"{break_even:.1f}"
    gross_margin = float(results.get("gross_profit_margin", 0.0))
    margin_status = compare_with_benchmark("gross_profit_margin", gross_margin)
    period_avg = prediction.get("period_average_orders", {})
    categories = ", ".join(f"{name} ({ratio:.0%})" for name, ratio in project.categories.items())

    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at {datetime.now():%Y-%m-%d %H:%M:%S}")
    lines.append("")
    lines.append("## 1. Store Profile")
    lines.append("")
    lines.append(
        _md_table(
            ["Item", "Value"],
            [
                ["City", project.city],
                ["Area / region", project.area],
                ["Business district type", project.business_circle_type],
                ["Coordinates (lat, lon)", f"{project.latitude:.5f}, {project.longitude:.5f}"],
                ["Category composition", categories],
                ["Initial investment", f"{project.initial_investment:,.2f}"],
            ],
        )
    )
    lines.append("")
    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append(
        _md_table(
            ["KPI", "Value"],
            [
                ["Average daily orders", f"{float(results.get('predicted_daily_orders', 0.0)):.1f}"],
                ["Customer unit price (after subsidy)", f"{float(results.get('avg_item_price', 0.0)):.2f}"],
                ["Gross profit margin", f"{gross_margin:.1%} ({margin_status}; {describe_benchmark('gross_profit_margin')})"],
                ["Monthly net profit", f"{float(results.get('net_profit', 0.0)):,.2f}"],
                ["Payback period", payback_text],
            ],
        )
    )
    lines.append("")
    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    lines.append(
        _md_table(
            ["Forecast stage", "Value"],
            [
                ["Location exposure factor", f"{float(prediction.get('location_exposure_factor', 1.0)):.2f}"],
                ["Exposed customers per day", f"{float(prediction.get('exposure_customers', 0.0)):.1f}"],
                ["In-store conversion rate", f"{float(prediction.get('in_store_conversion_rate', 0.0)):.2%}"],
                ["Order conversion rate", f"{float(prediction.get('order_conversion_rate', 0.0)):.2%}"],
                ["Platform subsidy rate", f"{float(prediction.get('subsidy_rate', 0.0)):.2%}"],
                ["Price elasticity coefficient", f"{float(prediction.get('price_elasticity', 0.0)):.2f}"],
                ["Category influence factor", f"{float(prediction.get('category_influence_factor', 1.0)):.2f}"],
                ["Weekday average orders", f"{float(period_avg.get('weekday', 0.0)):.1f}"],
                ["Weekend average orders", f"{float(period_avg.get('weekend', 0.0)):.1f}"],
                ["Holiday average orders", f"{float(period_avg.get('holiday', 0.0)):.1f}"],
            ],
        )
    )
    lines.append("")
    lines.append(f"![Order volume fluctuation]({charts['volume'].name})")
    lines.append("")
    lines.append("## 4. Cost Structure")
    lines.append("")
    lines.append(
        _md_table(
            ["Cost item", "Behaviour", "Monthly amount"],
            [
                ["Ingredients", "variable", f"{float(results.get('ingredient_cost', 0.0)):,.2f}"],
                ["Packaging", "variable", f"{float(results.get('packaging_cost', 0.0)):,.2f}"],
                ["Platform commission", "variable", f"{float(results.get('commission_cost', 0.0)):,.2f}"],
                ["Platform fees", "variable", f"{float(results.get('platform_fee_cost', 0.0)):,.2f}"],
                ["Rent", "fixed", f"{float(results.get('rent', 0.0)):,.2f}"],
                ["Core labour", "fixed", f"{float(results.get('labor', 0.0)):,.2f}"],
                ["Promotion", "fixed", f"{float(results.get('marketing', 0.0)):,.2f}"],
                ["Equipment depreciation", "fixed", f"{float(results.get('depreciation', 0.0)):,.2f}"],
                ["Tier subsidy income", "income", f"{float(results.get('subsidy_income', 0.0)):,.2f}"],
            ],
        )
    )
    lines.append("")
    lines.append(
        f"Contribution margin ratio: {float(results.get('contribution_margin_ratio', 0.0)):.1%}; "
        f"unit contribution: {float(results.get('unit_contribution', 0.0)):.2f}."
    )
    lines.append("")
    lines.append("## 5. Break-even (Cost-Volume-Profit) Analysis")
    lines.append("")
    lines.append(f"- Break-even average daily orders: {break_even_text}")
    lines.append(
        f"- Break-even monthly revenue: {float(results.get('break_even_monthly_revenue', NOT_APPLICABLE)):,.2f}"
    )
    lines.append("")
    lines.append(f"![Break-even chart]({charts['break_even'].name})")
    lines.append("")
    lines.append("## 6. Sensitivity Analysis")
    lines.append("")
    ranking = results.get("sensitivity_analysis", [])
    rows = [[rank + 1, name, f"{float(impact):.2%}"] for rank, (name, impact) in enumerate(ranking)]
    lines.append(_md_table(["Rank", "Factor (+/-10%)", "Net-profit impact"], rows or [["-", "-", "-"]]))
    lines.append("")
    lines.append(f"![Sensitivity ranking]({charts['sensitivity'].name})")
    lines.append("")
    lines.append("## 7. Improvement Suggestions")
    lines.append("")
    for index, suggestion in enumerate(results.get("suggestions", []), start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")
    lines.append("## 8. Conclusion")
    lines.append("")
    lines.append(_verdict(results))
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write a Markdown feasibility report with charts and return the report path.

    analysis_results is the analyze_costs_and_profits dict, with or without the
    perform_sensitivity_analysis keys merged in. The break-even chart is written
    to EVALUATION_DIR / f"{project.name}_break_even_chart.png".
    """
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    results = dict(analysis_results)
    if "suggestions" not in results or "sensitivity_analysis" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)
    charts = {
        "break_even": EVALUATION_DIR / f"{project.name}_break_even_chart.png",
        "sensitivity": EVALUATION_DIR / f"{project.name}_sensitivity_chart.png",
        "volume": EVALUATION_DIR / f"{project.name}_volume_curve.png",
    }
    _plot_break_even_chart(results, charts["break_even"])
    _plot_sensitivity_chart(results.get("sensitivity_analysis", []), charts["sensitivity"])
    _plot_volume_curve(prediction, charts["volume"])

    markdown = _build_markdown(project, results, prediction, charts)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
