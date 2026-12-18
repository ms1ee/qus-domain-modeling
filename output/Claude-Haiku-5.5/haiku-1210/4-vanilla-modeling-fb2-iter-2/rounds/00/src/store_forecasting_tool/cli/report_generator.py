"""Markdown feasibility report with break-even, volume and sensitivity charts."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple
from urllib.parse import quote

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.validation import compare_with_benchmarks  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
INF = float("inf")


def _finite(value: float) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def _money(value: float) -> str:
    return f"{value:,.0f}"


def _months(value: float) -> str:
    return f"{value:.1f} months" if _finite(value) else "Never (no payback)"


def _plot_break_even(project: object, analysis: Dict[str, object], path: Path) -> None:
    price = float(analysis["avg_item_price"])
    var_rate = float(analysis["variable_cost_rate"])
    fixed = float(analysis["monthly_fixed_cost"])
    daily = float(analysis["predicted_daily_orders"])
    be = float(analysis["break_even_daily_orders"])

    xmax = max(daily * 2.0, 10.0)
    if _finite(be):
        xmax = max(xmax, be * 1.5)
    xs = np.linspace(0.0, xmax, 120)
    revenue = xs * DAYS_PER_MONTH * price
    cost = fixed + revenue * var_rate

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Total revenue", color="tab:blue")
    ax.plot(xs, cost, label="Total cost", color="tab:orange")
    if _finite(be):
        ax.scatter([be], [be * DAYS_PER_MONTH * price], color="red", zorder=5,
                   label=f"Break-even ({be:.0f} orders/day)")
    ax.scatter([daily], [daily * DAYS_PER_MONTH * price], marker="x", s=80, color="green", zorder=5,
               label=f"Predicted volume ({daily:.0f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis - {project.name}")  # type: ignore[attr-defined]
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_volume(project: object, prediction: Dict[str, object], path: Path) -> None:
    profile = prediction["weekly_profile"]  # type: ignore[index]
    labels = list(profile.keys())  # type: ignore[union-attr]
    values = list(profile.values())  # type: ignore[union-attr]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(labels, values, color="tab:blue", alpha=0.8)
    ax.set_xlabel("Day of week")
    ax.set_ylabel("Forecast daily orders")
    ax.set_title(f"Order volume fluctuation - {project.name}")  # type: ignore[attr-defined]
    ax.grid(True, axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_sensitivity(impacts: List[Tuple[str, float]], project: object, path: Path) -> None:
    names = [n for n, _ in impacts][::-1]
    values = [v for _, v in impacts][::-1]
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.barh(names, values, color="tab:purple", alpha=0.8)
    ax.set_xlabel("Change in monthly net profit for +10% change")
    ax.set_title(f"Sensitivity ranking - {project.name}")  # type: ignore[attr-defined]
    ax.grid(True, axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _md_table(headers: List[str], rows: List[List[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return lines


def _render_markdown(project: object, analysis: Dict[str, object], prediction: Dict[str, object],
                     image_names: Dict[str, str]) -> str:
    p = project  # type: ignore[assignment]
    out: List[str] = []
    add = out.append
    add(f"# Store Feasibility Report: {p.name}")  # type: ignore[attr-defined]
    add("")
    add(f"*Generated at {datetime.now():%Y-%m-%d %H:%M:%S}*")
    add("")

    add("## 1. Project Overview")
    add("")
    overview = [
        ["City", str(p.city)],  # type: ignore[attr-defined]
        ["Region", str(p.area)],  # type: ignore[attr-defined]
        ["Business district type", str(p.business_circle_type)],  # type: ignore[attr-defined]
        ["Coordinates (lat, lon)", f"{p.latitude:.4f}, {p.longitude:.4f}"],  # type: ignore[attr-defined]
        ["List average item price", f"{p.avg_item_price:.2f}"],  # type: ignore[attr-defined]
        ["Daily customer traffic", f"{p.daily_customers:.0f}"],  # type: ignore[attr-defined]
        ["Initial investment", _money(p.initial_investment)],  # type: ignore[attr-defined]
        ["Platform subsidy rate", f"{p.subsidy_rate:.1%}"],  # type: ignore[attr-defined]
        ["Price elasticity coefficient", f"{p.price_elasticity:.2f}"],  # type: ignore[attr-defined]
        ["Category influence factor", f"{p.category_influence:.2f}"],  # type: ignore[attr-defined]
    ]
    out.extend(_md_table(["Item", "Value"], overview))
    add("")
    add("### Category composition")
    add("")
    out.extend(_md_table(["Category", "Proportion"],
                         [[k, f"{v:.1%}"] for k, v in p.categories.items()]))  # type: ignore[attr-defined]
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    kpis = [
        ["Average daily order volume", f"{analysis['predicted_daily_orders']:.1f} orders"],
        ["Customer unit price (after subsidy)", f"{analysis['avg_item_price']:.2f}"],
        ["Gross profit margin", f"{analysis['gross_profit_margin']:.1%}"],
        ["Net profit (monthly)", _money(analysis["net_profit"])],  # type: ignore[arg-type]
        ["Payback period", _months(analysis["payback_period_months"])],  # type: ignore[arg-type]
    ]
    out.extend(_md_table(["KPI", "Value"], kpis))
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    funnel = [
        ["Exposure (location factor applied)", f"{prediction['exposures']:.1f}"],
        ["In-store conversion rate (category match)", f"{prediction['in_store_conversion_rate']:.1%}"],
        ["Order conversion rate (price sensitivity)", f"{prediction['order_conversion_rate']:.1%}"],
        ["Subsidy volume uplift", f"{prediction['subsidy_volume_uplift']:.3f}"],
        ["Average daily orders", f"{prediction['average_daily_orders']:.1f}"],
    ]
    out.extend(_md_table(["Stage", "Value"], funnel))
    add("")
    curves = prediction["fluctuation_curves"]  # type: ignore[index]
    out.extend(_md_table(["Period", "Daily orders"],
                         [[k.capitalize(), f"{v:.1f}"] for k, v in curves.items()]))  # type: ignore[union-attr]
    add("")
    add(f"Decomposition method: {prediction['decomposition_method']}.")
    add("")
    add(f"![Order volume fluctuation]({quote(image_names['volume'])})")
    add("")

    add("## 4. Cost Structure")
    add("")
    breakdown = analysis["cost_breakdown"]  # type: ignore[index]
    cost_rows = [[k.replace("_", " ").capitalize(), _money(v)] for k, v in breakdown.items()]  # type: ignore[union-attr]
    cost_rows += [
        ["Monthly revenue", _money(analysis["monthly_revenue"])],  # type: ignore[arg-type]
        ["Total variable cost", _money(analysis["monthly_variable_cost"])],  # type: ignore[arg-type]
        ["Total fixed cost", _money(analysis["monthly_fixed_cost"])],  # type: ignore[arg-type]
        ["Net profit", _money(analysis["net_profit"])],  # type: ignore[arg-type]
    ]
    out.extend(_md_table(["Item", "Monthly amount"], cost_rows))
    add("")
    add(f"Contribution per order: {analysis['contribution_per_order']:.2f} "
        f"(contribution margin rate {analysis['contribution_margin_rate']:.1%}).")
    add("")
    add("Applied tiered cost rules:")
    tiers = analysis["applied_tier_rules"] or ["None"]  # type: ignore[index]
    for tier in tiers:  # type: ignore[union-attr]
        add(f"- {tier}")
    add("")
    add("Contribution by category (unit contribution per order):")
    add("")
    out.extend(_md_table(["Category", "Unit contribution"],
                         [[k, f"{v:.2f}"] for k, v in analysis["category_contributions"].items()]))  # type: ignore[union-attr]
    add("")

    add("## 5. Break-even Analysis (Cost-Volume-Profit)")
    add("")
    be = float(analysis["break_even_daily_orders"])  # type: ignore[arg-type]
    add(f"Break-even volume: {be:.1f} orders/day" if _finite(be)
        else "Break-even volume: not reachable (non-positive unit contribution)")
    if _finite(analysis["break_even_revenue"]):  # type: ignore[arg-type]
        add(f"Break-even monthly revenue: {_money(analysis['break_even_revenue'])}")  # type: ignore[arg-type]
    add("")
    daily = float(analysis["predicted_daily_orders"])  # type: ignore[arg-type]
    price = float(analysis["avg_item_price"])  # type: ignore[arg-type]
    var_rate = float(analysis["variable_cost_rate"])  # type: ignore[arg-type]
    fixed = float(analysis["monthly_fixed_cost"])  # type: ignore[arg-type]
    scenario_rows = []
    for factor in (0.5, 0.75, 1.0, 1.25, 1.5):
        volume = daily * factor
        revenue = volume * DAYS_PER_MONTH * price
        total_cost = fixed + revenue * var_rate
        scenario_rows.append([f"{volume:.1f}", _money(revenue), _money(total_cost),
                              _money(revenue - total_cost)])
    out.extend(_md_table(["Daily orders", "Total revenue", "Total cost", "Profit"], scenario_rows))
    add("")
    add(f"![Break-even chart]({quote(image_names['break_even'])})")
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    impacts = analysis["sensitivity_analysis"]  # type: ignore[index]
    out.extend(_md_table(
        ["Rank", "Factor", "Impact on monthly net profit (+10% change)"],
        [[str(i + 1), name, _money(value)] for i, (name, value) in enumerate(impacts)],  # type: ignore[union-attr]
    ))
    add("")
    add("Top profitability drivers:")
    for name, _ in impacts[:3]:  # type: ignore[index]
        add(f"- {name}")
    add("")
    add(f"![Sensitivity ranking]({quote(image_names['sensitivity'])})")
    add("")

    add("## 7. Industry Benchmark Comparison")
    add("")
    metrics = {
        "ingredient_cost_ratio": p.ingredient_cost_ratio,  # type: ignore[attr-defined]
        "packaging_cost_ratio": p.packaging_cost_ratio,  # type: ignore[attr-defined]
        "commission_rate": p.commission_rate,  # type: ignore[attr-defined]
        "platform_fee_rate": p.platform_fee_rate,  # type: ignore[attr-defined]
        "conversion_rate": p.conversion_rate,  # type: ignore[attr-defined]
        "gross_profit_margin": analysis["gross_profit_margin"],
        "labor_cost_ratio": analysis["labor_cost_ratio"],
        "rent_cost_ratio": analysis["rent_cost_ratio"],
        "payback_period_months": analysis["payback_period_months"],
    }
    bench_rows = []
    for row in compare_with_benchmarks(metrics):
        if row["unit"] == "ratio":
            v, b = f"{row['value']:.1%}", f"{row['benchmark']:.1%}"
        else:
            v, b = f"{row['value']:.1f}", f"{row['benchmark']:.1f}"
        bench_rows.append([str(row["metric"]), v, b, str(row["status"])])
    out.extend(_md_table(["Metric", "Store", "Benchmark", "Status"], bench_rows))
    add("")

    add("## 8. Improvement Suggestions")
    add("")
    for i, tip in enumerate(analysis["suggestions"], start=1):  # type: ignore[union-attr]
        add(f"{i}. {tip}")
    add("")
    return "\n".join(out)


def generate_md_report(project, analysis_results) -> str:
    """Write the Markdown feasibility report and its charts; return the .md path."""
    analysis = dict(analysis_results)
    if "suggestions" not in analysis or "sensitivity_analysis" not in analysis:
        analysis.update(perform_sensitivity_analysis(project, analysis))

    prediction = predict_daily_orders(project)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    break_even_name = f"{project.name}_break_even_chart.png"
    volume_name = f"{project.name}_volume_curve.png"
    sensitivity_name = f"{project.name}_sensitivity_chart.png"

    _plot_break_even(project, analysis, EVALUATION_DIR / break_even_name)
    _plot_volume(project, prediction, EVALUATION_DIR / volume_name)
    _plot_sensitivity(analysis["sensitivity_analysis"], project, EVALUATION_DIR / sensitivity_name)  # type: ignore[arg-type]

    markdown = _render_markdown(
        project,
        analysis,
        prediction,
        {"break_even": break_even_name, "volume": volume_name, "sensitivity": sensitivity_name},
    )
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
