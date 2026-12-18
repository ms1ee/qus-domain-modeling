"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from typing import List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    PARAMETER_ORDER,
    build_break_even_curve,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validation import BENCHMARKS_BY_NAME, benchmark_status  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

TOP_KEY_FACTORS = 5

FIXED_COST_LABELS = {
    "rent": "Rent",
    "core_labor": "Core personnel salaries",
    "marketing": "Promotional expenses (marketing)",
    "equipment_depreciation": "Equipment depreciation",
}

VARIABLE_COST_LABELS = {
    "ingredients": "Ingredients",
    "packaging": "Packaging",
    "commission": "Commissions",
    "platform_fees": "Platform fees",
}

PARAMETER_LABELS = {
    "avg_item_price": "Average item price",
    "daily_customers": "Daily customers",
    "conversion_rate": "Conversion rate",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Core personnel salaries",
    "monthly_marketing_cost": "Promotional expenses",
    "commission_rate": "Commission rate",
    "platform_fee_rate": "Platform fee rate",
    "initial_investment": "Initial investment (equipment depreciation)",
}


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell).replace("|", "/") for cell in row) + " |")
    return "\n".join(lines) + "\n"


def _money(value: float) -> str:
    return f"{float(value):.2f}"


def _label(name: str, labels: dict) -> str:
    return labels.get(name, name.replace("_", " ").capitalize())


def _save_break_even_chart(project: Project, results: dict, path: Path) -> None:
    curve = build_break_even_curve(results, points=80)
    price = float(results["avg_item_price"])
    variable_rate = float(results["variable_cost_rate"])
    daily_fixed = float(results["daily_fixed_cost"])
    predicted = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    fig, ax = plt.subplots(figsize=(8, 5))
    try:
        ax.plot(curve["daily_orders"], curve["revenue"], label="Revenue", color="tab:blue")
        ax.plot(curve["daily_orders"], curve["total_cost"], label="Total cost", color="tab:orange")

        scenarios = [("Pessimistic (-30%)", 0.7), ("Base forecast", 1.0), ("Optimistic (+30%)", 1.3)]
        for label, factor in scenarios:
            orders = predicted * factor
            revenue = orders * price
            cost = daily_fixed + revenue * variable_rate
            ax.scatter([orders], [revenue], color="tab:blue", zorder=5)
            ax.scatter([orders], [cost], color="tab:orange", zorder=5)
            ax.annotate(label, (orders, revenue), textcoords="offset points", xytext=(5, 8), fontsize=8)

        if break_even > 0:
            ax.axvline(break_even, color="red", linestyle="--", label=f"Break-even ({break_even:.1f} orders/day)")
        ax.axvline(predicted, color="green", linestyle=":", label=f"Forecast ({predicted:.1f} orders/day)")
        ax.set_xlabel("Average daily orders")
        ax.set_ylabel("Daily amount")
        ax.set_title(f"Break-even analysis: {project.name}")
        ax.grid(alpha=0.3)
        ax.legend()
        fig.tight_layout()
        fig.savefig(path, dpi=120)
    finally:
        plt.close(fig)


def _build_markdown(project: Project, results: dict, prediction: dict) -> str:
    generated = datetime.now()
    parts: List[str] = []

    parts.append(f"# Feasibility Analysis Report: {project.name}\n")
    parts.append(f"Generated at: {generated:%Y-%m-%d %H:%M:%S}\n")
    parts.append(
        "This feasibility analysis report contains text and tables only. It covers the store "
        "profile, order volume forecast, fixed and variable cost structure, dynamic break-even "
        "analysis, sensitivity ranking, key profitability factors and improvement suggestions.\n"
    )

    parts.append("## 1. Store Profile\n")
    parts.append(
        _md_table(
            ["Item", "Value"],
            [
                ["Store name", project.name],
                ["City", project.city],
                ["Region", project.area],
                ["Business district type", project.business_circle_type],
                ["Longitude", f"{project.longitude:.6f}"],
                ["Latitude", f"{project.latitude:.6f}"],
                ["Average item price (list)", _money(project.avg_item_price)],
                ["Initial investment", _money(project.initial_investment)],
            ],
        )
    )
    parts.append("### Category composition\n")
    parts.append(
        _md_table(
            ["Category", "Proportion"],
            [[name, f"{ratio:.4f} ({ratio:.2%})"] for name, ratio in project.categories.items()],
        )
    )

    payback = float(results["payback_period_months"])
    payback_value = -1.0 if payback < 0 else payback
    gross_margin = float(results["gross_profit_margin"])
    parts.append("## 2. Key Performance Indicators\n")
    parts.append(
        "Key performance indicators: average daily order volume, customer unit price, "
        "gross profit margin, net profit and payback period. A payback period of -1 means "
        "the investment is not recovered under current assumptions.\n"
    )
    parts.append(
        _md_table(
            ["Indicator", "Value"],
            [
                ["Average daily order volume", f"{results['predicted_daily_orders']:.2f}"],
                ["Customer unit price (after subsidy)", _money(results["avg_item_price"])],
                ["Gross profit margin", f"{gross_margin:.4f} ({gross_margin:.2%})"],
                ["Net profit (monthly)", _money(results["net_profit"])],
                ["Payback period (months)", f"{payback_value:.2f}"],
            ],
        )
    )

    parts.append("## 3. Order Volume Forecast\n")
    parts.append(
        "The forecast follows the chain exposure prediction, in-store conversion rate and "
        "order conversion rate, with the platform subsidy and price elasticity coefficient applied.\n"
    )
    parts.append(
        _md_table(
            ["Conversion step", "Value"],
            [
                ["Daily customers (base traffic)", f"{project.daily_customers:.2f}"],
                ["Exposure rate", f"{prediction['exposure_rate']:.4f}"],
                ["Exposed customers", f"{prediction['exposed_customers']:.2f}"],
                ["In-store conversion rate", f"{prediction['in_store_conversion_rate']:.4f}"],
                ["Category influence factor", f"{prediction['category_influence_factor']:.3f}"],
                ["Order conversion rate", f"{prediction['order_conversion_rate']:.4f}"],
                ["Platform subsidy rate", f"{prediction['platform_subsidy_rate']:.4f}"],
                ["Price elasticity coefficient", f"{prediction['price_elasticity_coefficient']:.2f}"],
                ["Predicted average daily orders", f"{prediction['predicted_daily_orders']:.2f}"],
            ],
        )
    )
    parts.append("### Volume fluctuation by period (STL decomposition)\n")
    period_rows = [
        [
            period.capitalize(),
            f"{prediction['volume_fluctuation'][period]:.3f}",
            f"{prediction['period_daily_orders'][period]:.2f}",
        ]
        for period in ("weekday", "weekend", "holiday")
    ]
    parts.append(_md_table(["Period", "Volume factor", "Daily orders"], period_rows))

    parts.append("## 4. Cost Structure (fixed and variable costs)\n")
    parts.append(
        _md_table(
            ["Fixed cost item (monthly)", "Amount"],
            [
                [_label(name, FIXED_COST_LABELS), _money(value)]
                for name, value in results["fixed_cost_breakdown"].items()
            ]
            + [["Total fixed cost", _money(results["monthly_fixed_cost"])]],
        )
    )
    parts.append(
        _md_table(
            ["Variable cost item (monthly)", "Amount"],
            [
                [_label(name, VARIABLE_COST_LABELS), _money(value)]
                for name, value in results["variable_cost_breakdown"].items()
            ]
            + [["Total variable cost", _money(results["monthly_variable_cost"])]],
        )
    )
    parts.append(
        _md_table(
            ["Cost and revenue summary", "Value"],
            [
                ["Monthly revenue", _money(results["monthly_revenue"])],
                ["Variable cost rate (of revenue)", f"{results['variable_cost_rate']:.4f}"],
                ["Effective platform fee rate", f"{results['platform_fee_rate_effective']:.4f}"],
                ["Ingredient bulk discount applied", f"{results['ingredient_discount_rate']:.4f}"],
            ],
        )
    )
    if results.get("category_contributions"):
        parts.append("### Category contribution (unit contribution analysis)\n")
        parts.append(
            _md_table(
                ["Category", "Share", "Unit price", "Unit contribution", "Margin rate"],
                [
                    [
                        item["name"],
                        f"{item['share']:.4f}",
                        _money(item["unit_price"]),
                        _money(item["unit_contribution"]),
                        f"{item['margin_rate']:.4f}",
                    ]
                    for item in results["category_contributions"]
                ],
            )
        )

    parts.append("## 5. Break-even Analysis\n")
    parts.append(
        "Dynamic break-even analysis. Break-even results are expressed as numbers. A value of -1 "
        "means break-even is not reachable because the contribution per order is not positive.\n"
    )
    be_daily = float(results["break_even_daily_orders"])
    be_revenue = float(results["break_even_monthly_revenue"])
    parts.append(
        _md_table(
            ["Break-even metric", "Value"],
            [
                ["Break-even daily orders", f"{be_daily:.2f}"],
                ["Break-even monthly revenue", f"{be_revenue:.2f}"],
                ["Forecast daily orders", f"{results['predicted_daily_orders']:.2f}"],
                ["Margin of safety", f"{results['margin_of_safety']:.4f} ({results['margin_of_safety']:.2%})"],
                ["Contribution per order", _money(results["contribution_per_order"])],
                ["Daily fixed cost", _money(results["daily_fixed_cost"])],
            ],
        )
    )

    parts.append("## 6. Benchmark Comparison\n")
    bench_values = {
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "conversion_rate": project.conversion_rate,
        "gross_profit_margin": gross_margin,
        "labor_cost_ratio": results["labor_cost_ratio"],
        "rent_cost_ratio": results["rent_cost_ratio"],
    }
    parts.append(
        _md_table(
            ["Metric", "Store value", "Industry benchmark", "Status"],
            [
                [
                    name,
                    f"{value:.4f}",
                    f"{BENCHMARKS_BY_NAME[name].industry_value:.4f}",
                    benchmark_status(name, value),
                ]
                for name, value in bench_values.items()
            ],
        )
    )

    sensitivity = list(results.get("sensitivity_analysis", []))
    ranking = sorted(sensitivity, key=lambda item: item[1], reverse=True)
    parts.append("## 7. Sensitivity Ranking (by degree of impact)\n")
    parts.append("Sensitivity ranking: parameters ordered by the impact of a 10% change on net profit.\n")
    parts.append(
        _md_table(
            ["Rank", "Parameter", "Impact on net profit (10% change)"],
            [
                [index + 1, _label(name, PARAMETER_LABELS), f"{impact:.4f}"]
                for index, (name, impact) in enumerate(ranking)
            ],
        )
    )

    parts.append("## 8. Key Factors Affecting Profitability (in entry order)\n")
    parts.append(
        "At least three key factors affecting profitability are listed below, in the fixed order "
        "in which the parameters are entered. Key factors are the top-ranked parameters by impact.\n"
    )
    impact_by_name = dict(sensitivity)
    key_names = {name for name, _ in ranking[:TOP_KEY_FACTORS]}
    key_rows = [
        [
            _label(name, PARAMETER_LABELS),
            f"{impact_by_name.get(name, 0.0):.4f}",
            "Yes" if name in key_names else "No",
        ]
        for name in PARAMETER_ORDER
        if name in impact_by_name
    ]
    parts.append(_md_table(["Parameter", "Impact", "Key factor"], key_rows))

    parts.append("## 9. Improvement Suggestions\n")
    suggestions = list(results.get("suggestions", []))
    for index, text in enumerate(suggestions, start=1):
        parts.append(f"{index}. {text}")
    parts.append("")

    return "\n".join(parts)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart (PNG).

    The Markdown report is written first. The chart is rendered afterwards;
    if rendering fails, a warning is printed and the Markdown path is still returned.
    Returns the path of the written Markdown file as a string.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(_build_markdown(project, results, prediction), encoding="utf-8")

    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    try:
        _save_break_even_chart(project, results, chart_path)
    except Exception as exc:  # chart is optional; the Markdown report is the primary output
        print(f"Warning: break-even chart could not be created: {exc}", file=sys.stderr)

    return str(report_path)
