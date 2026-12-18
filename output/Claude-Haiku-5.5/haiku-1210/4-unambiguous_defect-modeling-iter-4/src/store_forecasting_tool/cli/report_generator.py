"""Markdown feasibility report generation with break-even and fluctuation charts."""

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    MAX_PAYBACK_MONTHS,
    break_even_volume,
    build_financial_params,
    calculate_financials,
    compute_break_even_scenarios,
    contribution_margin_by_category,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import PERIOD_TYPES, predict_daily_orders  # noqa: E402
from ..core.project_models import Project, safe_filename  # noqa: E402
from ..core.tiered_costs import (  # noqa: E402
    DELIVERY_SUBSIDY_TIERS,
    INGREDIENT_BULK_TIERS,
    describe_tiers,
)

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value:.1%}"


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _draw_break_even_chart(project_name: str, scenarios: List[Dict[str, float]],
                           break_even: float) -> Path:
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{safe_filename(project_name)}_break_even_chart.png"
    volumes = [s["order_volume"] for s in scenarios]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(volumes, [s["total_revenue"] for s in scenarios], color="tab:green",
            marker="o", label="Total revenue")
    ax.plot(volumes, [s["total_cost"] for s in scenarios], color="tab:red",
            marker="o", label="Total cost")
    if math.isfinite(break_even):
        ax.axvline(break_even, color="tab:blue", linestyle="--",
                   label=f"Break-even: {break_even:.1f} orders/day")
    ax.set_title(f"Break-even analysis: {project_name}")
    ax.set_xlabel("Daily order volume (orders/day)")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _draw_fluctuation_chart(project_name: str, curves: Dict[str, List[float]]) -> Path:
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{safe_filename(project_name)}_fluctuation_chart.png"
    fig, ax = plt.subplots(figsize=(8, 5))
    hours = list(range(24))
    for period in PERIOD_TYPES:
        ax.plot(hours, curves[period], marker=".", label=period.title())
    ax.set_title(f"Order volume fluctuation by period: {project_name}")
    ax.set_xlabel("Hour of day")
    ax.set_ylabel("Orders per hour (average day)")
    ax.set_xticks(range(0, 24, 2))
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _prediction_summary_lines(prediction: Dict[str, Any]) -> List[str]:
    lines = _md_table(
        ["Stage", "Order", "Rate / factor", "Output", "Basis"],
        [(s["stage_name"], s["stage_order"], f"{s['conversion_rate']:.4f}",
          f"{s['output']:.2f}", s["basis"]) for s in prediction["stages"]],
    )
    lines.append("")
    lines.append("Fluctuation curves (average orders per hour):")
    lines.append("")
    rows = []
    for period in PERIOD_TYPES:
        curve = prediction["fluctuation_curves"][period]
        peak_hour = max(range(24), key=lambda h: curve[h])
        rows.append((period, f"{sum(curve):.1f}", f"{peak_hour:02d}:00",
                     f"{curve[peak_hour]:.2f}"))
    lines.extend(_md_table(["Period", "Daily orders", "Peak hour", "Peak orders/hour"], rows))
    lines.append("")
    lines.append("Weekly seasonal profile (decomposition, multiplicative):")
    lines.append("")
    lines.extend(_md_table(
        ["Day"] + list(prediction["seasonal_profile"].keys()),
        [["Index"] + [f"{v:.3f}" for v in prediction["seasonal_profile"].values()]],
    ))
    return lines


def _render_markdown(project: Project, analysis: Dict[str, Any], prediction: Dict[str, Any],
                     base: Dict[str, float], break_even: float,
                     scenarios: List[Dict[str, float]], cm_rows: List[Dict[str, Any]],
                     sensitivity: List[Any], suggestions: List[str],
                     validation: Dict[str, List[str]], chart_name: str, fluct_name: str) -> str:
    daily = float(analysis["predicted_daily_orders"])
    orders_month = daily * DAYS_PER_MONTH
    payback = float(analysis["payback_period_months"])
    payback_text = ("not recovered" if payback >= MAX_PAYBACK_MONTHS
                    else f"{payback:.1f} months")
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Report: {project.name}")
    add("")
    add(f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}")
    add("")

    add("## 1. Project Overview")
    add("")
    categories = ", ".join(f"{k} {v:.0%}" for k, v in project.categories.items()) or "not specified"
    lines.extend(_md_table(
        ["Item", "Value"],
        [
            ("City", project.city),
            ("Region", project.area),
            ("Business district type", project.business_circle_type),
            ("Coordinates (lat, lon)", f"{project.latitude:.5f}, {project.longitude:.5f}"),
            ("List price (CNY)", _money(project.avg_item_price)),
            ("Daily passers-by", f"{project.daily_customers:,.0f}"),
            ("Category composition", categories),
            ("Initial investment (CNY)", _money(project.initial_investment)),
        ],
    ))
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    lines.extend(_md_table(
        ["KPI", "Value"],
        [
            ("Average daily orders", f"{daily:.1f} orders/day"),
            ("Customer unit price", f"{analysis['avg_item_price']:.2f} CNY"),
            ("Gross profit margin", _pct(analysis["gross_profit_margin"])),
            ("Net profit", f"{analysis['net_profit']:,.2f} CNY/month"),
            ("Payback period", payback_text),
        ],
    ))
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    add(f"Settings: platform subsidy {prediction['subsidy_rate']:.1%}, "
        f"price elasticity {prediction['price_elasticity']:.2f}, "
        f"category influence factor {prediction['category_influence_factor']:.2f}.")
    add("")
    lines.extend(_prediction_summary_lines(prediction))
    add("")
    add(f"![Order volume fluctuation]({fluct_name})")
    add("")

    add("## 4. Cost Structure")
    add("")
    per_order = lambda monthly: _money(monthly / orders_month) if orders_month > 0 else "-"
    cost_rows = [
        ("Ingredients", "Variable", _money(base["ingredient_unit"] * orders_month),
         _money(base["ingredient_unit"])),
        ("Packaging", "Variable", _money(base["packaging_unit"] * orders_month),
         _money(base["packaging_unit"])),
        ("Commission", "Variable", _money(base["commission_unit"] * orders_month),
         _money(base["commission_unit"])),
        ("Platform fee", "Variable", _money(base["platform_unit"] * orders_month),
         _money(base["platform_unit"])),
        ("Rent", "Fixed", _money(base["rent_month"]), per_order(base["rent_month"])),
        ("Core labor", "Fixed", _money(base["labor_month"]), per_order(base["labor_month"])),
        ("Marketing", "Fixed", _money(base["marketing_month"]),
         per_order(base["marketing_month"])),
        ("Equipment depreciation", "Fixed", _money(base["depreciation_month"]),
         per_order(base["depreciation_month"])),
    ]
    lines.extend(_md_table(["Cost item", "Type", "Monthly (CNY)", "Per order (CNY)"], cost_rows))
    add("")
    add(f"Monthly revenue: {_money(base['revenue_month'])} CNY; "
        f"monthly net profit: {_money(base['net_profit_month'])} CNY.")
    add("")
    add("Tiered cost structure:")
    for text in describe_tiers(INGREDIENT_BULK_TIERS):
        add(f"- Ingredients: {text}")
    for text in describe_tiers(DELIVERY_SUBSIDY_TIERS):
        add(f"- Delivery: {text}")
    add("")

    add("## 5. Contribution Margin by Category")
    add("")
    lines.extend(_md_table(
        ["Category", "Share", "Cost intensity", "Unit price", "Variable cost/order",
         "Unit contribution", "Contribution margin"],
        [(r["category"], f"{r['share']:.0%}", f"{r['cost_intensity']:.2f}",
          f"{r['unit_price']:.2f}", f"{r['variable_unit']:.2f}",
          f"{r['unit_contribution']:.2f}", _pct(r["contribution_margin_ratio"]))
         for r in cm_rows],
    ))
    add("")

    add("## 6. Break-even Analysis")
    add("")
    if math.isfinite(break_even):
        utilisation = daily / break_even if break_even > 0 else float("inf")
        add(f"- Break-even volume: {break_even:.1f} orders/day")
        add(f"- Forecast utilisation of break-even capacity: {utilisation:.0%}")
    else:
        add("- Break-even volume: not reachable (unit contribution is not positive)")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")
    step = max(1, len(scenarios) // 6)
    lines.extend(_md_table(
        ["Daily orders", "Monthly revenue (CNY)", "Monthly total cost (CNY)",
         "Monthly net profit (CNY)"],
        [(f"{s['order_volume']:.1f}", _money(s["total_revenue"]), _money(s["total_cost"]),
          _money(s["net_profit"])) for s in scenarios[::step]],
    ))
    add("")

    add("## 7. Sensitivity Ranking")
    add("")
    add(f"Monthly net profit swing for a +/-{0.10:.0%} change in each driver, ranked by impact:")
    add("")
    lines.extend(_md_table(
        ["Rank", "Factor", "Swing (CNY/month)"],
        [(i, name, f"{value:,.2f}") for i, (name, value) in enumerate(sensitivity, start=1)],
    ))
    add("")

    add("## 8. Key Factors and Improvement Suggestions")
    add("")
    for index, text in enumerate(suggestions, start=1):
        add(f"{index}. {text}")
    add("")

    add("## 9. Validation and Benchmark Notes")
    add("")
    issues = validation.get("errors", []) + validation.get("warnings", []) \
        + validation.get("benchmark_notes", [])
    if issues:
        for issue in issues:
            add(f"- {issue}")
    else:
        add("- No validation issues detected.")
    add("")

    add("## 10. Assumptions")
    add("")
    add("- Net profit and cost figures are monthly, based on 30 operating days.")
    add("- Ingredient and packaging ratios apply to the list price; commission and platform fees "
        "apply to the customer price after platform subsidy.")
    add("- Equipment investment is depreciated straight-line over 36 months.")
    add("- Payback period is the initial investment divided by monthly net profit; 999 months "
        "denotes that the investment is not recovered.")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write a Markdown feasibility report and its charts; return the path of the .md file.

    analysis_results is the analyze_costs_and_profits dict, optionally merged with the
    perform_sensitivity_analysis keys and a "prediction_settings" dict.
    """
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    settings = dict(analysis_results.get("prediction_settings", {}))

    if "suggestions" in analysis_results and "sensitivity_analysis" in analysis_results:
        suggestions = list(analysis_results["suggestions"])
        sensitivity = list(analysis_results["sensitivity_analysis"])
    else:
        sens = perform_sensitivity_analysis(project, analysis_results)
        suggestions = list(sens["suggestions"])
        sensitivity = list(sens["sensitivity_analysis"])

    prediction = predict_daily_orders(project, **settings)
    finance_prediction = {
        "predicted_daily_orders": float(analysis_results["predicted_daily_orders"]),
        "subsidized_unit_price": float(analysis_results["avg_item_price"]),
    }
    params = build_financial_params(project, finance_prediction)
    base = calculate_financials(params)
    break_even = break_even_volume(project, finance_prediction)
    scenarios = compute_break_even_scenarios(project, finance_prediction)
    cm_rows = contribution_margin_by_category(project, finance_prediction)
    validation = project.validate()

    chart_path = _draw_break_even_chart(project.name, scenarios, break_even)
    fluct_path = _draw_fluctuation_chart(project.name, prediction["fluctuation_curves"])

    markdown = _render_markdown(
        project=project,
        analysis=analysis_results,
        prediction=prediction,
        base=base,
        break_even=break_even,
        scenarios=scenarios,
        cm_rows=cm_rows,
        sensitivity=sensitivity,
        suggestions=suggestions,
        validation=validation,
        chart_name=chart_path.name,
        fluct_name=fluct_path.name,
    )

    md_path = EVALUATION_DIR / f"{safe_filename(project.name)}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
