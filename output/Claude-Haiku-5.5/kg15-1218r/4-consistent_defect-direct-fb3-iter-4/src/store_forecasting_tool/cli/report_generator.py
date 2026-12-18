"""Feasibility report (Markdown) and break-even chart generation."""
from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import DAYS_PER_MONTH, perform_sensitivity_analysis  # noqa: E402
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validation import benchmark_rows, validate_project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

PAYBACK_CAP_MONTHS = 999.0
BREAK_EVEN_CAP_ORDERS = 999999.0

FACTOR_LABELS = {
    "avg_item_price": "Average item price",
    "daily_customers": "Daily customers",
    "conversion_rate": "Conversion rate",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
    "commission_rate": "Commission rate",
    "platform_fee_rate": "Platform fee rate",
    "initial_investment": "Initial investment",
    "subsidy_rate": "Platform subsidy rate",
    "price_elasticity": "Price elasticity coefficient",
    "category_influence": "Category influence factor",
}


def _factor_text(name: str) -> str:
    label = FACTOR_LABELS.get(name)
    return f"{name} ({label})" if label else name


def _money(value: float) -> str:
    return f"{value:.2f}"


def _pct(value: float) -> str:
    return f"{value:.2%}"


def _payback_text(value: float) -> str:
    if not math.isfinite(value):
        return f"{PAYBACK_CAP_MONTHS:.2f} (capped: store does not pay back)"
    return f"{value:.2f}"


def _number_or_inf(value: float) -> str:
    if not math.isfinite(value):
        return f"{BREAK_EVEN_CAP_ORDERS:.2f} (capped: break-even not reachable)"
    return f"{value:.2f}"


def _draw_break_even_chart(project: Project, results: dict) -> Path:
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"

    orders = float(results["predicted_daily_orders"])
    price = float(results["avg_item_price"])
    contribution = float(results["contribution_per_order"])
    fixed = float(results["fixed_costs_monthly"])
    break_even = float(results["break_even_daily_orders"])

    anchor = break_even if math.isfinite(break_even) else orders
    x_max = max(orders, anchor, 1.0) * 2.0
    xs = [x_max * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    total_cost = [fixed + x * DAYS_PER_MONTH * (price - contribution) for x in xs]
    net = [r - c for r, c in zip(revenue, total_cost)]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, total_cost, label="Monthly total cost", color="tab:red")
    ax.plot(xs, net, label="Monthly net profit", color="tab:green", linestyle="--")
    ax.axhline(0, color="gray", linewidth=0.8)
    if math.isfinite(break_even):
        ax.axvline(break_even, color="purple", linestyle=":", label=f"Break-even ({break_even:.0f}/day)")
    ax.axvline(orders, color="orange", linestyle="-.", label=f"Forecast ({orders:.0f}/day)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _table(headers, rows) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the Markdown feasibility report (text and tables only) and the break-even chart.

    Returns the path of the written .md file.
    """
    needs_sensitivity = (
        "sensitivity_analysis" not in analysis_results
        or "suggestions" not in analysis_results
        or "sensitivity_parameter_order" not in analysis_results
    )
    if needs_sensitivity:
        results = {**analysis_results, **perform_sensitivity_analysis(project, analysis_results)}
    else:
        results = dict(analysis_results)

    ranking_sorted = sorted(list(results["sensitivity_analysis"]), key=lambda item: item[1], reverse=True)
    parameter_order = list(results["sensitivity_parameter_order"])

    prediction = predict_daily_orders(project)
    validation = validate_project(project)
    _draw_break_even_chart(project, results)

    revenue = float(results["monthly_revenue"])
    breakdown = results["cost_breakdown"]
    cost_names = [
        ("Ingredients", "ingredients"), ("Packaging", "packaging"), ("Commission", "commission"),
        ("Platform fee", "platform_fee"), ("Rent", "rent"), ("Labor", "labor"),
        ("Marketing", "marketing"), ("Equipment depreciation", "depreciation"),
    ]

    sections = []
    sections.append(f"# Feasibility Analysis Report: {project.name}\n")
    sections.append(
        f"Store {project.name} in {project.city} ({project.area}), business circle type "
        f"{project.business_circle_type}. Generated by the Satellite Store Business Planning and "
        "Forecasting System.\n")

    payback_value = results["payback_period_months"]

    sections.append("## 1. Summary\n")
    sections.append(
        f"- Average daily orders: {results['predicted_daily_orders']:.2f}\n"
        f"- Customer unit price (CNY): {results['avg_item_price']:.2f}\n"
        f"- Gross profit margin: {_pct(results['gross_profit_margin'])}\n"
        f"- Monthly net profit (CNY): {_money(results['net_profit'])}\n"
        f"- Payback period (months): {_payback_text(payback_value)}\n"
        f"- Break-even daily orders: {_number_or_inf(results['break_even_daily_orders'])}\n")

    sections.append("## 2. Basic Information\n")
    sections.append(_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business circle type", project.business_circle_type],
            ["Coordinates (lon, lat)", f"{project.longitude}, {project.latitude}"],
            ["Initial investment (CNY)", _money(project.initial_investment)],
            ["Platform subsidy rate", _pct(project.subsidy_rate)],
            ["Price elasticity coefficient", f"{project.price_elasticity:.2f}"],
            ["Category influence factor", f"{project.category_influence:.2f}"],
        ],
    ))
    sections.append("")

    sections.append("## 3. Key Performance Indicators\n")
    sections.append(_table(
        ["Indicator", "Value"],
        [
            ["Average daily orders", f"{results['predicted_daily_orders']:.2f}"],
            ["Customer unit price (CNY)", f"{results['avg_item_price']:.2f}"],
            ["Gross profit margin", _pct(results["gross_profit_margin"])],
            ["Monthly net profit (CNY)", _money(results["net_profit"])],
            ["Net profit margin", _pct(results["net_profit_margin"])],
            ["Payback period (months)", _payback_text(payback_value)],
        ],
    ))
    sections.append("")

    sections.append("## 4. Order Forecast by Day Type\n")
    sections.append(_table(
        ["Day type", "Demand factor", "Average daily orders"],
        [
            [k.capitalize(), f"{prediction['day_type_factors'][k]:.3f}",
             f"{prediction['day_type_daily_orders'][k]:.2f}"]
            for k in ("weekday", "weekend", "holiday")
        ],
    ))
    sections.append("")

    sections.append("## 5. Cost Structure (Monthly)\n")
    cost_rows = []
    for label, key in cost_names:
        amount = float(breakdown[key])
        share = amount / revenue if revenue > 0 else 0.0
        cost_rows.append([label, _money(amount), _pct(share)])
    cost_rows.append(["Monthly revenue", _money(revenue), _pct(1.0 if revenue > 0 else 0.0)])
    sections.append(_table(["Cost item", "Amount (CNY)", "Share of revenue"], cost_rows))
    sections.append("")

    sections.append("## 6. Break-even Analysis\n")
    sections.append(_table(
        ["Metric", "Value"],
        [
            ["Contribution per order (CNY)", f"{results['contribution_per_order']:.2f}"],
            ["Fixed costs per month (CNY)", _money(results["fixed_costs_monthly"])],
            ["Break-even daily orders", _number_or_inf(results["break_even_daily_orders"])],
            ["Forecast daily orders", f"{results['predicted_daily_orders']:.2f}"],
            ["Margin of safety", _pct(results["margin_of_safety"])],
        ],
    ))
    sections.append("")

    sections.append("## 7. Sensitivity Ranking (by degree of impact)\n")
    sections.append(_table(
        ["Rank", "Factor", "Impact (+10% change)"],
        [[i + 1, _factor_text(name), f"{value:.4f}"]
         for i, (name, value) in enumerate(ranking_sorted)],
    ))
    sections.append("")

    sections.append("## 8. Key Factors Affecting Profitability\n")
    sections.append("Top three factors by degree of impact:\n")
    for name, value in ranking_sorted[:3]:
        sections.append(f"- {_factor_text(name)}: impact {value:.4f}")
    sections.append("")
    sections.append("All factors in parameter entry order:\n")
    sections.append(_table(
        ["Factor", "Impact (+10% change)"],
        [[_factor_text(name), f"{value:.4f}"] for name, value in parameter_order],
    ))
    sections.append("")

    sections.append("## 9. Benchmark Check\n")
    sections.append(_table(
        ["Metric", "Value", "Benchmark", "Status"],
        [list(row) for row in benchmark_rows(project)],
    ))
    sections.append("")

    sections.append("## 10. Validation Notes\n")
    notes = [("Error", e) for e in validation["errors"]] + [("Warning", w) for w in validation["warnings"]]
    if notes:
        sections.append(_table(["Type", "Note"], [[t, n] for t, n in notes]))
    else:
        sections.append("No issues detected.")
    sections.append("")

    sections.append("## 11. Improvement Suggestions\n")
    for text in results["suggestions"]:
        sections.append(f"- {text}")
    sections.append("")

    content = "\n".join(sections)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    path.write_text(content, encoding="utf-8")
    return str(path)
