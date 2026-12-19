"""Markdown feasibility report generation with a break-even chart."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    NO_PAYBACK_MONTHS,
    SENSITIVITY_FACTORS,
    FACTOR_LABELS,
    build_cost_model,
    category_contribution,
    compute_break_even,
    compute_payback_months,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402

# <task root>/evaluation/ (sibling of src/)
EVALUATION_DIR: Path = Path(__file__).resolve().parents[3] / "evaluation"


def _fmt(value: float, digits: int = 2) -> str:
    if value is None or not math.isfinite(float(value)):
        return "not reachable"
    return f"{float(value):,.{digits}f}"


def _pct(value: float, digits: int = 2) -> str:
    if not math.isfinite(float(value)):
        return "not reachable"
    return f"{float(value) * 100:.{digits}f}%"


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> List[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join("---" for _ in headers) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    lines.append("")
    return lines


def _save_break_even_chart(project: Project, analysis_results: Dict[str, Any],
                           break_even: Dict[str, Any]) -> Path:
    price = float(analysis_results["avg_item_price"])
    daily = float(analysis_results["predicted_daily_orders"])
    max_orders = max(daily * 2.0, 1.0)
    steps = 60
    xs = [max_orders * i / steps for i in range(steps + 1)]
    revenues: List[float] = []
    costs: List[float] = []
    for x in xs:
        model = build_cost_model(project, x, price)
        revenues.append(model["monthly_revenue"])
        costs.append(model["monthly_revenue"] - model["monthly_net_profit"])

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenues, label="Monthly revenue")
    ax.plot(xs, costs, label="Monthly total cost")
    be_daily = break_even["break_even_daily_orders"]
    if math.isfinite(be_daily):
        ax.axvline(be_daily, color="red", linestyle="--",
                   label=f"Break-even ({be_daily:.1f} orders/day)")
    ax.axvline(daily, color="green", linestyle=":",
               label=f"Predicted ({daily:.1f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report as Markdown and return the written file path.

    analysis_results is the analyze_costs_and_profits dict, optionally merged
    with the perform_sensitivity_analysis keys. The break-even chart is saved
    to EVALUATION_DIR / f"{project.name}_break_even_chart.png".
    """
    results = dict(analysis_results)
    if "suggestions" not in results or "sensitivity_analysis" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    forecast = predict_daily_orders(project)
    daily = float(results["predicted_daily_orders"])
    price = float(results["avg_item_price"])
    model = build_cost_model(project, daily, price)
    break_even = compute_break_even(project, results)
    contributions = category_contribution(project, results)
    payback = compute_payback_months(project.initial_investment, model["monthly_net_profit"])
    chart_path = _save_break_even_chart(project, results, break_even)

    impacts = {label: float(value) for label, value in results["sensitivity_analysis"]}
    ranking = [label for label, _ in results["sensitivity_analysis"]]
    rank_of = {label: index + 1 for index, label in enumerate(ranking)}

    lines: List[str] = []
    lines += [f"# Feasibility Analysis Report: {project.name}", "",
              f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}", ""]

    # 1. Overview
    lines += ["## 1. Project Overview", ""]
    lines += _md_table(["Item", "Value"], [
        ("City", project.city),
        ("Region", project.area or "-"),
        ("Business district type", project.business_circle_type or "-"),
        ("Longitude", _fmt(project.longitude, 6)),
        ("Latitude", _fmt(project.latitude, 6)),
        ("Initial investment", _fmt(project.initial_investment)),
    ])

    # 2. KPIs
    payback_value = results["payback_period_months"]
    payback_text = ("no payback within model horizon"
                    if payback_value >= NO_PAYBACK_MONTHS else _fmt(payback_value, 1))
    lines += ["## 2. Key Performance Indicators", ""]
    lines += _md_table(["Indicator", "Value", "Unit"], [
        ("Average daily order volume", _fmt(daily, 1), "orders/day"),
        ("Customer unit price (after subsidy)", _fmt(price), "currency/order"),
        ("Gross profit margin", _fmt(results["gross_profit_margin"] * 100, 2), "%"),
        ("Net profit", _fmt(results["net_profit"]), "currency/month"),
        ("Payback period", payback_text, "months"),
    ])

    # 3. Forecast
    lines += ["## 3. Order Volume Forecast", ""]
    lines += _md_table(["Stage", "Value"], [
        ("Exposure (location-adjusted visitors/day)", _fmt(forecast["exposure"], 1)),
        ("Location factor", _fmt(forecast["location_factor"], 3)),
        ("Category match factor", _fmt(forecast["category_match_factor"], 3)),
        ("In-store conversion rate", _pct(forecast["in_store_conversion_rate"])),
        ("Platform subsidy rate", _pct(forecast["subsidy_rate"])),
        ("Price elasticity coefficient", _fmt(forecast["price_elasticity"], 2)),
        ("Subsidy volume multiplier", _fmt(forecast["volume_multiplier"], 3)),
        ("Order conversion rate", _pct(forecast["order_conversion_rate"])),
        ("Predicted average daily orders", _fmt(daily, 1)),
    ])
    lines += ["### Time period fluctuation", ""]
    lines += _md_table(["Period", "Volume fluctuation", "Daily orders"], [
        (period, _fmt(values["volume_fluctuation"], 3), _fmt(values["daily_orders"], 1))
        for period, values in forecast["time_periods"].items()
    ])

    # 4. Cost structure
    lines += ["## 4. Cost Structure", ""]
    lines += _md_table(["Cost item", "Type", "Monthly amount"], [
        ("Rent", "Fixed", _fmt(model["monthly_rent"])),
        ("Core personnel salaries", "Fixed", _fmt(model["monthly_labor_cost"])),
        ("Marketing and promotions", "Fixed", _fmt(model["monthly_marketing_cost"])),
        ("Equipment depreciation", "Fixed", _fmt(model["monthly_depreciation"])),
        ("Ingredients", "Variable", _fmt(model["monthly_ingredient_cost"])),
        ("Packaging", "Variable", _fmt(model["monthly_packaging_cost"])),
        ("Commissions", "Variable", _fmt(model["monthly_commission"])),
        ("Platform fees", "Variable", _fmt(model["monthly_platform_fee"])),
        ("Total fixed cost", "Fixed", _fmt(model["monthly_fixed_cost"])),
        ("Total variable cost", "Variable", _fmt(model["monthly_variable_cost"])),
    ])
    lines += [f"Ingredient bulk-purchase tier discount applied: {_pct(model['ingredient_discount'])}", ""]

    # 5. Category contribution
    lines += ["## 5. Category Contribution", ""]
    lines += _md_table(["Category", "Proportion", "Unit price", "Unit contribution",
                        "Contribution margin"], [
        (row["category"], _pct(row["proportion"]), _fmt(row["unit_price"]),
         _fmt(row["unit_contribution"]), _pct(row["contribution_margin_ratio"]))
        for row in contributions
    ])

    # 6. Break-even
    lines += ["## 6. Break-even Analysis", ""]
    lines += _md_table(["Metric", "Value"], [
        ("Break-even daily orders", _fmt(break_even["break_even_daily_orders"], 2)),
        ("Break-even monthly orders", _fmt(break_even["break_even_monthly_orders"], 1)),
        ("Break-even monthly revenue", _fmt(break_even["break_even_monthly_revenue"])),
        ("Unit contribution", _fmt(break_even["unit_contribution"])),
        ("Monthly fixed cost", _fmt(break_even["monthly_fixed_cost"])),
        ("Safety margin above break-even", _pct(break_even["safety_margin"])),
    ])
    lines += ["### Order volume scenarios", ""]
    lines += _md_table(["Scenario", "Daily orders", "Monthly revenue", "Monthly net profit"], [
        (f"{scenario['scale'] * 100:.0f}% of predicted", _fmt(scenario["daily_orders"], 1),
         _fmt(scenario["monthly_revenue"]), _fmt(scenario["monthly_net_profit"]))
        for scenario in break_even["scenarios"]
    ])

    # 7. Sensitivity
    lines += ["## 7. Sensitivity Analysis", "",
              "Impact is the change in monthly net profit (as a percentage of the baseline "
              "profit magnitude) when each parameter rises by 10%.", ""]
    lines += ["### Sensitivity ranking (by degree of impact)", ""]
    lines += _md_table(["Rank", "Factor", "Impact (%)"], [
        (index + 1, label, _fmt(value, 2))
        for index, (label, value) in enumerate(results["sensitivity_analysis"])
    ])
    lines += ["### Key factors affecting profitability (in input order)", ""]
    for name in SENSITIVITY_FACTORS:
        label = FACTOR_LABELS[name]
        lines.append(f"{SENSITIVITY_FACTORS.index(name) + 1}. {label}: impact "
                     f"{_fmt(impacts.get(label, 0.0), 2)}% (rank {rank_of.get(label, '-')})")
    lines.append("")

    # 8. Suggestions
    lines += ["## 8. Improvement Suggestions", ""]
    for index, text in enumerate(results["suggestions"], start=1):
        lines.append(f"{index}. {text}")
    lines.append("")

    # 9. Output files
    lines += ["## 9. Output Files", "",
              f"- Break-even chart (PNG): `{chart_path}`", ""]

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return str(md_path)
