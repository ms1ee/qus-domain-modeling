"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    MAX_PAYBACK_MONTHS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import PARAMETER_ORDER, Project, get_benchmark  # noqa: E402

# <task root>/evaluation
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
TOP_KEY_FACTORS = 5

REQUIRED_ANALYSIS_KEYS = (
    "predicted_daily_orders",
    "avg_item_price",
    "gross_profit_margin",
    "net_profit",
    "payback_period_months",
    "monthly_revenue",
    "contribution_per_order",
    "ingredient_discount_rate",
    "delivery_reduction_rate",
    "break_even_daily_orders",
    "break_even_monthly_revenue",
    "break_even_scenarios",
    "cost_breakdown",
    "forecast_details",
)


def _money(value: float) -> str:
    """Plain two-decimal number (no thousands separator)."""
    if math.isinf(value):
        return "not reachable"
    return f"{value:.2f}"


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _ratio(value: float) -> str:
    """Input ratio shown as the raw decimal used by the model, plus its percentage."""
    return f"{value:.4f} ({value * 100:.2f}%)"


def _payback_text(value: float) -> str:
    """Always includes the numeric payback value in months."""
    if value >= MAX_PAYBACK_MONTHS:
        return f"{value:.1f} months (not recovered within the model horizon)"
    return f"{value:.1f} months"


def _md_table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join(["---"] * len(headers)) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(lines)


def _save_break_even_chart(project: Project, results: dict[str, Any]) -> Path:
    scenarios = results["break_even_scenarios"]
    volumes = [s["order_volume"] for s in scenarios]
    revenues = [s["total_revenue"] for s in scenarios]
    costs = [s["total_cost"] for s in scenarios]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(volumes, revenues, marker="o", label="Monthly revenue")
    ax.plot(volumes, costs, marker="s", label="Monthly total cost")
    be_daily = float(results["break_even_daily_orders"])
    if math.isfinite(be_daily):
        ax.axvline(be_daily, linestyle="--", color="gray", label=f"Break-even ({be_daily:.0f} orders/day)")
        ax.scatter([be_daily], [float(results["break_even_monthly_revenue"])], color="red", zorder=5)
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _build_markdown(project: Project, results: dict[str, Any]) -> str:
    forecast = results["forecast_details"]
    breakdown = results["cost_breakdown"]
    revenue = float(results["monthly_revenue"])
    impacts: list[tuple[str, float]] = list(results["sensitivity_analysis"])
    base_price = float(forecast.get("base_unit_price", project.avg_item_price))
    sections: list[str] = []

    sections.append(f"# Feasibility Analysis Report: {project.name}\n")
    sections.append(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    # 1. Overview
    category_rows = [[k, f"{v:.4f}", _pct(v)] for k, v in project.categories.items()]
    sections.append("## 1. Project Overview\n")
    sections.append(_md_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Latitude", f"{project.latitude}"],
            ["Longitude", f"{project.longitude}"],
            ["Initial investment", _money(project.initial_investment)],
        ],
    ))
    sections.append("\n### Category composition\n")
    sections.append(_md_table(["Category", "Proportion", "Percentage"], category_rows))

    # 2. KPIs
    sections.append("\n## 2. Key Performance Indicators\n")
    sections.append(_md_table(
        ["Indicator", "Value"],
        [
            ["Average daily order volume", f"{results['predicted_daily_orders']:.2f}"],
            ["Average item price (before subsidy)", _money(base_price)],
            ["Customer unit price (after subsidy)", _money(results["avg_item_price"])],
            ["Gross profit margin", _pct(results["gross_profit_margin"])],
            ["Monthly net profit", _money(results["net_profit"])],
            ["Payback period", _payback_text(results["payback_period_months"])],
        ],
    ))

    # 3. Forecast
    sections.append("\n## 3. Order Volume Forecast\n")
    sections.append(_md_table(
        ["Stage / parameter", "Value"],
        [
            ["Daily customer traffic", f"{forecast['daily_customers']:.2f}"],
            ["Location factor", f"{forecast['location_factor']:.3f}"],
            ["Exposure", f"{forecast['exposure']:.2f}"],
            ["Category match factor", f"{forecast['category_match_factor']:.3f}"],
            ["In-store conversion rate", _ratio(forecast["in_store_conversion_rate"])],
            ["Platform subsidy rate", _ratio(forecast["platform_subsidy_rate"])],
            ["Price elasticity coefficient", f"{forecast['price_elasticity']:.2f}"],
            ["Effective unit price", _money(forecast["effective_unit_price"])],
            ["Order conversion rate", _ratio(forecast["order_conversion_rate"])],
            ["Category influence factor", f"{forecast['category_influence_factor']:.2f}"],
            ["Predicted daily orders", f"{forecast['predicted_daily_orders']:.2f}"],
            ["Decomposition method", forecast["decomposition_method"]],
        ],
    ))
    curves = forecast["volume_curves"]
    hourly_rows = [
        [h, f"{curves['weekday'][h]:.2f}", f"{curves['weekend'][h]:.2f}", f"{curves['holiday'][h]:.2f}"]
        for h in range(24)
    ]
    sections.append("\n### Hourly order volume curves\n")
    sections.append(_md_table(["Hour", "Weekday", "Weekend", "Holiday"], hourly_rows))

    # 4. Cost structure
    sections.append("\n## 4. Cost Structure (monthly)\n")
    cost_rows = [
        ["Revenue", _money(breakdown["revenue"]), "-"],
        ["Ingredients and packaging", _money(breakdown["ingredients_and_packaging"]), "Variable"],
        ["Commissions and platform fees", _money(breakdown["commissions_and_platform_fees"]), "Variable"],
        ["Rent", _money(breakdown["rent"]), "Fixed"],
        ["Core personnel salaries", _money(breakdown["labor"]), "Fixed"],
        ["Promotion and marketing", _money(breakdown["marketing"]), "Fixed"],
        ["Equipment depreciation", _money(breakdown["equipment_depreciation"]), "Fixed"],
    ]
    sections.append(_md_table(["Item", "Amount", "Type"], cost_rows))
    sections.append(
        f"\nContribution per order: {_money(results['contribution_per_order'])}  \n"
        f"Ingredient bulk-purchase discount: {_ratio(results['ingredient_discount_rate'])}  \n"
        f"Delivery subsidy commission reduction: {_ratio(results['delivery_reduction_rate'])}\n"
    )

    # 5. Break-even analysis
    sections.append("\n## 5. Break-even Analysis\n")
    sections.append(_md_table(
        ["Metric", "Value"],
        [
            ["Break-even daily orders", f"{results['break_even_daily_orders']:.2f}"
             if math.isfinite(results["break_even_daily_orders"]) else "not reachable"],
            ["Break-even monthly revenue", _money(results["break_even_monthly_revenue"])],
            ["Current daily orders", f"{results['predicted_daily_orders']:.2f}"],
        ],
    ))
    scenario_rows = [
        [f"{s['order_volume']:.2f}", _money(s["total_revenue"]), _money(s["total_cost"]),
         _money(s["total_revenue"] - s["total_cost"])]
        for s in results["break_even_scenarios"]
    ]
    sections.append("\n### Order volume scenarios\n")
    sections.append(_md_table(
        ["Daily orders", "Monthly revenue", "Monthly total cost", "Monthly profit"],
        scenario_rows,
    ))

    # 6. Sensitivity analysis (ranked by impact)
    sections.append("\n## 6. Sensitivity Analysis Ranking\n")
    rank_rows = [
        [i + 1, name, f"{impact:.2f}"] for i, (name, impact) in enumerate(impacts)
    ]
    sections.append(_md_table(["Rank", "Parameter", "Average monthly net profit swing"], rank_rows))

    # 7. Key factors affecting profitability (fixed entry order)
    top_names = {name for name, _ in impacts[:TOP_KEY_FACTORS]}
    impact_map = dict(impacts)
    key_rows = [
        [name, f"{impact_map[name]:.2f}"] for name in PARAMETER_ORDER if name in top_names
    ]
    sections.append("\n## 7. Key Factors Affecting Profitability (in entry order)\n")
    sections.append(_md_table(["Parameter", "Average monthly net profit swing"], key_rows))

    # 8. Benchmarks
    labor_ratio = breakdown["labor"] / revenue if revenue > 0 else math.inf
    rent_ratio = breakdown["rent"] / revenue if revenue > 0 else math.inf

    def _status(actual: float, bench: float, lower_is_better: bool = True) -> str:
        if not math.isfinite(actual):
            return "n/a"
        ok = actual <= bench if lower_is_better else actual >= bench
        return "Within benchmark" if ok else "Outside benchmark"

    bench_rows = [
        ["Gross profit margin", _pct(results["gross_profit_margin"]), _pct(get_benchmark("gross_profit_margin")),
         _status(results["gross_profit_margin"], get_benchmark("gross_profit_margin"), lower_is_better=False)],
        ["Ingredient cost ratio", _ratio(project.ingredient_cost_ratio), _ratio(get_benchmark("ingredient_cost_ratio")),
         _status(project.ingredient_cost_ratio, get_benchmark("ingredient_cost_ratio"))],
        ["Packaging cost ratio", _ratio(project.packaging_cost_ratio), _ratio(get_benchmark("packaging_cost_ratio")),
         _status(project.packaging_cost_ratio, get_benchmark("packaging_cost_ratio"))],
        ["Labour cost ratio", _pct(labor_ratio) if math.isfinite(labor_ratio) else "n/a",
         _pct(get_benchmark("labor_cost_ratio")), _status(labor_ratio, get_benchmark("labor_cost_ratio"))],
        ["Rent cost ratio", _pct(rent_ratio) if math.isfinite(rent_ratio) else "n/a",
         _pct(get_benchmark("rent_cost_ratio")), _status(rent_ratio, get_benchmark("rent_cost_ratio"))],
        ["In-store conversion rate", _ratio(project.conversion_rate), _ratio(get_benchmark("conversion_rate")),
         _status(project.conversion_rate, get_benchmark("conversion_rate"), lower_is_better=False)],
        ["Payback period (months)", f"{results['payback_period_months']:.1f}",
         f"{get_benchmark('payback_period_months'):.1f}",
         _status(results["payback_period_months"], get_benchmark("payback_period_months"))],
    ]
    sections.append("\n## 8. Benchmark Comparison\n")
    sections.append(_md_table(["Metric", "Project", "Benchmark", "Status"], bench_rows))

    # 9. Improvement suggestions
    sections.append("\n## 9. Improvement Suggestions\n")
    for i, text in enumerate(results["suggestions"], start=1):
        sections.append(f"{i}. {text}")
    sections.append("")
    return "\n".join(sections)


def _complete_results(project: Project, analysis_results: dict[str, Any]) -> dict[str, Any]:
    """Fill in any analysis fields the caller did not supply, without overriding them."""
    results = dict(analysis_results)
    if any(key not in results for key in REQUIRED_ANALYSIS_KEYS):
        prediction = predict_daily_orders(project)
        fresh = analyze_costs_and_profits(project, prediction)
        for key, value in fresh.items():
            results.setdefault(key, value)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))
    return results


def generate_md_report(project: Project, analysis_results: dict[str, Any]) -> str:
    """Write the Markdown feasibility report and the break-even chart.

    Returns the path of the written .md file.
    """
    results = _complete_results(project, analysis_results)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    _save_break_even_chart(project, results)
    markdown = _build_markdown(project, results)

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
