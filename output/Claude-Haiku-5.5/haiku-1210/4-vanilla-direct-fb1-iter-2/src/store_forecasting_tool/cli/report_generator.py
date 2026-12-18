"""Markdown feasibility report generation with break-even and sensitivity charts."""

from __future__ import annotations

import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    BREAK_EVEN_CAP_ORDERS,
    DAYS_PER_MONTH,
    analyze_costs_and_profits,
    calculate_monthly_financials,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _file_stem(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]', "_", str(name)).strip()
    return cleaned or "project"


def _plot_break_even(project: Project, full: dict, path: Path) -> None:
    predicted = float(full["predicted_daily_orders"])
    break_even = float(full["break_even_daily_orders"])

    upper = max(predicted * 2.0, 50.0)
    if break_even < BREAK_EVEN_CAP_ORDERS:
        upper = max(upper, break_even * 1.3)
    volumes = [upper * i / 60.0 for i in range(61)]

    revenues: list[float] = []
    costs: list[float] = []
    fixed: list[float] = []
    for volume in volumes:
        financials = calculate_monthly_financials(project, volume)
        revenues.append(financials["monthly_revenue"])
        costs.append(financials["total_cost"])
        fixed.append(financials["fixed_cost"])

    forecast = calculate_monthly_financials(project, predicted)

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(volumes, revenues, label="Revenue", color="tab:green")
    ax.plot(volumes, costs, label="Total cost", color="tab:red")
    ax.plot(volumes, fixed, label="Fixed cost", color="tab:gray", linestyle="--")
    if break_even < BREAK_EVEN_CAP_ORDERS:
        ax.axvline(
            break_even,
            color="tab:blue",
            linestyle=":",
            label=f"Break-even: {break_even:.1f} orders/day",
        )
    ax.scatter(
        [predicted],
        [forecast["monthly_revenue"]],
        color="black",
        zorder=5,
        label=f"Forecast: {predicted:.1f} orders/day",
    )
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel(f"Monthly amount ({DAYS_PER_MONTH}-day month)")
    ax.set_title(f"Cost-Volume-Profit analysis: {project.name}")
    ax.legend(loc="upper left")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_sensitivity(ranking: list[tuple[str, float]], path: Path) -> None:
    names = [item[0] for item in ranking][::-1]
    values = [item[1] for item in ranking][::-1]
    fig, ax = plt.subplots(figsize=(8, 5.5))
    ax.barh(names, values, color="tab:orange")
    ax.set_xlabel("Net profit swing for a +/-10% change (per month)")
    ax.set_title("Sensitivity ranking of profit drivers")
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_weekly_curve(project: Project, prediction: dict, path: Path) -> None:
    labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    curve = prediction["weekly_curve"]
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar(labels, curve, color="tab:blue")
    ax.set_ylabel("Predicted daily orders")
    ax.set_title(f"Weekly order fluctuation curve: {project.name}")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _table(rows: list[tuple[str, str]], headers: tuple[str, str] = ("Item", "Value")) -> str:
    lines = [f"| {headers[0]} | {headers[1]} |", "| --- | --- |"]
    lines.extend(f"| {key} | {value} |" for key, value in rows)
    return "\n".join(lines)


def _money(value: float) -> str:
    return f"{value:,.2f}"


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a Markdown feasibility report and its charts; return the report path."""
    prediction = predict_daily_orders(project)
    full = {
        **analyze_costs_and_profits(project, prediction),
        **(analysis_results or {}),
    }
    sensitivity = perform_sensitivity_analysis(project, full)
    ranking = sensitivity["sensitivity_analysis"]
    suggestions = sensitivity["suggestions"]

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    stem = _file_stem(project.name)
    break_even_chart = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    sensitivity_chart = EVALUATION_DIR / f"{stem}_sensitivity_chart.png"
    weekly_chart = EVALUATION_DIR / f"{stem}_weekly_curve_chart.png"
    report_path = EVALUATION_DIR / f"{stem}_feasibility_report.md"

    _plot_break_even(project, full, break_even_chart)
    _plot_sensitivity(ranking, sensitivity_chart)
    _plot_weekly_curve(project, prediction, weekly_chart)

    break_even = full["break_even_daily_orders"]
    break_even_text = (
        f"{break_even:.2f}" if break_even < BREAK_EVEN_CAP_ORDERS else "not reached (unit contribution <= 0)"
    )
    payback = full["payback_period_months"]
    payback_text = f"{payback:.1f} months" + (" (not recovered within cap)" if payback >= 999.0 else "")

    breakdown = full.get("cost_breakdown", {})
    fixed = breakdown.get("fixed", {})
    variable = breakdown.get("variable", {})
    categories = full.get("category_contribution", {})
    top_factors = ranking[:3]

    lines: list[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append("## 1. Project Profile")
    lines.append("")
    lines.append(_table([
        ("Project name", project.name),
        ("City", project.city or "-"),
        ("Region / area", project.area or "-"),
        ("Business district type", project.business_circle_type),
        ("Longitude / latitude", f"{project.longitude}, {project.latitude}"),
        ("Initial investment", _money(project.initial_investment)),
    ]))
    lines.append("")
    lines.append("### Category composition")
    lines.append("")
    lines.append(_table(
        [(name, f"{ratio:.1%}") for name, ratio in project.categories.items()],
        ("Category", "Share"),
    ))
    lines.append("")
    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append(_table([
        ("Average daily orders", f"{full['predicted_daily_orders']:.2f}"),
        ("Average item price", _money(full["avg_item_price"])),
        ("Customer unit price (after subsidy)", _money(full["customer_unit_price"])),
        ("Gross profit margin", f"{full['gross_profit_margin']:.2%}"),
        ("Monthly net profit", _money(full["net_profit"])),
        ("Payback period", payback_text),
        ("Break-even daily orders", break_even_text),
        ("Safety margin over break-even", f"{full.get('safety_margin_ratio', 0.0):.2%}"),
    ]))
    lines.append("")
    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    lines.append(_table([
        ("Exposure (location-adjusted traffic)", f"{prediction['exposure']:.2f}"),
        ("Location factor", f"{prediction['location_factor']:.2f}"),
        ("In-store conversion rate (category-adjusted)", f"{prediction['in_store_conversion']:.4f}"),
        ("Order conversion rate (price-adjusted)", f"{prediction['order_conversion']:.4f}"),
        ("Platform subsidy rate", f"{prediction['platform_subsidy_rate']:.2%}"),
        ("Price elasticity coefficient", f"{prediction['price_elasticity']:.2f}"),
        ("Subsidy demand multiplier", f"{prediction['subsidy_multiplier']:.4f}"),
        ("Category influence factor", f"{prediction['category_influence_factor']:.2f}"),
        ("Predicted average daily orders", f"{prediction['predicted_daily_orders']:.2f}"),
    ]))
    lines.append("")
    lines.append("### Time-period order curves")
    lines.append("")
    lines.append(_table([
        ("Weekday (average daily orders)", f"{prediction['period_orders']['weekday']:.2f}"),
        ("Weekend (average daily orders)", f"{prediction['period_orders']['weekend']:.2f}"),
        ("Holiday (daily orders)", f"{prediction['period_orders']['holiday']:.2f}"),
        ("Holiday uplift (STL)", f"{prediction['holiday_uplift']:.3f}"),
    ]))
    lines.append("")
    lines.append(_table(
        [(label, f"{value:.2f}") for label, value in zip(
            ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], prediction["weekly_curve"]
        )],
        ("Weekday", "Predicted orders"),
    ))
    lines.append("")
    lines.append("## 4. Cost Structure")
    lines.append("")
    lines.append(_table([
        ("Monthly revenue", _money(full["monthly_revenue"])),
        ("Fixed cost - rent", _money(fixed.get("rent", 0.0))),
        ("Fixed cost - labor", _money(fixed.get("labor", 0.0))),
        ("Fixed cost - marketing", _money(fixed.get("marketing", 0.0))),
        ("Fixed cost - equipment depreciation", _money(fixed.get("equipment_depreciation", 0.0))),
        ("Variable cost - ingredients", _money(variable.get("ingredient", 0.0))),
        ("Variable cost - packaging", _money(variable.get("packaging", 0.0))),
        ("Variable cost - platform commission", _money(variable.get("platform_commission", 0.0))),
        ("Variable cost - platform fee", _money(variable.get("platform_fee", 0.0))),
        ("Delivery subsidy income", _money(full.get("monthly_delivery_subsidy_income", 0.0))),
        ("Unit variable cost per order", _money(full.get("unit_variable_cost", 0.0))),
        ("Unit contribution per order", _money(full.get("unit_contribution", 0.0))),
        ("Contribution margin ratio", f"{full.get('contribution_margin_ratio', 0.0):.2%}"),
    ]))
    lines.append("")
    if categories:
        lines.append("### Category unit contribution")
        lines.append("")
        lines.append(_table(
            [(name, _money(value)) for name, value in categories.items()],
            ("Category", "Unit contribution"),
        ))
        lines.append("")
    lines.append("## 5. Break-even (Cost-Volume-Profit) Analysis")
    lines.append("")
    lines.append(
        f"Break-even volume is **{break_even_text}** orders per day against a forecast of "
        f"**{full['predicted_daily_orders']:.2f}** orders per day."
    )
    lines.append("")
    lines.append(f"![Break-even chart]({break_even_chart.name})")
    lines.append("")
    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    lines.append(_table(
        [(f"{index + 1}. {name}", _money(value)) for index, (name, value) in enumerate(ranking)],
        ("Factor (ranked by impact)", "Net profit swing (+/-10%)"),
    ))
    lines.append("")
    lines.append("### Key factors affecting profitability")
    lines.append("")
    for name, value in top_factors:
        lines.append(f"- **{name}**: profit swing of {_money(value)} per month for a 10% change")
    lines.append("")
    lines.append(f"![Sensitivity chart]({sensitivity_chart.name})")
    lines.append("")
    lines.append("## 7. Improvement Suggestions")
    lines.append("")
    for index, text in enumerate(suggestions, start=1):
        lines.append(f"{index}. {text}")
    lines.append("")
    lines.append("## 8. Order Fluctuation Chart")
    lines.append("")
    lines.append(f"![Weekly order curve]({weekly_chart.name})")
    lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
