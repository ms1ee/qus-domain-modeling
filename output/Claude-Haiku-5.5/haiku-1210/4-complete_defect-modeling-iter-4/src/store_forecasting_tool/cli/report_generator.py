"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    BREAK_EVEN_CAP_ORDERS,
    analyze_costs_and_profits,
    compare_with_benchmarks,
    monthly_financials,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validation import validate_project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

SCENARIO_FACTORS = (
    ("Downside (-30%)", 0.70),
    ("Conservative (-15%)", 0.85),
    ("Base case", 1.00),
    ("Upside (+15%)", 1.15),
    ("Upside (+30%)", 1.30),
)


def build_break_even_scenarios(project: Project, analysis_results: Dict[str, object]) -> List[Dict[str, object]]:
    """Revenue and cost under several order volume scenarios."""
    predicted = float(analysis_results["predicted_daily_orders"])
    scenarios: List[Dict[str, object]] = []
    for name, factor in SCENARIO_FACTORS:
        orders = predicted * factor
        fin = monthly_financials(project, orders)
        scenarios.append(
            {
                "scenarioName": name,
                "orderVolume": orders,
                "totalRevenue": fin["monthly_revenue"],
                "totalCost": fin["monthly_total_cost"],
                "netProfit": fin["net_profit"],
            }
        )
    return scenarios


def save_break_even_chart(project: Project, analysis_results: Dict[str, object]) -> Path:
    """Draw revenue and total cost versus daily orders with the break-even point."""
    predicted = float(analysis_results["predicted_daily_orders"])
    break_even = float(analysis_results.get("break_even_daily_orders", 0.0))

    candidates = [predicted * 1.6, 1.0]
    if break_even < BREAK_EVEN_CAP_ORDERS:
        candidates.append(break_even * 1.2)
    upper = max(candidates)

    orders = np.linspace(0.0, upper, 120)
    revenue = [monthly_financials(project, x)["monthly_revenue"] for x in orders]
    cost = [monthly_financials(project, x)["monthly_total_cost"] for x in orders]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(orders, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(orders, cost, label="Monthly total cost", color="tab:orange")
    predicted_fin = monthly_financials(project, predicted)
    ax.scatter(
        [predicted],
        [predicted_fin["monthly_revenue"]],
        color="green",
        zorder=5,
        label=f"Predicted ({predicted:.1f} orders/day)",
    )
    if break_even < BREAK_EVEN_CAP_ORDERS and break_even <= upper:
        ax.axvline(
            break_even,
            linestyle="--",
            color="red",
            label=f"Break-even ({break_even:.1f} orders/day)",
        )
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _md_table(headers: List[str], rows: List[List[object]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _format_benchmark_value(value: float, is_percent: bool) -> str:
    return f"{value:.2%}" if is_percent else f"{value:.1f} months"


def generate_md_report(project: Project, analysis_results: Dict[str, object]) -> str:
    """Write a feasibility analysis report in Markdown and return its path.

    The break-even chart is written to EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    and linked from the report.
    """
    prediction = predict_daily_orders(project)
    analysis: Dict[str, object] = {**prediction, **analyze_costs_and_profits(project, prediction)}
    analysis.update(dict(analysis_results or {}))
    if "sensitivity_analysis" not in analysis or "suggestions" not in analysis:
        analysis.update(perform_sensitivity_analysis(project, analysis))

    chart_path = save_break_even_chart(project, analysis)
    scenarios = build_break_even_scenarios(project, analysis)
    comparisons = compare_with_benchmarks(project, analysis)
    errors, warnings = validate_project(project)
    fin = monthly_financials(project, float(analysis["predicted_daily_orders"]))

    sections: List[str] = []
    sections.append(f"# Feasibility Report: {project.name}")
    sections.append(f"Generated at: {datetime.now().isoformat(timespec='seconds')}")

    sections.append("## 1. Store Profile")
    sections.append(
        _md_table(
            ["Item", "Value"],
            [
                ["City", project.city],
                ["Region / area", project.area],
                ["Business district type", project.business_circle_type],
                ["Longitude", f"{project.longitude:.6f}"],
                ["Latitude", f"{project.latitude:.6f}"],
            ],
        )
    )
    if project.categories:
        sections.append("")
        sections.append(
            _md_table(
                ["Category", "Proportion"],
                [[name, f"{ratio:.2%}"] for name, ratio in project.categories.items()],
            )
        )

    sections.append("## 2. Order Volume Forecast")
    sections.append(
        _md_table(
            ["Conversion stage", "Rate"],
            [
                ["Exposure rate", f"{analysis['exposure_rate']:.2%}"],
                ["In-store conversion (category match)", f"{analysis['in_store_conversion_rate']:.2%}"],
                ["Order conversion (price sensitivity)", f"{analysis['order_conversion_rate']:.2%}"],
            ],
        )
    )
    sections.append("")
    sections.append(
        f"- Platform subsidy rate: {analysis['subsidy_rate']:.2%} "
        f"(price elasticity {analysis['price_elasticity_coefficient']:.2f}, "
        f"volume uplift {analysis['subsidy_volume_uplift']:.2%})"
    )
    sections.append(f"- Category influence factor: {analysis['category_influence_factor']:.2f}")
    sections.append(f"- Decomposition method: {analysis['decomposition_method']}")
    sections.append(f"- Predicted average daily orders: {analysis['predicted_daily_orders']:.1f}")
    sections.append("")
    sections.append(
        _md_table(
            ["Period", "Volume multiplier", "Orders per day"],
            [
                ["Weekday", f"{analysis['weekday_multiplier']:.3f}", f"{analysis['weekday_orders']:.1f}"],
                ["Weekend", f"{analysis['weekend_multiplier']:.3f}", f"{analysis['weekend_orders']:.1f}"],
                ["Holiday", f"{analysis['holiday_multiplier']:.3f}", f"{analysis['holiday_orders']:.1f}"],
            ],
        )
    )
    sections.append("")
    sections.append(
        _md_table(
            ["Day", "Orders per day"],
            [[day, f"{value:.1f}"] for day, value in analysis["fluctuation_curve"].items()],
        )
    )

    sections.append("## 3. Cost Structure")
    sections.append(
        _md_table(
            ["Cost item", "Type", "Monthly amount"],
            [
                ["Ingredients", "Variable", _money(fin["ingredient_cost"])],
                ["Packaging", "Variable", _money(fin["packaging_cost"])],
                ["Commission", "Variable", _money(fin["commission_cost"])],
                ["Platform / delivery fee", "Variable", _money(fin["platform_fee_cost"])],
                ["Rent", "Fixed", _money(fin["rent_cost"])],
                ["Core personnel salaries", "Fixed", _money(fin["labor_cost"])],
                ["Promotional expenses", "Fixed", _money(fin["marketing_cost"])],
                ["Equipment depreciation", "Fixed", _money(fin["depreciation_cost"])],
            ],
        )
    )
    sections.append("")
    sections.append(f"- Customer unit price (after subsidy): {_money(analysis['customer_unit_price'])}")
    sections.append(f"- Unit contribution per order: {_money(analysis['unit_contribution'])}")
    sections.append(f"- Contribution margin ratio: {analysis['contribution_margin_ratio']:.2%}")

    sections.append("## 4. Key Performance Indicators")
    sections.append(
        _md_table(
            ["KPI", "Value"],
            [
                ["Average daily order volume", f"{analysis['predicted_daily_orders']:.1f}"],
                ["Customer unit price", _money(analysis["customer_unit_price"])],
                ["Gross profit margin", f"{analysis['gross_profit_margin']:.2%}"],
                ["Net profit (monthly)", _money(analysis["net_profit"])],
                ["Net profit margin", f"{analysis['net_profit_margin']:.2%}"],
                ["Payback period (months)", f"{analysis['payback_period_months']:.1f}"],
            ],
        )
    )
    if analysis["payback_period_months"] >= 999.0:
        sections.append("")
        sections.append("Note: the store does not pay back its investment within the model horizon.")

    sections.append("## 5. Benchmark Comparison")
    sections.append(
        _md_table(
            ["Metric", "Store value", "Benchmark", "Status"],
            [
                [
                    item["metric"],
                    _format_benchmark_value(item["value"], item["is_percent"]),
                    _format_benchmark_value(item["benchmark"], item["is_percent"]),
                    "Meets benchmark" if item["passed"] else "Below benchmark",
                ]
                for item in comparisons
            ],
        )
    )

    sections.append("## 6. Break-even Analysis")
    be = float(analysis["break_even_daily_orders"])
    be_text = "not reached" if be >= BREAK_EVEN_CAP_ORDERS else f"{be:.1f} orders/day"
    sections.append(f"- Break-even average daily orders: {be_text}")
    sections.append(
        _md_table(
            ["Scenario", "Orders per day", "Monthly revenue", "Monthly total cost", "Monthly net profit"],
            [
                [
                    s["scenarioName"],
                    f"{s['orderVolume']:.1f}",
                    _money(s["totalRevenue"]),
                    _money(s["totalCost"]),
                    _money(fin_net(project, s["orderVolume"])),
                ]
                for s in scenarios
            ],
        )
    )
    sections.append("")
    sections.append(f"![Break-even chart]({chart_path.name})")

    sections.append("## 7. Sensitivity Ranking")
    ranking = analysis["sensitivity_analysis"]
    sections.append(
        _md_table(
            ["Rank", "Variable", "Net profit swing (+/-10%)"],
            [[i + 1, name, _money(float(impact))] for i, (name, impact) in enumerate(ranking)],
        )
    )

    sections.append("## 8. Suggestions")
    sections.extend(f"- {text}" for text in analysis["suggestions"])

    sections.append("## 9. Parameter Validation")
    if errors:
        sections.extend(f"- ERROR: {text}" for text in errors)
    if warnings:
        sections.extend(f"- WARNING: {text}" for text in warnings)
    if not errors and not warnings:
        sections.append("- All parameters passed validation.")

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text("\n\n".join(sections) + "\n", encoding="utf-8")
    return str(report_path)


def fin_net(project: Project, daily_orders: float) -> float:
    """Monthly net profit for a daily order volume."""
    return float(monthly_financials(project, daily_orders)["net_profit"])
