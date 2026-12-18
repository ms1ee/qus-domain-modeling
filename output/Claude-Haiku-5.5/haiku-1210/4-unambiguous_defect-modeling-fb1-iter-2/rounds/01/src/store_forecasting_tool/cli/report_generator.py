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
    DAYS_PER_MONTH,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR: Path = Path(__file__).resolve().parents[3] / "evaluation"
SCENARIO_MULTIPLIERS: tuple[float, ...] = (0.70, 0.85, 1.00, 1.15, 1.30)
REQUIRED_RESULT_KEYS: tuple[str, ...] = (
    "predicted_daily_orders",
    "customer_unit_price",
    "net_profit",
    "monthly_revenue",
    "monthly_fixed_cost",
    "variable_cost_per_order",
    "break_even_daily_orders",
    "cost_breakdown",
)


def _num(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _fmt_money(value: float) -> str:
    if not math.isfinite(value):
        return "N/A"
    return f"{value:,.2f}"


def _fmt_pct(value: float) -> str:
    if not math.isfinite(value):
        return "N/A"
    return f"{value:.2%}"


def _fmt_payback(value: float) -> str:
    if not math.isfinite(value):
        return "Never pays back"
    return f"{value:.1f}"


def _fmt_breakeven(value: float) -> str:
    if not math.isfinite(value):
        return "Not reachable (no positive unit contribution)"
    return f"{value:.1f} orders/day"


def _table(headers: list[str], rows: list[list[Any]]) -> str:
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        out.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(out)


def _complete_results(project: Project, analysis_results: dict | None) -> dict:
    """Merge the supplied results with any missing analysis outputs."""
    results = dict(analysis_results or {})
    if not all(key in results for key in REQUIRED_RESULT_KEYS):
        base = analyze_costs_and_profits(project, predict_daily_orders(project))
        base.update(results)
        results = base
    if not all(key in results for key in ("sensitivity_analysis", "suggestions", "benchmark_comparison")):
        extra = perform_sensitivity_analysis(project, results)
        for key, value in extra.items():
            results.setdefault(key, value)
    return results


def _build_scenarios(results: dict) -> list[dict]:
    predicted = _num(results.get("predicted_daily_orders"))
    price = _num(results.get("customer_unit_price"))
    variable_per_order = _num(results.get("variable_cost_per_order"))
    fixed = _num(results.get("monthly_fixed_cost"))
    scenarios: list[dict] = []
    for multiplier in SCENARIO_MULTIPLIERS:
        orders = predicted * multiplier
        monthly_orders = orders * DAYS_PER_MONTH
        revenue = monthly_orders * price
        total_cost = fixed + monthly_orders * variable_per_order
        if abs(multiplier - 1.0) < 1e-9:
            name = "Base forecast"
        else:
            name = f"Orders {multiplier - 1.0:+.0%}"
        scenarios.append(
            {
                "scenario_name": name,
                "order_volume": orders,
                "total_revenue": revenue,
                "total_cost": total_cost,
                "profit": revenue - total_cost,
            }
        )
    return scenarios


def _draw_break_even_chart(
    project: Project,
    results: dict,
    path: Path,
) -> None:
    predicted = _num(results.get("predicted_daily_orders"))
    price = _num(results.get("customer_unit_price"))
    variable_per_order = _num(results.get("variable_cost_per_order"))
    fixed = _num(results.get("monthly_fixed_cost"))
    breakeven = _num(results.get("break_even_daily_orders"), math.inf)

    upper = [predicted * 1.6, 10.0]
    if math.isfinite(breakeven):
        upper.append(breakeven * 1.5)
    x_max = max(upper)
    xs = [x_max * i / 100.0 for i in range(101)]
    revenue_line = [x * DAYS_PER_MONTH * price for x in xs]
    cost_line = [fixed + x * DAYS_PER_MONTH * variable_per_order for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5), dpi=120)
    ax.plot(xs, revenue_line, label="Monthly revenue", color="#2E86AB", linewidth=2)
    ax.plot(xs, cost_line, label="Monthly total cost", color="#D1495B", linewidth=2)
    if math.isfinite(breakeven):
        be_amount = breakeven * DAYS_PER_MONTH * price
        ax.axvline(breakeven, linestyle="--", color="#555555", linewidth=1)
        ax.scatter([breakeven], [be_amount], color="#2B2D42", zorder=5, label="Break-even point")
        ax.annotate(
            f"Break-even: {breakeven:.1f} orders/day",
            xy=(breakeven, be_amount),
            xytext=(10, 15),
            textcoords="offset points",
        )
    ax.scatter(
        [predicted],
        [predicted * DAYS_PER_MONTH * price],
        color="#EDAE49",
        zorder=6,
        s=60,
        label="Forecast operating point",
    )
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (yuan)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def _render_markdown(
    project: Project,
    results: dict,
    scenarios: list[dict],
    chart_name: str,
) -> str:
    predicted = _num(results.get("predicted_daily_orders"))
    price = _num(results.get("customer_unit_price"), _num(results.get("avg_item_price")))
    gross_margin = _num(results.get("gross_profit_margin"))
    net_profit = _num(results.get("net_profit"))
    payback = _num(results.get("payback_period_months"), math.inf)
    breakeven = _num(results.get("break_even_daily_orders"), math.inf)
    revenue = _num(results.get("monthly_revenue"))
    breakdown: dict = results.get("cost_breakdown", {})
    curves: dict = results.get("period_order_curves", {})
    sensitivity: list = results.get("sensitivity_analysis", [])
    suggestions: list = results.get("suggestions", [])
    benchmarks: list = results.get("benchmark_comparison", [])
    tier_notes: list = results.get("tier_notes", [])

    lines: list[str] = []
    add = lines.append

    add(f"# Store Feasibility Report: {project.name}")
    add("")
    add(f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}")
    add("")

    add("## 1. Store Profile")
    add("")
    add(
        _table(
            ["Item", "Value"],
            [
                ["City", project.city or "-"],
                ["Region / area", project.area or "-"],
                ["Business district type", project.business_circle_type or "-"],
                ["Coordinates (longitude, latitude)", f"{project.longitude:.5f}, {project.latitude:.5f}"],
                ["Daily passing customers", f"{project.daily_customers:,.0f}"],
            ],
        )
    )
    add("")
    add("### Category composition")
    add("")
    normalized = project.normalized_categories()
    if normalized:
        add(_table(["Category", "Share"], [[name, f"{share:.1%}"] for name, share in normalized.items()]))
    else:
        add("No category composition provided.")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add(
        _table(
            ["KPI", "Value", "Unit"],
            [
                ["Average daily orders", f"{predicted:.1f}", "orders/day"],
                ["Customer unit price", f"{price:.2f}", "yuan"],
                ["Gross profit margin", _fmt_pct(gross_margin), "%"],
                ["Net profit", _fmt_money(net_profit), "yuan/month"],
                ["Payback period", _fmt_payback(payback), "months"],
            ],
        )
    )
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    add(
        _table(
            ["Forecast stage", "Value"],
            [
                ["Exposure (location-adjusted passing customers)", f"{_num(results.get('exposure_volume')):,.1f}"],
                ["Category match factor", f"{_num(results.get('category_match')):.3f}"],
                ["In-store conversion rate", _fmt_pct(_num(results.get("in_store_conversion_rate")))],
                ["Platform subsidy rate", _fmt_pct(_num(results.get("platform_subsidy_rate")))],
                ["Price elasticity coefficient", f"{_num(results.get('price_elasticity_coefficient')):.2f}"],
                ["Order conversion rate", _fmt_pct(_num(results.get("order_conversion_rate")))],
            ],
        )
    )
    add("")
    add("### Order volume fluctuation curves (STL decomposition)")
    add("")
    add(
        _table(
            ["Period type", "Average daily orders"],
            [
                ["Weekday", f"{_num(curves.get('weekday')):.1f}"],
                ["Weekend", f"{_num(curves.get('weekend')):.1f}"],
                ["Holiday", f"{_num(curves.get('holiday')):.1f}"],
            ],
        )
    )
    add("")

    add("## 4. Cost Structure")
    add("")
    cost_labels = {
        "ingredient": "Ingredients (variable)",
        "packaging": "Packaging (variable)",
        "commission": "Commission (variable)",
        "platform_fee": "Platform fee (variable)",
        "rent": "Rent (fixed)",
        "labor": "Core personnel salaries (fixed)",
        "marketing": "Promotional expenses (fixed)",
        "depreciation": "Equipment depreciation (fixed)",
    }
    cost_rows = []
    for key, label in cost_labels.items():
        amount = _num(breakdown.get(key))
        share = amount / revenue if revenue > 0 else 0.0
        cost_rows.append([label, _fmt_money(amount), f"{share:.1%}"])
    add(_table(["Cost item", "Monthly amount (yuan)", "Share of revenue"], cost_rows))
    add("")
    add(f"- Monthly revenue: {_fmt_money(revenue)} yuan")
    add(f"- Monthly variable cost: {_fmt_money(_num(results.get('monthly_variable_cost')))} yuan")
    add(f"- Monthly fixed cost: {_fmt_money(_num(results.get('monthly_fixed_cost')))} yuan")
    add(f"- Unit contribution per order: {_fmt_money(_num(results.get('unit_contribution')))} yuan")
    add(f"- Contribution margin ratio: {_fmt_pct(_num(results.get('contribution_margin_ratio')))}")
    if tier_notes:
        add("- Tiered cost structure applied:")
        for note in tier_notes:
            add(f"  - {note}")
    add("")
    category_contributions: dict = results.get("category_contributions", {})
    if category_contributions:
        add("### Category contribution (estimated, per order)")
        add("")
        add(
            _table(
                ["Category", "Unit contribution (yuan)"],
                [[name, f"{value:.2f}"] for name, value in category_contributions.items()],
            )
        )
        add("")

    add("## 5. Break-even Analysis")
    add("")
    add(f"- Break-even volume: {_fmt_breakeven(breakeven)}")
    add(f"- Forecast daily orders: {predicted:.1f}")
    if math.isfinite(breakeven) and breakeven > 0:
        add(f"- Safety margin: {(predicted - breakeven) / breakeven:+.1%} relative to break-even")
    add("")
    add(
        _table(
            ["Scenario", "Daily orders", "Revenue (yuan/month)", "Total cost (yuan/month)", "Profit (yuan/month)"],
            [
                [
                    item["scenario_name"],
                    f"{item['order_volume']:.1f}",
                    _fmt_money(item["total_revenue"]),
                    _fmt_money(item["total_cost"]),
                    _fmt_money(item["profit"]),
                ]
                for item in scenarios
            ],
        )
    )
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    add("Monthly net profit swing for a +/-10% change of each driver (largest first).")
    add("")
    add(
        _table(
            ["Rank", "Factor", "Net profit swing (yuan/month)"],
            [[rank, factor, f"{_num(swing):,.2f}"] for rank, (factor, swing) in enumerate(sensitivity, start=1)],
        )
    )
    add("")

    add("## 7. Key Factors Affecting Profitability")
    add("")
    if sensitivity:
        for rank, (factor, swing) in enumerate(sensitivity[:3], start=1):
            add(f"{rank}. **{factor}**: swing of {_num(swing):,.0f} yuan per month for a 10% change.")
    else:
        add("No sensitivity information available.")
    add("")

    add("## 8. Benchmark Comparison")
    add("")
    if benchmarks:
        rows = []
        for item in benchmarks:
            value = _num(item.get("value"))
            if item.get("metric") == "payback_period_months":
                shown = _fmt_payback(value)
            else:
                shown = _fmt_pct(value) if item.get("unit") == "ratio" else f"{value:.2f}"
            bench_value = _num(item.get("benchmark"))
            bench_shown = _fmt_pct(bench_value) if item.get("unit") == "ratio" else f"{bench_value:.1f}"
            rows.append([item.get("metric"), shown, bench_shown, item.get("status")])
        add(_table(["Metric", "Project", "Benchmark", "Status"], rows))
    else:
        add("No benchmark comparison available.")
    add("")

    add("## 9. Improvement Suggestions")
    add("")
    if suggestions:
        for index, text in enumerate(suggestions, start=1):
            add(f"{index}. {text}")
    else:
        add("No suggestions generated.")
    add("")

    add("## 10. Assumptions and Methodology")
    add("")
    add("- Order forecast: exposure (location factor) x in-store conversion (category match) "
        "x order conversion (price sensitivity to the platform subsidy).")
    add("- Price response: order conversion scales by (1 + elasticity x subsidy rate); the "
        "customer unit price is reduced by the subsidy rate.")
    add("- Fluctuation curves: STL decomposition (period = 7) of a simulated daily series "
        "covering weekday, weekend and holiday effects.")
    add("- Costs are monthly (30 days); equipment depreciation is spread over 36 months.")
    add("- Payback period = initial investment / monthly cash flow (before depreciation).")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart (PNG).

    ``analysis_results`` is the ``analyze_costs_and_profits`` result, with or without the
    ``perform_sensitivity_analysis`` keys merged in.  Returns the path of the written
    Markdown file as a string.
    """
    results = _complete_results(project, analysis_results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    scenarios = _build_scenarios(results)
    _draw_break_even_chart(project, results, chart_path)
    markdown = _render_markdown(project, results, scenarios, chart_path.name)
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
