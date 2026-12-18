"""Markdown feasibility report generation with break-even and supporting charts."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import compute_monthly_financials, perform_sensitivity_analysis  # noqa: E402
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.config import BENCHMARKS, DAYS_PER_MONTH  # noqa: E402
from ..analysis.cost_analyzer import compute_payback_months  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _pct(value: float) -> str:
    return f"{value:.1%}"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _months(value: float) -> str:
    if not math.isfinite(value):
        return "Not recoverable"
    return f"{value:.1f} months"


def _orders(value: float) -> str:
    if not math.isfinite(value):
        return "Not reachable"
    return f"{value:,.1f}"


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _plot_break_even_chart(project, results: dict, path: Path) -> None:
    daily = float(results["predicted_daily_orders"])
    be_daily = float(results["break_even_daily_orders"])
    upper = max(daily * 2.0, 10.0)
    if math.isfinite(be_daily):
        upper = max(upper, be_daily * 1.5)

    steps = 60
    volumes = [upper * index / steps for index in range(steps + 1)]
    revenues = []
    costs = []
    for volume in volumes:
        fin = compute_monthly_financials(project, volume)
        revenues.append(fin["revenue"] / 1000.0)
        costs.append(fin["total_cost"] / 1000.0)

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(volumes, revenues, color="tab:green", label="Monthly revenue")
    ax.plot(volumes, costs, color="tab:red", label="Monthly total cost")
    if math.isfinite(be_daily):
        be_revenue = float(results["break_even_revenue_monthly"]) / 1000.0
        ax.scatter([be_daily], [be_revenue], color="black", zorder=5, label="Break-even point")
        ax.axvline(be_daily, color="gray", linestyle="--", linewidth=1)
    ax.axvline(daily, color="tab:blue", linestyle=":", linewidth=1.5,
               label=f"Forecast ({daily:.1f} orders/day)")
    ax.set_title(f"Cost-Volume-Profit Analysis: {project.name}")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (thousands)")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)


def _plot_sensitivity_chart(ranking: list, path: Path) -> None:
    labels = [item[0] for item in ranking][::-1]
    values = [float(item[1]) for item in ranking][::-1]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(labels, values, color="tab:orange")
    ax.set_title("Sensitivity Ranking (net profit impact of +/-10% change)")
    ax.set_xlabel("Average absolute change in monthly net profit")
    ax.grid(axis="x", alpha=0.3)
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)


def _plot_order_curves(curves: dict, path: Path) -> None:
    groups = [
        ("weekday", ["Mon", "Tue", "Wed", "Thu", "Fri"], "tab:blue"),
        ("weekend", ["Sat", "Sun"], "tab:purple"),
        ("holiday", ["Holiday 1", "Holiday 2", "Holiday 3"], "tab:red"),
    ]
    labels: list[str] = []
    values: list[float] = []
    colors: list[str] = []
    for key, names, color in groups:
        curve_values = curves[key]["volumeValues"]
        for name, value in zip(names, curve_values):
            labels.append(name)
            values.append(value)
            colors.append(color)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.bar(labels, values, color=colors)
    ax.set_title("Order Volume Fluctuation Curves (STL decomposition)")
    ax.set_ylabel("Predicted orders per day")
    ax.grid(axis="y", alpha=0.3)
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)


def _render_markdown(project, results: dict, prediction: dict, fin: dict,
                     chart_names: dict[str, str]) -> str:
    daily = float(results["predicted_daily_orders"])
    revenue = fin["revenue"]
    lines: list[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    add("")

    add("## 1. Store Profile")
    add("")
    lines += _table(["Item", "Value"], [
        ["City", project.city],
        ["Region", project.area],
        ["Business district type", project.business_circle_type],
        ["Coordinates (latitude, longitude)", f"{project.latitude:.5f}, {project.longitude:.5f}"],
        ["Average item price", _money(project.avg_item_price)],
        ["Base daily customer traffic", f"{project.daily_customers:,.0f}"],
        ["Base conversion rate", _pct(project.conversion_rate)],
        ["Platform subsidy rate", _pct(project.subsidy_rate)],
        ["Price elasticity coefficient", f"{project.elasticity_coefficient:.2f}"],
        ["Category influence factor", f"{project.category_influence:.2f}"],
    ])
    add("")

    add("## 2. Category Composition")
    add("")
    lines += _table(["Category", "Proportion"],
                    [[name, _pct(ratio)] for name, ratio in project.categories.items()])
    add("")

    add("## 3. Key Performance Indicators")
    add("")
    lines += _table(["KPI", "Value", "Unit"], [
        ["Average daily orders", f"{daily:,.1f}", "orders/day"],
        ["Customer unit price", _money(results["customer_unit_price"]), "currency/order"],
        ["Gross profit margin", _pct(results["gross_profit_margin"]), "% of revenue"],
        ["Monthly net profit", _money(results["net_profit"]), "currency/month"],
        ["Payback period", _months(results["payback_period_months"]), "months"],
        ["Break-even daily orders", _orders(results["break_even_daily_orders"]), "orders/day"],
        ["Safety margin", _pct(results["safety_margin"]), "% above break-even"],
    ])
    add("")

    add("## 4. Order Volume Forecast")
    add("")
    lines += _table(["Forecast stage", "Value"], [
        ["Location exposure factor", f"{prediction['location_factor']:.2f}"],
        ["Exposure (customers/day)", f"{prediction['exposure_value']:,.1f}"],
        ["Category match factor", f"{prediction['category_match_factor']:.3f}"],
        ["In-store conversion rate", _pct(prediction["in_store_conversion_rate"])],
        ["Price demand multiplier", f"{prediction['price_demand_multiplier']:.3f}"],
        ["Order conversion rate", _pct(prediction["order_conversion_rate"])],
        ["Predicted daily orders", f"{prediction['predicted_daily_orders']:,.1f}"],
    ])
    add("")
    curve_rows = []
    for key in ("weekday", "weekend", "holiday"):
        curve = prediction["time_series_curves"][key]
        curve_rows.append([curve["periodType"], curve["decompositionMethod"],
                           ", ".join(f"{v:.1f}" for v in curve["volumeValues"])])
    lines += _table(["Period type", "Decomposition", "Volume values (orders/day)"], curve_rows)
    add("")
    add(f"![Order volume fluctuation curves]({chart_names['curves']})")
    add("")

    add("## 5. Cost Structure")
    add("")
    lines += _table(["Cost item", "Type", "Monthly amount"], [
        ["Ingredients", "Variable", _money(fin["ingredient_cost"])],
        ["Packaging", "Variable", _money(fin["packaging_cost"])],
        ["Commission", "Variable", _money(fin["commission_cost"])],
        ["Platform fees", "Variable", _money(fin["platform_fee_cost"])],
        ["Rent", "Fixed", _money(fin["rent"])],
        ["Core personnel salaries", "Fixed", _money(fin["labor"])],
        ["Promotional expenses", "Fixed", _money(fin["marketing"])],
        ["Equipment depreciation", "Fixed", _money(fin["depreciation"])],
    ])
    add("")
    add(f"Ingredient bulk discount applied: {_pct(fin['ingredient_discount_rate'])}; "
        f"platform fee subsidy applied: {_pct(fin['platform_fee_discount_rate'])}.")
    add("")

    add("## 6. Break-even Analysis")
    add("")
    add(f"- Monthly revenue at forecast: {_money(revenue)}")
    add(f"- Monthly break-even revenue: {_money(results['break_even_revenue_monthly'])}")
    add(f"- Contribution margin per order: {_money(results['contribution_margin_per_order'])}")
    add(f"- Fixed costs per month: {_money(results['fixed_costs_monthly'])}")
    add("")
    add(f"![Cost-volume-profit break-even chart]({chart_names['break_even']})")
    add("")

    add("## 7. Sensitivity Ranking")
    add("")
    ranking = results["sensitivity_analysis"]
    lines += _table(["Rank", "Factor", "Impact on monthly net profit"],
                    [[str(index), name, _money(impact)]
                     for index, (name, impact) in enumerate(ranking, start=1)])
    add("")
    add(f"![Sensitivity ranking]({chart_names['sensitivity']})")
    add("")
    add("Key factors affecting profitability:")
    add("")
    for index, (name, impact) in enumerate(ranking[:3], start=1):
        add(f"{index}. {name} (impact {_money(impact)})")
    add("")

    add("## 8. Benchmark Comparison")
    add("")
    labor_ratio = fin["labor"] / revenue if revenue else 0.0
    rent_ratio = fin["rent"] / revenue if revenue else 0.0
    marketing_ratio = fin["marketing"] / revenue if revenue else 0.0
    gross_margin = results["gross_profit_margin"]
    payback = results["payback_period_months"]
    benchmark_rows = [
        ["Gross profit margin", _pct(gross_margin), _pct(BENCHMARKS["gross_profit_margin"]),
         "Meets" if gross_margin >= BENCHMARKS["gross_profit_margin"] else "Below"],
        ["Ingredient cost ratio", _pct(project.ingredient_cost_ratio),
         _pct(BENCHMARKS["ingredient_cost_ratio"]),
         "Within" if project.ingredient_cost_ratio <= BENCHMARKS["ingredient_cost_ratio"] else "Above"],
        ["Labor cost ratio", _pct(labor_ratio), _pct(BENCHMARKS["labor_cost_ratio"]),
         "Within" if labor_ratio <= BENCHMARKS["labor_cost_ratio"] else "Above"],
        ["Rent cost ratio", _pct(rent_ratio), _pct(BENCHMARKS["rent_cost_ratio"]),
         "Within" if rent_ratio <= BENCHMARKS["rent_cost_ratio"] else "Above"],
        ["Marketing cost ratio", _pct(marketing_ratio), _pct(BENCHMARKS["marketing_cost_ratio"]),
         "Within" if marketing_ratio <= BENCHMARKS["marketing_cost_ratio"] else "Above"],
        ["Payback period (months)", _months(payback), f"{BENCHMARKS['payback_months']:.0f}",
         "Within" if math.isfinite(payback) and payback <= BENCHMARKS["payback_months"] else "Above"],
    ]
    lines += _table(["Metric", "Store", "Benchmark", "Status"], benchmark_rows)
    add("")

    add("## 9. Improvement Suggestions")
    add("")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        add(f"{index}. {suggestion}")
    add("")
    return "\n".join(lines)


def generate_md_report(project, analysis_results) -> str:
    """Generate the feasibility report (Markdown) and its charts.

    analysis_results is the analyze_costs_and_profits dict, optionally merged with
    the perform_sensitivity_analysis keys. Charts are written to EVALUATION_DIR.
    Returns the path of the written .md file.
    """
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)
    fin = compute_monthly_financials(project, float(results["predicted_daily_orders"]))

    break_even_name = f"{project.name}_break_even_chart.png"
    sensitivity_name = f"{project.name}_sensitivity_chart.png"
    curves_name = f"{project.name}_order_curves_chart.png"

    _plot_break_even_chart(project, results, EVALUATION_DIR / break_even_name)
    _plot_sensitivity_chart(results["sensitivity_analysis"], EVALUATION_DIR / sensitivity_name)
    _plot_order_curves(prediction["time_series_curves"], EVALUATION_DIR / curves_name)

    content = _render_markdown(
        project,
        results,
        prediction,
        fin,
        {"break_even": break_even_name, "sensitivity": sensitivity_name, "curves": curves_name},
    )
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(content, encoding="utf-8")
    return str(report_path)
