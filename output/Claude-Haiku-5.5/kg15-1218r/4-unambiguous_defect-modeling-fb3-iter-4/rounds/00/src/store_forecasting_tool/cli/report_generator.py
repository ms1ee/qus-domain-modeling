"""Feasibility report generation in Markdown, with a break-even chart."""
from __future__ import annotations

import datetime as _dt
from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    BREAK_EVEN_UNREACHABLE,
    NEVER_PAYS_BACK_MONTHS,
    OPERATING_DAYS_PER_MONTH,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.benchmarks import BENCHMARKS  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _complete_results(project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Fill in any missing analysis keys so the report is always complete."""
    results = dict(analysis_results)
    if "break_even_scenarios" not in results or "cost_items" not in results:
        base = analyze_costs_and_profits(project, predict_daily_orders(project))
        results = {**base, **results}
    if "suggestions" not in results or "sensitivity_analysis" not in results:
        results.update(perform_sensitivity_analysis(project, results))
    return results


def _fmt(value: float, digits: int = 2) -> str:
    return f"{float(value):,.{digits}f}"


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _draw_break_even_chart(project, results: Dict[str, Any], path: Path) -> None:
    scenarios = results["break_even_scenarios"]
    volumes = [s["orderVolume"] for s in scenarios]
    revenues = [s["totalRevenue"] for s in scenarios]
    costs = [s["totalCost"] for s in scenarios]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(volumes, revenues, marker="o", label="Monthly revenue")
    ax.plot(volumes, costs, marker="s", label="Monthly total cost")

    break_even = float(results.get("break_even_daily_orders", BREAK_EVEN_UNREACHABLE))
    if break_even < BREAK_EVEN_UNREACHABLE:
        price = float(results["avg_item_price"])
        break_even_revenue = break_even * OPERATING_DAYS_PER_MONTH * price
        ax.axvline(break_even, linestyle="--", color="gray",
                   label=f"Break-even: {break_even:.1f} orders/day")
        ax.scatter([break_even], [break_even_revenue], color="red", zorder=5)

    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def generate_md_report(project, analysis_results: Dict[str, Any]) -> str:
    """Write a feasibility report in Markdown and return the path of the written file.

    The break-even chart is written to EVALUATION_DIR / f"{project.name}_break_even_chart.png".
    """
    results = _complete_results(project, analysis_results)
    prediction = predict_daily_orders(project)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    chart_name = f"{project.name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    _draw_break_even_chart(project, results, chart_path)

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    generated_at = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    payback = float(results["payback_period_months"])
    payback_text = "not reached" if payback >= NEVER_PAYS_BACK_MONTHS else f"{payback:.2f}"
    break_even = float(results.get("break_even_daily_orders", 0.0))
    break_even_text = "unreachable" if break_even >= BREAK_EVEN_UNREACHABLE else f"{break_even:.2f}"

    lines: List[str] = []
    lines.append(f"# Store Feasibility Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {generated_at}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines += _table(
        ["Item", "Value"],
        [
            ["City", project.city or "-"],
            ["Region / area", project.area or "-"],
            ["Business district type", project.business_circle_type or "-"],
            ["Location (lon, lat)", f"{project.longitude:.4f}, {project.latitude:.4f}"],
            ["Location type used in forecast", prediction["location_type"]],
            ["Initial investment (CNY)", _fmt(project.initial_investment)],
        ],
    )
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    gm_bench = BENCHMARKS["gross_profit_margin"].value
    pb_bench = BENCHMARKS["payback_period_months"].value
    lines += _table(
        ["KPI", "Value", "Unit", "Benchmark"],
        [
            ["Average daily order volume", _fmt(results["predicted_daily_orders"]), "orders/day", "-"],
            ["Customer unit price (after subsidy)", _fmt(results["avg_item_price"]), "CNY", "-"],
            ["Gross profit margin", _fmt(results["gross_profit_margin"]), "%", f">= {gm_bench:.0f}%"],
            ["Net profit", _fmt(results["net_profit"]), "CNY / month", "> 0"],
            ["Payback period", payback_text, "months", f"<= {pb_bench:.0f}"],
        ],
    )
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    lines += _table(
        ["Stage", "Value"],
        [
            ["Exposure (daily customers x location factor)", _fmt(prediction["exposure"])],
            ["Category match score", _fmt(prediction["category_match"], 4)],
            ["In-store conversion rate", _fmt(prediction["in_store_conversion"], 4)],
            ["Platform subsidy rate", _fmt(prediction["platform_subsidy_rate"] * 100, 2) + "%"],
            ["Price elasticity coefficient", _fmt(prediction["price_elasticity"])],
            ["Order conversion rate", _fmt(prediction["order_conversion"], 4)],
            ["Category influence factor", _fmt(prediction["category_influence_factor"])],
            ["Average daily orders", _fmt(prediction["predicted_daily_orders"])],
        ],
    )
    lines.append("")
    lines.append(f"Decomposition method: {prediction['decomposition_method']}")
    lines.append("")
    lines += _table(
        ["Period", "Multiplier", "Daily orders"],
        [
            ["Weekday", _fmt(prediction["weekday_multiplier"], 4), _fmt(prediction["weekday_orders"])],
            ["Weekend", _fmt(prediction["weekend_multiplier"], 4), _fmt(prediction["weekend_orders"])],
            ["Holiday", _fmt(prediction["holiday_multiplier"], 4), _fmt(prediction["holiday_orders"])],
        ],
    )
    lines.append("")
    lines += _table(
        ["Day of week", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        [["Curve"] + [f"{c:.4f}" for c in prediction["weekly_curve"]]],
    )
    lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    lines += _table(
        ["Cost item", "Monthly amount (CNY)", "Behaviour", "Type"],
        [[c["name"], _fmt(c["monthly_amount"]), c["behavior"], c["type"]] for c in results["cost_items"]],
    )
    lines.append("")
    if results.get("tier_notes"):
        lines.append("Tiered cost structure applied:")
        for note in results["tier_notes"]:
            lines.append(f"- {note}")
        lines.append("")

    lines.append("## 5. Contribution Margin")
    lines.append("")
    lines += _table(
        ["Metric", "Value"],
        [
            ["Unit contribution (CNY per order)", _fmt(results["unit_contribution"])],
            ["Contribution margin ratio", _fmt(results["contribution_margin_ratio"] * 100) + "%"],
            ["Monthly revenue (CNY)", _fmt(results["monthly_revenue"])],
            ["Monthly variable cost (CNY)", _fmt(results["monthly_variable_cost"])],
            ["Monthly fixed cost (CNY)", _fmt(results["monthly_fixed_cost"])],
        ],
    )
    lines.append("")

    lines.append("## 6. Break-even Analysis")
    lines.append("")
    lines.append(f"Break-even average daily orders: {break_even_text}")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")
    lines += _table(
        ["Order volume (orders/day)", "Monthly revenue (CNY)", "Monthly total cost (CNY)"],
        [[_fmt(s["orderVolume"]), _fmt(s["totalRevenue"]), _fmt(s["totalCost"])]
         for s in results["break_even_scenarios"]],
    )
    lines.append("")

    lines.append("## 7. Sensitivity Ranking")
    lines.append("")
    lines += _table(
        ["Rank", "Factor", "Sensitivity score (+/-10% change)"],
        [[i + 1, name, f"{score:.4f}"] for i, (name, score) in enumerate(results["sensitivity_analysis"])],
    )
    lines.append("")

    lines.append("## 8. Improvement Suggestions")
    lines.append("")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")

    lines.append("## 9. Validation Notes")
    lines.append("")
    messages = project.validate()
    if messages:
        for message in messages:
            lines.append(f"- {message}")
    else:
        lines.append("- All inputs passed range and consistency checks.")
    lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
