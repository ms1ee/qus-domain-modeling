"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    NEVER_PAYBACK_MONTHS,
    UNREACHABLE_ORDERS,
    break_even_scenarios,
    perform_sensitivity_analysis,
)
from ..core.project_models import INDUSTRY_BENCHMARKS, Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

WEEK_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
CHART_COLORS = ["tab:blue", "tab:green", "tab:orange", "tab:red", "tab:purple"]


def _money(value) -> str:
    return f"{float(value):,.2f}"


def _pct(value) -> str:
    return f"{float(value) * 100:.2f}%"


def _months(value) -> str:
    value = float(value)
    if value >= NEVER_PAYBACK_MONTHS:
        return "Never (does not pay back)"
    return f"{value:.1f} months"


def _orders(value) -> str:
    value = float(value)
    if value >= UNREACHABLE_ORDERS:
        return "Not reachable (contribution <= 0)"
    return f"{value:.1f} orders/day"


def _table(headers: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    lines.append("")
    return "\n".join(lines)


def _draw_break_even_chart(project: Project, results: dict, path: Path) -> None:
    """Plot revenue and total cost lines for several price scenarios with break-even points."""
    scenarios = break_even_scenarios(project, results)
    orders = float(results["predicted_daily_orders"])
    finite = [s["break_even_daily_orders"] for s in scenarios if s["break_even_daily_orders"] < UNREACHABLE_ORDERS]
    x_max = max([orders * 1.5, 10.0] + [value * 1.5 for value in finite])
    xs = [x_max * i / 100.0 for i in range(101)]

    fig, ax = plt.subplots(figsize=(9, 5.5))
    for index, scenario in enumerate(scenarios):
        color = CHART_COLORS[index % len(CHART_COLORS)]
        price = scenario["price"]
        variable = scenario["variable_cost_per_order"]
        fixed = scenario["fixed_costs"]
        revenue = [x * DAYS_PER_MONTH * price for x in xs]
        cost = [fixed + x * DAYS_PER_MONTH * variable for x in xs]
        ax.plot(xs, revenue, color=color, label=f"Revenue ({scenario['label']})")
        ax.plot(xs, cost, color=color, linestyle="--", label=f"Total cost ({scenario['label']})")
        break_even = scenario["break_even_daily_orders"]
        if break_even < UNREACHABLE_ORDERS:
            point_y = break_even * DAYS_PER_MONTH * price
            ax.scatter([break_even], [point_y], color=color, zorder=5)
            ax.annotate(
                f"BE {break_even:.0f}",
                (break_even, point_y),
                textcoords="offset points",
                xytext=(5, 8),
                fontsize=8,
            )

    ax.axvline(orders, color="black", linestyle=":", label=f"Predicted orders ({orders:.0f}/day)")
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=7, loc="upper left")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _benchmark_rows(project: Project, results: dict) -> list[list]:
    revenue = float(results.get("monthly_revenue", 0.0))
    cost_structure = results.get("cost_structure", {})
    fixed = cost_structure.get("fixed", {})
    items = [
        ("Ingredient cost ratio", project.ingredient_cost_ratio, "ingredient_cost_ratio"),
        ("Packaging cost ratio", project.packaging_cost_ratio, "packaging_cost_ratio"),
        ("Commission rate", project.commission_rate, "commission_rate"),
        ("Platform fee rate", project.platform_fee_rate, "platform_fee_rate"),
        ("Gross profit margin", results["gross_profit_margin"], "gross_profit_margin"),
    ]
    if revenue > 0:
        items += [
            ("Rent-to-revenue", fixed.get("rent", 0.0) / revenue, "rent_to_revenue"),
            ("Labor-to-revenue", fixed.get("labor", 0.0) / revenue, "labor_to_revenue"),
            ("Marketing-to-revenue", fixed.get("marketing", 0.0) / revenue, "marketing_to_revenue"),
        ]
    rows = []
    for label, value, key in items:
        low, high = INDUSTRY_BENCHMARKS[key]
        if value > high:
            status = "above benchmark"
        elif value < low:
            status = "below benchmark"
        else:
            status = "within benchmark"
        rows.append([label, _pct(value), f"{low:.0%} - {high:.0%}", status])
    return rows


def _render_markdown(project: Project, results: dict, chart_name: str) -> str:
    prediction = results.get("prediction", {})
    cost_structure = results.get("cost_structure", {})
    fixed = cost_structure.get("fixed", {})
    variable = cost_structure.get("variable", {})
    revenue = float(results.get("monthly_revenue", 0.0))
    orders = float(results["predicted_daily_orders"])
    lines: list[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("Generated by the Satellite Store Business Planning and Forecasting System.")
    add("")

    add("## 1. Project Overview")
    add("")
    add(_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Coordinates (longitude, latitude)", f"{project.longitude:.5f}, {project.latitude:.5f}"],
            ["Initial investment (CNY)", _money(project.initial_investment)],
        ],
    ))

    add("## 2. Key Performance Indicators")
    add("")
    add(_table(
        ["Indicator", "Value"],
        [
            ["Average daily orders", f"{orders:.1f}"],
            ["Customer unit price (CNY, after subsidy)", _money(results.get("customer_unit_price", 0.0))],
            ["Average item price (CNY)", _money(results["avg_item_price"])],
            ["Monthly revenue (CNY)", _money(revenue)],
            ["Gross profit margin", _pct(results["gross_profit_margin"])],
            ["Monthly net profit (CNY)", _money(results["net_profit"])],
            ["Payback period", _months(results["payback_period_months"])],
            ["Break-even daily orders", _orders(results.get("break_even_daily_orders", UNREACHABLE_ORDERS))],
        ],
    ))

    add("## 3. Order Volume Forecast")
    add("")
    add("Three-tier conversion chain: exposure -> in-store conversion -> order conversion.")
    add("")
    add(_table(
        ["Stage", "Value"],
        [
            ["Exposure visits per day", f"{prediction.get('exposure_visits', 0.0):.1f}"],
            ["Location factor", f"{prediction.get('location_factor', 1.0):.2f}"],
            ["Category match score", f"{prediction.get('category_match', 0.0):.3f}"],
            ["Category influence factor", f"{prediction.get('category_influence', 1.0):.2f}"],
            ["In-store conversion rate", _pct(prediction.get("in_store_rate", 0.0))],
            ["Platform subsidy rate", _pct(prediction.get("subsidy_rate", 0.0))],
            ["Price elasticity coefficient", f"{prediction.get('price_elasticity', 0.0):.2f}"],
            ["Order conversion rate", _pct(prediction.get("order_conversion_rate", 0.0))],
        ],
    ))
    period_orders = prediction.get("period_orders", {})
    add(_table(
        ["Period", "Average daily orders"],
        [[name.capitalize(), f"{value:.1f}"] for name, value in period_orders.items()],
    ))
    curve = prediction.get("weekly_curve", [])
    add(_table(
        ["Day of week", "Orders per day (STL fluctuation curve)"],
        [[day, f"{value:.1f}"] for day, value in zip(WEEK_DAYS, curve)],
    ))

    add("## 4. Cost Structure (monthly, CNY)")
    add("")
    cost_rows = []
    for label, value in fixed.items():
        share = _pct(value / revenue) if revenue > 0 else "-"
        cost_rows.append([f"Fixed - {label}", _money(value), share])
    for label, value in variable.items():
        share = _pct(value / revenue) if revenue > 0 else "-"
        cost_rows.append([f"Variable - {label}", _money(value), share])
    add(_table(["Cost item", "Monthly amount", "Share of revenue"], cost_rows))

    add("### Industry benchmark comparison")
    add("")
    add(_table(["Metric", "Value", "Benchmark", "Status"], _benchmark_rows(project, results)))

    add("## 5. Contribution Margin Analysis")
    add("")
    add(_table(
        ["Metric", "Value"],
        [
            ["Variable cost per order (CNY)", _money(results.get("variable_cost_per_order", 0.0))],
            ["Contribution per order (CNY)", _money(results.get("contribution_per_order", 0.0))],
            ["Ingredient bulk discount applied", _pct(results.get("ingredient_discount", 0.0))],
            ["Delivery commission subsidy applied", "Yes" if results.get("delivery_subsidy_applied") else "No"],
        ],
    ))
    add(_table(
        ["Category", "Mix-weighted contribution per order (CNY)"],
        [[name, _money(value)] for name, value in results.get("category_contribution", {}).items()],
    ))

    add("## 6. Break-even Analysis")
    add("")
    scenario_rows = []
    for scenario in break_even_scenarios(project, results):
        break_even = scenario["break_even_daily_orders"]
        if break_even < UNREACHABLE_ORDERS:
            be_text = f"{break_even:.1f}"
            safety = f"{(orders - break_even) / orders * 100:.1f}%" if orders > 0 else "-"
        else:
            be_text = "Not reachable"
            safety = "-"
        scenario_rows.append([scenario["label"], _money(scenario["price"]), be_text, f"{orders:.1f}", safety])
    add(_table(
        ["Scenario", "Item price (CNY)", "Break-even daily orders", "Predicted daily orders", "Margin of safety"],
        scenario_rows,
    ))
    add(f"![Break-even analysis chart]({chart_name})")
    add("")

    add("## 7. Sensitivity Ranking")
    add("")
    add("Change in monthly net profit (CNY) when each driver increases by 10%, ranked by absolute impact.")
    add("")
    add(_table(
        ["Rank", "Driver", "Net profit change (CNY)"],
        [[index, name, f"{delta:+,.2f}"] for index, (name, delta) in enumerate(results.get("sensitivity_analysis", []), 1)],
    ))

    add("## 8. Suggestions")
    add("")
    for suggestion in results.get("suggestions", []):
        add(f"- {suggestion}")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart; return the report path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_name = f"{project.name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    _draw_break_even_chart(project, results, chart_path)

    markdown = _render_markdown(project, results, chart_name)
    safe_stem = "".join(ch if (ch.isalnum() or ch in "-_") else "_" for ch in project.name).strip("_") or "project"
    report_path = EVALUATION_DIR / f"{safe_stem}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
