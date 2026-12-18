"""Break-even charts and Markdown feasibility reports."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    BREAK_EVEN_CAP_ORDERS,
    DAYS_PER_MONTH,
    PAYBACK_CAP_MONTHS,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validation import BENCHMARKS  # noqa: E402

# cli/ -> store_forecasting_tool/ -> src/ -> task root
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

PRICE_SCENARIOS = (("-10% price", 0.90), ("base price", 1.00), ("+10% price", 1.10))
SCENARIO_COLORS = ("tab:red", "tab:blue", "tab:green")


def _variable_ratio(project: Project) -> float:
    return (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )


def _break_even_scenarios(project: Project, fixed_costs: float) -> List[Dict[str, float]]:
    """Break-even order volume for each price scenario (base-tier cost ratios)."""
    var_ratio = _variable_ratio(project)
    scenarios: List[Dict[str, float]] = []
    for label, multiplier in PRICE_SCENARIOS:
        price = project.avg_item_price * multiplier
        denominator = DAYS_PER_MONTH * price * (1.0 - var_ratio)
        if denominator > 0:
            be = min(fixed_costs / denominator, BREAK_EVEN_CAP_ORDERS)
        else:
            be = BREAK_EVEN_CAP_ORDERS
        scenarios.append({"name": label, "price": price, "break_even_orders_per_day": be})
    return scenarios


def _draw_break_even_chart(project: Project, results: dict, scenarios: List[Dict[str, float]]) -> Path:
    fixed = float(results["monthly_fixed_costs"])
    var_ratio = _variable_ratio(project)
    predicted = float(results["predicted_daily_orders"])
    finite_bes = [s["break_even_orders_per_day"] for s in scenarios if s["break_even_orders_per_day"] < BREAK_EVEN_CAP_ORDERS]
    max_orders = max([predicted * 2.0, 10.0] + [be * 1.5 for be in finite_bes])
    xs = [max_orders * i / 100.0 for i in range(101)]

    fig, ax = plt.subplots(figsize=(8, 5))
    for scenario, color in zip(scenarios, SCENARIO_COLORS):
        price = scenario["price"]
        revenue = [DAYS_PER_MONTH * x * price for x in xs]
        cost = [fixed + DAYS_PER_MONTH * x * var_ratio * price for x in xs]
        ax.plot(xs, revenue, color=color, label=f"Revenue ({scenario['name']})")
        ax.plot(xs, cost, color=color, linestyle="--", label=f"Total cost ({scenario['name']})")
        be = scenario["break_even_orders_per_day"]
        if be < BREAK_EVEN_CAP_ORDERS:
            ax.scatter([be], [DAYS_PER_MONTH * be * price], color=color, zorder=5)
            ax.annotate(f"BE {be:.1f}", (be, DAYS_PER_MONTH * be * price),
                        textcoords="offset points", xytext=(5, 8), fontsize=8, color=color)
    ax.axvline(predicted, color="gray", linestyle=":", label="Predicted daily orders")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _fmt_money(value: float) -> str:
    return f"{value:,.2f}"


def _fmt_payback(months: float) -> str:
    if months >= PAYBACK_CAP_MONTHS:
        return "Never (no payback under current assumptions)"
    return f"{months:.1f} months"


def _status(value: float, benchmark_key: str) -> str:
    bench = BENCHMARKS[benchmark_key]
    ok = value >= bench.industry_value if bench.higher_is_better else value <= bench.industry_value
    return "Meets benchmark" if ok else "Below benchmark" if bench.higher_is_better else "Above benchmark"


def _build_markdown(project: Project, prediction: dict, results: dict,
                    scenarios: List[Dict[str, float]], chart_name: str) -> str:
    lines: List[str] = []
    add = lines.append
    revenue = float(results["monthly_revenue"])
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    gross_margin = float(results["gross_profit_margin"])
    breakdown = results["cost_breakdown"]
    sensitivity = results.get("sensitivity_analysis", [])
    suggestions = results.get("suggestions", [])

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    add("")

    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("|---|---|")
    add(f"| City | {project.city} |")
    add(f"| Region / area | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Coordinates (lon, lat) | {project.longitude:.6f}, {project.latitude:.6f} |")
    add(f"| Average item price | {_fmt_money(project.avg_item_price)} |")
    add(f"| Daily customer traffic | {project.daily_customers:,.0f} |")
    add(f"| Conversion rate | {project.conversion_rate:.1%} |")
    add("")

    add("## 2. Category Composition")
    add("")
    add("| Category | Proportion |")
    add("|---|---|")
    for cat_name, ratio in project.categories.items():
        add(f"| {cat_name} | {ratio:.1%} |")
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    add("| Parameter | Value |")
    add("|---|---|")
    add(f"| Exposure | {prediction['exposure']:,.1f} |")
    add(f"| Location factor | {prediction['location_factor']:.2f} |")
    add(f"| Category match | {prediction['category_match']:.3f} |")
    add(f"| In-store conversion rate | {prediction['in_store_conversion_rate']:.1%} |")
    add(f"| Order conversion rate | {prediction['order_conversion_rate']:.1%} |")
    add(f"| Platform subsidy rate | {prediction['platform_subsidy_rate']:.1%} |")
    add(f"| Price elasticity coefficient | {prediction['price_elasticity_coefficient']:.2f} |")
    add(f"| Category influence factor | {prediction['category_influence_factor']:.2f} |")
    add(f"| Effective customer unit price (after subsidy) | {_fmt_money(prediction['effective_unit_price'])} |")
    add(f"| Predicted average daily orders | {prediction['predicted_daily_orders']:.1f} |")
    add("")
    add("Daily volume by period type (STL-style decomposition):")
    add("")
    add("| Period type | Average daily orders |")
    add("|---|---|")
    for period, volume in prediction["period_volumes"].items():
        add(f"| {period} | {volume:.1f} |")
    add("")

    add("## 4. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("|---|---|")
    add(f"| Average daily orders | {results['predicted_daily_orders']:.1f} |")
    add(f"| Average customer unit price | {_fmt_money(results['avg_item_price'])} |")
    add(f"| Monthly revenue | {_fmt_money(revenue)} |")
    add(f"| Gross profit margin | {gross_margin:.1f}% |")
    add(f"| Monthly net profit | {_fmt_money(net)} |")
    add(f"| Annual net profit | {_fmt_money(results['annual_net_profit'])} |")
    add(f"| Payback period | {_fmt_payback(payback)} |")
    add("")

    add("## 5. Cost Structure")
    add("")
    add("| Cost item | Type | Monthly amount | Share of revenue |")
    add("|---|---|---|---|")
    cost_types = {
        "ingredient": "Variable", "packaging": "Variable", "commission": "Variable",
        "platform_fee": "Variable", "rent": "Fixed", "labor": "Fixed",
        "marketing": "Fixed", "depreciation": "Fixed",
    }
    for item, amount in breakdown.items():
        share = amount / revenue * 100 if revenue > 0 else 0.0
        add(f"| {item} | {cost_types.get(item, '')} | {_fmt_money(amount)} | {share:.1f}% |")
    add("")
    add(f"Ingredient volume discount applied: {results['ingredient_discount_rate']:.0%}; "
        f"platform fee delivery subsidy applied: {results['platform_fee_discount_rate']:.0%}.")
    add("")

    add("## 6. Break-Even Analysis")
    add("")
    add(f"- Monthly fixed costs: {_fmt_money(results['monthly_fixed_costs'])}")
    add(f"- Unit contribution per order: {_fmt_money(results['unit_contribution'])}")
    be = results["break_even_orders_per_day"]
    be_text = f"{be:.1f} orders/day" if be < BREAK_EVEN_CAP_ORDERS else "not reachable"
    add(f"- Break-even volume (base case): {be_text}")
    add(f"- Predicted average daily orders: {results['predicted_daily_orders']:.1f}")
    add("")
    add("| Price scenario | Unit price | Break-even orders/day |")
    add("|---|---|---|")
    for scenario in scenarios:
        value = scenario["break_even_orders_per_day"]
        text = f"{value:.1f}" if value < BREAK_EVEN_CAP_ORDERS else "not reachable"
        add(f"| {scenario['name']} | {_fmt_money(scenario['price'])} | {text} |")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 7. Sensitivity Ranking")
    add("")
    add("Impact is the swing in monthly net profit when a factor moves by +/-10%.")
    add("")
    add("| Rank | Parameter | Impact on monthly net profit |")
    add("|---|---|---|")
    for rank, (factor, impact) in enumerate(sensitivity, start=1):
        add(f"| {rank} | {factor} | {_fmt_money(float(impact))} |")
    add("")

    add("## 8. Benchmark Comparison")
    add("")
    add("| Metric | Store value | Industry benchmark | Status |")
    add("|---|---|---|---|")
    rent_ratio = project.monthly_rent / revenue if revenue > 0 else 0.0
    labor_ratio = project.monthly_labor_cost / revenue if revenue > 0 else 0.0
    add(f"| Gross profit margin (%) | {gross_margin:.1f} | {BENCHMARKS['gross_profit_margin'].industry_value:.1f} | {_status(gross_margin, 'gross_profit_margin')} |")
    add(f"| Ingredient cost ratio | {project.ingredient_cost_ratio:.1%} | {BENCHMARKS['ingredient_cost_ratio'].industry_value:.1%} | {_status(project.ingredient_cost_ratio, 'ingredient_cost_ratio')} |")
    add(f"| Packaging cost ratio | {project.packaging_cost_ratio:.1%} | {BENCHMARKS['packaging_cost_ratio'].industry_value:.1%} | {_status(project.packaging_cost_ratio, 'packaging_cost_ratio')} |")
    add(f"| Rent to revenue | {rent_ratio:.1%} | {BENCHMARKS['rent_to_revenue'].industry_value:.1%} | {_status(rent_ratio, 'rent_to_revenue')} |")
    add(f"| Labor to revenue | {labor_ratio:.1%} | {BENCHMARKS['labor_to_revenue'].industry_value:.1%} | {_status(labor_ratio, 'labor_to_revenue')} |")
    add(f"| Conversion rate | {project.conversion_rate:.1%} | {BENCHMARKS['conversion_rate'].industry_value:.1%} | {_status(project.conversion_rate, 'conversion_rate')} |")
    add(f"| Payback period (months) | {_fmt_payback(payback)} | {BENCHMARKS['payback_period_months'].industry_value:.0f} | {_status(payback, 'payback_period_months')} |")
    add("")

    add("## 9. Suggestions")
    add("")
    for suggestion in suggestions:
        add(f"- {suggestion}")
    add("")

    add("## 10. Feasibility Conclusion")
    add("")
    if net > 0 and payback < BENCHMARKS["payback_period_months"].industry_value:
        conclusion = "The project is financially feasible under current assumptions and meets the payback benchmark."
    elif net > 0:
        conclusion = "The project is profitable but the payback period is long; review the suggestions before investing."
    else:
        conclusion = "The project is not feasible under current assumptions; the adjustments above are required."
    add(conclusion)
    add("")
    return "\n".join(lines)


def generate_md_report(project, analysis_results) -> str:
    """Write the Markdown feasibility report and break-even chart.

    Returns the path of the written .md file as a string.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)
    scenarios = _break_even_scenarios(project, float(results["monthly_fixed_costs"]))
    chart_path = _draw_break_even_chart(project, results, scenarios)

    markdown = _build_markdown(project, prediction, results, scenarios, chart_path.name)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
