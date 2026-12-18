"""Markdown feasibility report generation with break-even and sensitivity charts."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import List, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import DAYS_PER_MONTH, perform_sensitivity_analysis  # noqa: E402
from ..core.validation import (  # noqa: E402
    BENCHMARKS,
    BENCHMARK_HIGHER_IS_BETTER,
    validate_project,
)


EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _payback_text(value: float) -> str:
    if value < 0:
        return "Not recovered within the forecast horizon"
    return f"{value:.1f} months"


def _draw_break_even_chart(project, results: dict, chart_path: Path) -> None:
    price = float(results["avg_item_price"])
    variable_ratio = float(results["variable_cost_ratio"])
    fixed = float(results["monthly_fixed_costs"])
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    x_max = max(orders * 1.6, break_even * 1.6 if break_even > 0 else 0.0, 10.0)
    xs = [x_max * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    total_cost = [fixed + r * variable_ratio for r in revenue]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, total_cost, label="Monthly total cost", color="tab:orange")
    if break_even > 0:
        be_revenue = break_even * DAYS_PER_MONTH * price
        ax.scatter([break_even], [be_revenue], color="red", zorder=5,
                   label=f"Break-even ({break_even:.1f} orders/day)")
    forecast_revenue = orders * DAYS_PER_MONTH * price
    ax.scatter([orders], [forecast_revenue], color="green", zorder=5,
               label=f"Forecast ({orders:.1f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Cost-Volume-Profit Analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)


def _draw_sensitivity_chart(project, sensitivity: List[Tuple[str, float]], chart_path: Path) -> None:
    ordered = list(reversed(list(sensitivity)))
    labels = [str(item[0]) for item in ordered]
    values = [float(item[1]) for item in ordered]
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.barh(labels, values, color="steelblue")
    ax.set_xlabel("Swing in monthly net profit for a +/-10% change")
    ax.set_title(f"Sensitivity Ranking: {project.name}")
    ax.grid(True, axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)


def _benchmark_rows(results: dict) -> List[str]:
    revenue = float(results.get("monthly_revenue", 0.0))
    amounts = results.get("monthly_amounts", {})

    def ratio(key: str) -> float:
        return float(amounts.get(key, 0.0)) / revenue if revenue > 0 else 0.0

    values = {
        "gross_profit_margin": float(results.get("gross_profit_margin", 0.0)),
        "ingredient_cost_ratio": ratio("ingredient"),
        "labor_cost_ratio": ratio("labor"),
        "rent_cost_ratio": ratio("rent"),
        "net_profit_margin": float(results.get("net_profit_margin", 0.0)),
        "payback_period_months": float(results.get("payback_period_months", -1.0)),
    }
    rows = []
    for key, benchmark in BENCHMARKS.items():
        value = values[key]
        higher_better = BENCHMARK_HIGHER_IS_BETTER[key]
        if key == "payback_period_months":
            value_text = _payback_text(value)
            meets = 0 <= value <= benchmark.value
        elif key == "gross_profit_margin" or key.endswith("margin") or key.endswith("ratio"):
            value_text = _pct(value)
            bench_text = _pct(benchmark.value)
            meets = value >= benchmark.value if higher_better else value <= benchmark.value
            rows.append(
                f"| {benchmark.metric_name} | {value_text} | {bench_text} | "
                f"{'Meets' if meets else 'Below benchmark' if higher_better else 'Above benchmark'} |"
            )
            continue
        else:
            value_text = f"{value:.2f}"
            meets = value <= benchmark.value
        bench_text = f"{benchmark.value:.1f}"
        status = "Meets" if meets else "Does not meet"
        rows.append(f"| {benchmark.metric_name} | {value_text} | {bench_text} | {status} |")
    return rows


def _build_markdown(project, results: dict, chart_name: str, sensitivity_chart_name: str) -> str:
    lines: List[str] = []
    add = lines.append
    details = results.get("forecast_details", {})
    sensitivity = results.get("sensitivity_analysis", [])
    suggestions = results.get("suggestions", [])
    errors, warnings = validate_project(project)

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"*Generated at {datetime.now():%Y-%m-%d %H:%M:%S}*")
    add("")

    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("|---|---|")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Coordinates (latitude, longitude) | {project.latitude:.6f}, {project.longitude:.6f} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value | Unit |")
    add("|---|---|---|")
    add(f"| Average daily order volume | {results['predicted_daily_orders']:.1f} | orders/day |")
    add(f"| Customer unit price (base) | {_money(results['avg_item_price'])} | currency |")
    add(f"| Customer unit price (after subsidy) | {_money(details.get('effective_customer_price', results['avg_item_price']))} | currency |")
    add(f"| Gross profit margin | {_pct(results['gross_profit_margin'])} | % |")
    add(f"| Net profit (monthly) | {_money(results['net_profit'])} | currency |")
    add(f"| Net profit (annual) | {_money(results['annual_net_profit'])} | currency |")
    add(f"| Payback period | {_payback_text(results['payback_period_months'])} | months |")
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    add("| Conversion stage | Rate / Factor | Basis |")
    add("|---|---|---|")
    for stage in details.get("conversion_stages", []):
        add(f"| {stage['stage_name']} | {stage['rate']:.4f} | {stage['basis']} |")
    add("")
    add(f"- Platform subsidy rate: {_pct(details.get('platform_subsidy_rate', 0.0))}")
    add(f"- Price elasticity coefficient: {details.get('price_elasticity', 0.0):.2f}")
    add(f"- Category influence factor: {details.get('category_influence', 1.0):.2f}")
    add("")
    curves = details.get("fluctuation_curves", {})
    if curves:
        add("### Order volume fluctuation curves (STL decomposition)")
        add("")
        add("| Period type | Daily order values |")
        add("|---|---|")
        for period, payload in curves.items():
            values = ", ".join(f"{v:.1f}" for v in payload["values"])
            add(f"| {period} | {values} |")
        add("")

    add("## 4. Cost Structure")
    add("")
    add("| Cost item | Type | Category | Monthly amount | Share of revenue |")
    add("|---|---|---|---|---|")
    revenue = results["monthly_revenue"]
    for item in results["cost_items"]:
        share = item["amount"] / revenue if revenue > 0 else 0.0
        add(f"| {item['name']} | {item['cost_type']} | {item['category']} | "
            f"{_money(item['amount'])} | {_pct(share)} |")
    add("")
    discounts = results.get("tier_discounts", {})
    add(f"- Ingredient bulk-purchase discount applied: {_pct(discounts.get('ingredient_bulk_purchase', 0.0))}")
    add(f"- Delivery subsidy discount applied: {_pct(discounts.get('delivery_subsidy', 0.0))}")
    add(f"- Monthly revenue: {_money(revenue)}")
    add(f"- Monthly fixed costs: {_money(results['monthly_fixed_costs'])}")
    add(f"- Monthly variable costs: {_money(results['monthly_variable_costs'])}")
    add("")

    add("## 5. Contribution Margin Analysis")
    add("")
    add(f"- Contribution margin per order: {_money(results['contribution_margin_per_order'])}")
    add(f"- Variable cost ratio: {_pct(results['variable_cost_ratio'])}")
    add("")
    add("| Category | Share of orders | Unit contribution | Weighted contribution |")
    add("|---|---|---|---|")
    for name, payload in results.get("contribution_by_category", {}).items():
        add(f"| {name} | {_pct(payload['share'])} | {_money(payload['unit_contribution'])} | "
            f"{_money(payload['weighted_contribution'])} |")
    add("")

    add("## 6. Break-even (Cost-Volume-Profit) Analysis")
    add("")
    be_daily = results["break_even_daily_orders"]
    be_revenue = results["break_even_monthly_revenue"]
    if be_daily > 0:
        add(f"- Break-even daily orders: {be_daily:.1f}")
        add(f"- Break-even monthly revenue: {_money(be_revenue)}")
        add(f"- Safety margin over break-even: {(results['predicted_daily_orders'] / be_daily - 1) * 100:.1f}%")
    else:
        add("- Break-even is not reachable: contribution margin is not positive.")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 7. Sensitivity Ranking")
    add("")
    add("Factors are ranked by the swing in monthly net profit caused by a +/-10% change.")
    add("")
    add("| Rank | Factor | Net profit swing |")
    add("|---|---|---|")
    for rank, (factor, impact) in enumerate(sensitivity, start=1):
        add(f"| {rank} | {factor} | {_money(impact)} |")
    add("")
    if sensitivity:
        add("Key factors affecting profitability:")
        add("")
        for rank, (factor, impact) in enumerate(sensitivity[:3], start=1):
            add(f"{rank}. {factor} (swing {_money(impact)})")
        add("")
    add(f"![Sensitivity ranking]({sensitivity_chart_name})")
    add("")

    add("## 8. Benchmark Comparison")
    add("")
    add("| Metric | Project value | Benchmark | Status |")
    add("|---|---|---|---|")
    lines.extend(_benchmark_rows(results))
    add("")

    add("## 9. Improvement Suggestions")
    add("")
    for index, suggestion in enumerate(suggestions, start=1):
        add(f"{index}. {suggestion}")
    add("")

    add("## 10. Data Validation Notes")
    add("")
    if not errors and not warnings:
        add("No validation issues found.")
    for message in errors:
        add(f"- Error: {message}")
    for message in warnings:
        add(f"- Warning: {message}")
    add("")
    return "\n".join(lines)


def generate_md_report(project, analysis_results) -> str:
    """Generate the Markdown feasibility report and charts.

    Writes ``<name>_feasibility_report.md``, ``<name>_break_even_chart.png`` and
    ``<name>_sensitivity_chart.png`` into EVALUATION_DIR and returns the path
    of the written Markdown file.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_name = f"{project.name}_break_even_chart.png"
    sensitivity_chart_name = f"{project.name}_sensitivity_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    sensitivity_chart_path = EVALUATION_DIR / sensitivity_chart_name

    if results["break_even_daily_orders"] > 0:
        _draw_break_even_chart(project, results, chart_path)
    else:
        _draw_break_even_chart(project, results, chart_path)
    _draw_sensitivity_chart(project, results.get("sensitivity_analysis", []), sensitivity_chart_path)

    markdown = _build_markdown(project, results, chart_name, sensitivity_chart_name)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    with open(md_path, "w", encoding="utf-8") as handle:
        handle.write(markdown)
    return str(md_path)
