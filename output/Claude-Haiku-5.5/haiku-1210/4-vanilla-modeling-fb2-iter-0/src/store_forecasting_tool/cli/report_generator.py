"""Markdown feasibility report generation with break-even (CVP) and supporting charts."""
from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import DAYS_PER_MONTH, perform_sensitivity_analysis  # noqa: E402
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _fmt_num(value: Any, digits: int = 2) -> str:
    if value is None:
        return "N/A"
    number = float(value)
    if math.isinf(number):
        return "never"
    return f"{number:,.{digits}f}"


def _fmt_pct(value: Any) -> str:
    number = float(value)
    if math.isinf(number):
        return "N/A"
    return f"{number * 100:.1f}%"


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _plot_break_even(project: Any, results: Mapping[str, Any], path: Path) -> Path:
    price = float(results["avg_item_price"])
    variable_unit = float(results["unit_variable_cost"])
    fixed = float(results["monthly_fixed_costs"])
    daily = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    finite_be = not math.isinf(break_even)

    upper = max(daily * 2.0, (break_even if finite_be else daily) * 1.5, 10.0)
    xs = [upper * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    total_cost = [x * DAYS_PER_MONTH * variable_unit + fixed for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, color="tab:blue", label="Revenue")
    ax.plot(xs, total_cost, color="tab:orange", label="Total cost (fixed + variable)")
    if finite_be:
        ax.axvline(break_even, linestyle="--", color="gray", linewidth=1)
        ax.scatter([break_even], [break_even * DAYS_PER_MONTH * price], color="red", zorder=5,
                   label=f"Break-even ({break_even:.1f} orders/day)")
    ax.scatter([daily], [daily * DAYS_PER_MONTH * price], color="green", zorder=5,
               label=f"Forecast ({daily:.1f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Cost-Volume-Profit analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _plot_volume_curves(curves: Mapping[str, Sequence[float]], path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 5))
    for period_type, volumes in curves.items():
        ax.plot(range(1, len(volumes) + 1), list(volumes), marker="o", label=period_type.capitalize())
    ax.set_xlabel("Day within period")
    ax.set_ylabel("Daily order volume")
    ax.set_title("Order volume fluctuation curves")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _plot_sensitivity(impacts: Sequence[Tuple[str, float]], path: Path) -> Path:
    labels = [label for label, _ in reversed(list(impacts))]
    values = [value for _, value in reversed(list(impacts))]
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.barh(labels, values, color="tab:purple")
    ax.set_xlabel("Net profit swing for a ±10% change")
    ax.set_title("Sensitivity ranking")
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _build_markdown(project: Any, results: Mapping[str, Any], prediction: Mapping[str, Any],
                    images: Mapping[str, str]) -> str:
    daily = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    payback = float(results["payback_period_months"])
    safety = (daily - break_even) / daily if daily > 0 and not math.isinf(break_even) else None
    impacts = list(results.get("sensitivity_analysis", []))
    suggestions = list(results.get("suggestions", []))

    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"_Generated at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}_")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.extend(_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Longitude / Latitude", f"{project.longitude:.5f} / {project.latitude:.5f}"],
            ["Average list price", _fmt_num(project.avg_item_price)],
            ["Initial investment", _fmt_num(project.initial_investment, 0)],
        ],
    ))
    lines.append("")
    lines.append("Category composition:")
    lines.append("")
    lines.extend(_table(["Category", "Proportion"],
                        [[name, _fmt_pct(ratio)] for name, ratio in project.categories.items()]))
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.extend(_table(
        ["KPI", "Value"],
        [
            ["Average daily order volume", _fmt_num(daily, 1)],
            ["Customer unit price (after platform subsidy)", _fmt_num(results["avg_item_price"])],
            ["Gross profit margin", _fmt_pct(results["gross_profit_margin"])],
            ["Monthly net profit", _fmt_num(results["net_profit"], 0)],
            ["Payback period (months)", _fmt_num(payback, 1) if not math.isinf(payback) else "never"],
            ["Break-even daily orders", _fmt_num(break_even, 1)],
            ["Safety margin", _fmt_pct(safety) if safety is not None else "N/A"],
        ],
    ))
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.extend(_table(
        ["Forecast step", "Value"],
        [
            ["Location exposure rate", _fmt_pct(prediction["exposure_rate"])],
            ["In-store conversion rate (category match)", _fmt_pct(prediction["in_store_conversion_rate"])],
            ["Order conversion rate (price elasticity)", _fmt_pct(prediction["order_conversion_rate"])],
            ["Platform subsidy rate", _fmt_pct(prediction["platform_subsidy_rate"])],
            ["Price elasticity coefficient", _fmt_num(prediction["price_elasticity_coefficient"])],
            ["Category influence factor", _fmt_num(prediction["category_influence_factor"])],
        ],
    ))
    lines.append("")
    lines.append("Order volume fluctuation curves (STL-decomposed day-of-week profile):")
    lines.append("")
    curve_rows = []
    for period_type, volumes in prediction["volume_curves"].items():
        curve_rows.append([period_type, ", ".join(_fmt_num(v, 1) for v in volumes)])
    lines.extend(_table(["Period type", "Daily order volumes"], curve_rows))
    lines.append("")
    lines.append(f"![Order volume curves]({images['volume']})")
    lines.append("")

    lines.append("## 4. Cost Structure and Contribution Margin")
    lines.extend(_table(
        ["Cost item", "Type", "Monthly amount"],
        [[item["name"], item["cost_type"], _fmt_num(item["amount"], 0)] for item in results["cost_items"]],
    ))
    lines.append("")
    lines.extend(_table(
        ["Unit economics", "Value"],
        [
            ["Unit variable cost", _fmt_num(results["unit_variable_cost"])],
            ["Unit contribution", _fmt_num(results["unit_contribution"])],
            ["Contribution margin ratio", _fmt_pct(results["contribution_margin_ratio"])],
            ["Ingredient bulk discount applied", _fmt_pct(results["ingredient_discount"])],
            ["Delivery subsidy rebate applied", _fmt_pct(results["delivery_rebate"])],
        ],
    ))
    lines.append("")
    lines.extend(_table(
        ["Category", "Weighted unit contribution"],
        [[name, _fmt_num(value)] for name, value in results["category_contributions"].items()],
    ))
    lines.append("")

    lines.append("## 5. Break-even (Cost-Volume-Profit) Analysis")
    lines.append("")
    lines.append(f"![Break-even chart]({images['break_even']})")
    lines.append("")
    lines.append(f"- Break-even average daily orders: **{_fmt_num(break_even, 1)}**")
    lines.append(f"- Break-even monthly orders: **{_fmt_num(results['break_even_monthly_orders'], 0)}**")
    lines.append(f"- Forecast average daily orders: **{_fmt_num(daily, 1)}**")
    lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    lines.append(f"![Sensitivity ranking]({images['sensitivity']})")
    lines.append("")
    lines.extend(_table(
        ["Rank", "Factor", "Net profit swing (±10%)"],
        [[rank, label, _fmt_num(value, 0)] for rank, (label, value) in enumerate(impacts, start=1)],
    ))
    lines.append("")
    lines.append("Key factors affecting profitability (highest impact first):")
    lines.append("")
    for label, value in impacts[:3]:
        lines.append(f"- **{label}**: net profit swing of {_fmt_num(value, 0)}")
    lines.append("")

    lines.append("## 7. Improvement Suggestions")
    lines.append("")
    for index, suggestion in enumerate(suggestions, start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Any, analysis_results: Mapping[str, Any]) -> str:
    """Write a Markdown feasibility report with charts and return the path of the .md file.

    ``analysis_results`` is the dictionary from ``analyze_costs_and_profits``; the sensitivity
    keys are computed and merged in when they are missing.
    The break-even chart is written to EVALUATION_DIR / f"{project.name}_break_even_chart.png".
    """
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    name = project.name
    break_even_png = EVALUATION_DIR / f"{name}_break_even_chart.png"
    volume_png = EVALUATION_DIR / f"{name}_volume_curves.png"
    sensitivity_png = EVALUATION_DIR / f"{name}_sensitivity_chart.png"

    _plot_break_even(project, results, break_even_png)
    _plot_volume_curves(prediction["volume_curves"], volume_png)
    _plot_sensitivity(results["sensitivity_analysis"], sensitivity_png)

    images = {
        "break_even": break_even_png.name,
        "volume": volume_png.name,
        "sensitivity": sensitivity_png.name,
    }
    markdown = _build_markdown(project, results, prediction, images)

    md_path = EVALUATION_DIR / f"{name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
