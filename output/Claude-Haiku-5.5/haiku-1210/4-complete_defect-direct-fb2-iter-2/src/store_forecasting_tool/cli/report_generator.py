"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    SCENARIO_SCALES,
    UNREACHABLE_BREAK_EVEN,
    compute_financials,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402

# src/store_forecasting_tool/cli/report_generator.py -> <task root>/evaluation
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _build_scenarios(project: Project, results: Dict[str, Any]) -> List[Dict[str, float]]:
    unit_price = float(results["avg_item_price"])
    base_orders = float(results["predicted_daily_orders"])
    rows = []
    for scale in SCENARIO_SCALES:
        daily = base_orders * scale
        fin = compute_financials(project, daily, unit_price)
        rows.append(
            {
                "scale": scale,
                "daily_orders": daily,
                "monthly_revenue": fin["monthly_revenue"],
                "gross_profit_margin": fin["gross_profit_margin"],
                "net_profit": fin["net_profit"],
            }
        )
    return rows


def draw_break_even_chart(project: Project, results: Dict[str, Any]) -> str:
    """Draw revenue vs. total cost against monthly order volume and save as PNG."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    unit_price = float(results["avg_item_price"])
    fixed_total = float(results["monthly_fixed_cost_total"])
    variable_per_order = float(results["variable_cost_per_order"])
    monthly_orders = float(results["monthly_orders"])
    break_even = float(results["break_even_monthly_orders"])

    upper = max(monthly_orders * 1.6, 100.0)
    if break_even < UNREACHABLE_BREAK_EVEN and break_even * 1.3 > upper:
        upper = break_even * 1.3
    steps = 100
    xs = [upper * i / steps for i in range(steps + 1)]
    revenue = [x * unit_price for x in xs]
    total_cost = [fixed_total + x * variable_per_order for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Revenue", color="tab:blue")
    ax.plot(xs, total_cost, label="Total cost", color="tab:red")
    ax.axvline(monthly_orders, linestyle="--", color="gray", label="Forecast monthly orders")
    if break_even < UNREACHABLE_BREAK_EVEN and break_even <= upper:
        ax.scatter([break_even], [break_even * unit_price], color="black", zorder=5)
        ax.annotate(
            f"Break-even: {break_even:,.0f} orders/month",
            xy=(break_even, break_even * unit_price),
            xytext=(10, 15),
            textcoords="offset points",
        )
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.set_xlabel("Monthly orders")
    ax.set_ylabel("Amount per month")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()

    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return str(chart_path)


def _table(headers: List[str], rows: List[List[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return lines


def _render_markdown(
    project: Project,
    prediction: Dict[str, Any],
    results: Dict[str, Any],
    scenarios: List[Dict[str, float]],
    chart_name: str,
) -> str:
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"Generated: {datetime.now():%Y-%m-%d %H:%M}")
    add("")

    add("## 1. Store Profile")
    add("")
    lines += _table(
        ["Item", "Value"],
        [
            ["City", project.city or "-"],
            ["Region", project.area or "-"],
            ["Business district type", project.business_circle_type or "-"],
            ["Longitude", f"{project.longitude:.6f}"],
            ["Latitude", f"{project.latitude:.6f}"],
            ["Initial investment", f"{project.initial_investment:,.2f}"],
        ],
    )
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    payback = results["payback_period_months"]
    payback_text = (
        f"{payback:.1f} months"
        if results.get("payback_achievable", False)
        else "Not achieved within the model horizon"
    )
    lines += _table(
        ["KPI", "Value"],
        [
            ["Average daily orders", f"{results['predicted_daily_orders']:.1f}"],
            ["Customer unit price (after subsidy)", f"{results['avg_item_price']:.2f}"],
            ["Monthly revenue", f"{results['monthly_revenue']:,.2f}"],
            ["Gross profit margin", f"{results['gross_profit_margin']:.1%}"],
            ["Monthly net profit", f"{results['net_profit']:,.2f}"],
            ["Annual net profit", f"{results['annual_net_profit']:,.2f}"],
            ["Payback period", payback_text],
            ["Break-even daily orders", f"{results['break_even_daily_orders']:.1f}"],
            ["Safety margin", f"{results['safety_margin']:.1%}"],
        ],
    )
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    lines += _table(
        ["Stage", "Value"],
        [
            ["Exposure (daily)", f"{prediction['exposure']:.1f}"],
            ["Location factor", f"{prediction['location_factor']:.2f}"],
            ["Category match", f"{prediction['category_match']:.3f}"],
            ["Category influence factor", f"{prediction['category_influence_factor']:.2f}"],
            ["In-store conversion", f"{prediction['in_store_conversion']:.1%}"],
            ["Order conversion", f"{prediction['order_conversion']:.1%}"],
            ["Platform subsidy rate", f"{prediction['subsidy_rate']:.1%}"],
            ["Price elasticity", f"{prediction['price_elasticity']:.2f}"],
            ["Demand uplift from subsidy", f"{prediction['demand_uplift']:.3f}"],
        ],
    )
    add("")
    add("### Time-period fluctuation")
    add("")
    lines += _table(
        ["Day type", "Orders per day", "Factor"],
        [
            ["Weekday", f"{prediction['weekday_orders']:.1f}", f"{prediction['day_type_factors']['weekday']:.3f}"],
            ["Weekend", f"{prediction['weekend_orders']:.1f}", f"{prediction['day_type_factors']['weekend']:.3f}"],
            ["Holiday", f"{prediction['holiday_orders']:.1f}", f"{prediction['day_type_factors']['holiday']:.3f}"],
        ],
    )
    add("")
    lines += _table(
        ["Weekday of the week", "Forecast orders"],
        [[day, f"{value:.1f}"] for day, value in prediction["weekly_fluctuation_curve"].items()],
    )
    add("")

    add("## 4. Cost Structure")
    add("")
    fixed = results["monthly_fixed_costs"]
    variable = results["monthly_variable_costs"]
    lines += _table(
        ["Cost item", "Type", "Monthly amount"],
        [
            ["Rent", "Fixed", f"{fixed['rent']:,.2f}"],
            ["Labor", "Fixed", f"{fixed['labor']:,.2f}"],
            ["Marketing", "Fixed", f"{fixed['marketing']:,.2f}"],
            ["Equipment depreciation", "Fixed", f"{fixed['depreciation']:,.2f}"],
            ["Ingredients", "Variable", f"{variable['ingredient']:,.2f}"],
            ["Packaging", "Variable", f"{variable['packaging']:,.2f}"],
            ["Platform commission", "Variable", f"{variable['commission']:,.2f}"],
            ["Platform service fee", "Variable", f"{variable['platform_fee']:,.2f}"],
            ["Delivery subsidy income", "Income", f"{results['monthly_delivery_subsidy_income']:,.2f}"],
        ],
    )
    add("")
    add(f"- Ingredient tier multiplier applied: {results['ingredient_tier']:.2f}")
    add(f"- Variable cost per order: {results['variable_cost_per_order']:.2f}")
    add(f"- Contribution per order: {results['contribution_per_order']:.2f}")
    add(f"- Contribution margin ratio: {results['contribution_margin_ratio']:.1%}")
    add("")
    if results.get("category_unit_contribution"):
        lines += _table(
            ["Category", "Allocated unit contribution"],
            [[cat, f"{value:.2f}"] for cat, value in results["category_unit_contribution"].items()],
        )
        add("")

    add("## 5. Break-even Analysis")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")
    add(f"- Break-even monthly orders: {results['break_even_monthly_orders']:,.1f}")
    add(f"- Forecast monthly orders: {results['monthly_orders']:,.1f}")
    add("")
    lines += _table(
        ["Scenario (x forecast)", "Daily orders", "Monthly revenue", "Gross margin", "Monthly net profit"],
        [
            [
                f"{row['scale']:.0%}",
                f"{row['daily_orders']:.1f}",
                f"{row['monthly_revenue']:,.2f}",
                f"{row['gross_profit_margin']:.1%}",
                f"{row['net_profit']:,.2f}",
            ]
            for row in scenarios
        ],
    )
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    sensitivity = results.get("sensitivity_analysis", [])
    lines += _table(
        ["Rank", "Factor", "Net profit swing (+10% vs -10%) per month"],
        [
            [str(rank), factor, f"{swing:,.2f}"]
            for rank, (factor, swing) in enumerate(sensitivity, start=1)
        ],
    )
    add("")

    add("## 7. Suggestions")
    add("")
    for suggestion in results.get("suggestions", []):
        add(f"- {suggestion}")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write a Markdown feasibility report and break-even chart. Returns the .md file path.

    ``analysis_results`` may or may not already contain the sensitivity keys
    (``sensitivity_analysis`` and ``suggestions``); they are computed when missing.
    The chart is written to EVALUATION_DIR / f"{project.name}_break_even_chart.png".
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)
    chart_path = draw_break_even_chart(project, results)
    scenarios = _build_scenarios(project, results)
    text = _render_markdown(project, prediction, results, scenarios, Path(chart_path).name)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(text, encoding="utf-8")
    return str(md_path)
