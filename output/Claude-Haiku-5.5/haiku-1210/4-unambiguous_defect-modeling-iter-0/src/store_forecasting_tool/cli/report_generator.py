"""Markdown feasibility report generation with break-even chart."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List

from ..analysis.cost_analyzer import perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.benchmarks import BENCHMARKS, get_benchmark, meets_benchmark
from ..core.project_models import Project

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
OPERATING_DAYS_PER_MONTH = 30


def _fmt(value: float, digits: int = 2) -> str:
    if value is None or not math.isfinite(float(value)):
        return "N/A"
    return f"{float(value):,.{digits}f}"


def _pct(value: float) -> str:
    if value is None or not math.isfinite(float(value)):
        return "N/A"
    return f"{float(value):.2%}"


def _payback_text(value: float) -> str:
    if not math.isfinite(float(value)):
        return "Never pays back under current assumptions"
    return f"{float(value):.1f} months"


def _ratio(part: float, whole: float) -> float:
    return part / whole if whole > 0 else 0.0


def _draw_break_even_chart(project: Project, results: dict, chart_path: Path) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    price = float(project.avg_item_price)
    orders = float(results.get("predicted_daily_orders", 0.0))
    fixed_monthly = float(results.get("fixed_costs_monthly", 0.0))
    var_per_order = float(results.get("variable_cost_per_order", 0.0))
    break_even = float(results.get("break_even_daily_orders", math.inf))

    max_x = max(orders * 2.0, 10.0)
    if math.isfinite(break_even):
        max_x = max(max_x, break_even * 1.5)
    steps = 60
    xs = [max_x * i / steps for i in range(steps + 1)]
    revenue_line = [price * x * OPERATING_DAYS_PER_MONTH for x in xs]
    cost_line = [fixed_monthly + var_per_order * x * OPERATING_DAYS_PER_MONTH for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue_line, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, cost_line, label="Monthly total cost", color="tab:orange")

    if math.isfinite(break_even):
        ax.axvline(break_even, linestyle="--", color="gray")
        ax.scatter([break_even], [price * break_even * OPERATING_DAYS_PER_MONTH],
                   color="red", zorder=5, label=f"Break-even ({break_even:.1f} orders/day)")

    for label, factor in (("Pessimistic (-20%)", 0.8), ("Base case", 1.0), ("Optimistic (+20%)", 1.2)):
        x = orders * factor
        ax.scatter([x], [price * x * OPERATING_DAYS_PER_MONTH], marker="o", zorder=4, label=label)

    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    chart_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _safe_name(name: str) -> str:
    return str(name).replace("/", "_").replace("\\", "_")


def _scenario_rows(project: Project, results: dict) -> List[str]:
    price = float(project.avg_item_price)
    fixed = float(results.get("fixed_costs_monthly", 0.0))
    var_per_order = float(results.get("variable_cost_per_order", 0.0))
    orders = float(results.get("predicted_daily_orders", 0.0))
    rows = []
    for label, factor in (("Pessimistic (80%)", 0.8), ("Base (100%)", 1.0), ("Optimistic (120%)", 1.2)):
        daily = orders * factor
        revenue = price * daily * OPERATING_DAYS_PER_MONTH
        cost = fixed + var_per_order * daily * OPERATING_DAYS_PER_MONTH
        rows.append(f"| {label} | {_fmt(daily)} | {_fmt(revenue)} | {_fmt(cost)} | {_fmt(revenue - cost)} |")
    return rows


def _build_markdown(project: Project, results: dict, prediction: dict, chart_name: str) -> str:
    revenue = float(results.get("monthly_revenue", 0.0))
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("## 1. Project Overview")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Coordinates (lon, lat) | {project.longitude:.4f}, {project.latitude:.4f} |")
    add(f"| Initial investment | {_fmt(project.initial_investment)} |")
    add("")
    add("Category composition:")
    add("")
    for name, ratio in project.categories.items():
        add(f"- {name}: {ratio:.1%}")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value | Unit |")
    add("| --- | --- | --- |")
    add(f"| Average daily order volume | {_fmt(results.get('predicted_daily_orders'))} | orders/day |")
    add(f"| Customer unit price (after subsidy) | {_fmt(results.get('effective_unit_price'))} | currency/order |")
    add(f"| Average item price | {_fmt(results.get('avg_item_price'))} | currency/order |")
    add(f"| Gross profit margin | {_pct(results.get('gross_profit_margin'))} | % |")
    add(f"| Net profit | {_fmt(results.get('net_profit'))} | currency/month |")
    add(f"| Net profit margin | {_pct(results.get('net_profit_margin'))} | % |")
    add(f"| Payback period | {_payback_text(results.get('payback_period_months', math.inf))} | months |")
    add("")

    add("## 3. Order Volume Fluctuation")
    add("")
    add("| Period | Order volume (orders/day) | Fluctuation rate |")
    add("| --- | --- | --- |")
    for period in prediction.get("time_period_volumes", []):
        add(f"| {period['period_type']} | {_fmt(period['order_volume'])} | {_pct(period['fluctuation_rate'])} |")
    add("")

    add("## 4. Cost Structure")
    add("")
    add("| Cost item | Type | Monthly amount | Share of revenue |")
    add("| --- | --- | --- | --- |")
    cost_items = [
        ("Ingredients", "variable", results.get("ingredient_cost_monthly", 0.0)),
        ("Packaging", "variable", results.get("packaging_cost_monthly", 0.0)),
        ("Commission", "variable", results.get("commission_monthly", 0.0)),
        ("Platform fee", "variable", results.get("platform_fee_monthly", 0.0)),
        ("Rent", "fixed", results.get("rent_monthly", 0.0)),
        ("Core labor", "fixed", results.get("labor_monthly", 0.0)),
        ("Promotion", "fixed", results.get("marketing_monthly", 0.0)),
        ("Equipment depreciation", "fixed", results.get("depreciation_monthly", 0.0)),
    ]
    for name, cost_type, amount in cost_items:
        add(f"| {name} | {cost_type} | {_fmt(amount)} | {_pct(_ratio(float(amount), revenue))} |")
    add("")
    discounts = results.get("applied_tier_discounts", {})
    add(f"Applied tiered discounts: ingredient {_pct(discounts.get('ingredient', 0.0))}, "
        f"platform fee {_pct(discounts.get('platform_fee', 0.0))}.")
    add("")
    add("Unit contribution by category:")
    add("")
    add("| Category | Order share | Unit price | Unit contribution |")
    add("| --- | --- | --- | --- |")
    for name, info in (results.get("category_contribution") or {}).items():
        add(f"| {name} | {_pct(info['order_share'])} | {_fmt(info['unit_price'])} | {_fmt(info['unit_contribution'])} |")
    add("")
    add(f"Unit contribution per order: {_fmt(results.get('unit_contribution'))}; "
        f"contribution margin ratio: {_pct(results.get('contribution_margin_ratio'))}.")
    add("")

    add("## 5. Break-even Analysis")
    add("")
    add(f"- Break-even order volume: {_fmt(results.get('break_even_daily_orders'))} orders/day")
    add(f"- Break-even monthly revenue: {_fmt(results.get('break_even_monthly_revenue'))}")
    add(f"- Fixed costs per month: {_fmt(results.get('fixed_costs_monthly'))}")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")
    add("| Scenario | Daily orders | Monthly revenue | Monthly cost | Monthly profit |")
    add("| --- | --- | --- | --- | --- |")
    lines.extend(_scenario_rows(project, results))
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    add("| Rank | Factor | Impact score |")
    add("| --- | --- | --- |")
    for rank, (factor, score) in enumerate(results.get("sensitivity_analysis", []), start=1):
        add(f"| {rank} | {factor} | {float(score):.4f} |")
    add("")
    top = results.get("sensitivity_analysis", [])[:3]
    add("Key factors affecting profitability:")
    add("")
    for factor, score in top:
        add(f"- {factor} (impact score {float(score):.4f})")
    add("")

    add("## 7. Benchmark Comparison")
    add("")
    add("| Metric | Value | Benchmark | Status | Industry standard |")
    add("| --- | --- | --- | --- | --- |")
    checks = {
        "gross_profit_margin": results.get("gross_profit_margin", 0.0),
        "net_profit_margin": results.get("net_profit_margin", 0.0),
        "labor_cost_ratio": _ratio(float(results.get("labor_monthly", 0.0)), revenue),
        "rent_cost_ratio": _ratio(float(results.get("rent_monthly", 0.0)), revenue),
        "marketing_cost_ratio": _ratio(float(results.get("marketing_monthly", 0.0)), revenue),
        "conversion_rate": project.conversion_rate,
        "payback_period_months": results.get("payback_period_months", math.inf),
    }
    for metric, value in checks.items():
        benchmark = get_benchmark(metric)
        status = "meets" if meets_benchmark(metric, value) else "below/above target"
        shown = _payback_text(value) if metric == "payback_period_months" else _pct(value)
        ref = f"{benchmark.reference_value:g}" if metric == "payback_period_months" else _pct(benchmark.reference_value)
        add(f"| {metric} | {shown} | {ref} | {status} | {benchmark.industry_standard} |")
    add("")

    add("## 8. Improvement Suggestions")
    add("")
    for index, suggestion in enumerate(results.get("suggestions", []), start=1):
        add(f"{index}. {suggestion}")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Generate the Markdown feasibility report and break-even chart.

    Returns the path of the written .md file as a string.
    """
    results: Dict[str, object] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    safe = _safe_name(project.name)
    chart_path = EVALUATION_DIR / f"{safe}_break_even_chart.png"
    _draw_break_even_chart(project, results, chart_path)

    markdown = _build_markdown(project, results, prediction, chart_path.name)
    md_path = EVALUATION_DIR / f"{safe}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
