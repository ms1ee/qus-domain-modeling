"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    benchmark_metrics,
    break_even_daily_orders,
    break_even_scenarios,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..config import BENCHMARKS  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validation import compare_with_benchmarks, validate_project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value:.1%}"


def _save_break_even_chart(project: Project, scenarios: List[Dict[str, float]], break_even: float, orders: float) -> Path:
    volumes = [row["order_volume"] for row in scenarios]
    profits = [row["monthly_net_profit"] for row in scenarios]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(volumes, profits, marker="o", color="#1f77b4", label="Monthly net profit")
    ax.axhline(0.0, color="gray", linestyle="--", linewidth=1)
    if break_even > 0:
        ax.axvline(break_even, color="red", linestyle=":", label=f"Break-even ({break_even:.1f} orders/day)")
    ax.axvline(orders, color="green", linestyle="-.", label=f"Forecast ({orders:.1f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _verdict(results: Dict[str, Any]) -> str:
    net = float(results.get("net_profit", 0.0))
    payback = float(results.get("payback_period_months", -1.0))
    if net > 0 and 0 <= payback <= BENCHMARKS["payback_period_months"]:
        return "Feasible: profitable with payback within the benchmark."
    if net > 0 and payback >= 0:
        return "Feasible with caution: profitable, but payback exceeds the benchmark."
    return "Not feasible under current assumptions: the store does not generate positive net profit."


def generate_md_report(project, analysis_results) -> str:
    """Write a feasibility analysis report in Markdown and return the written file path."""
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        extra = perform_sensitivity_analysis(project, results)
        for key, value in extra.items():
            results.setdefault(key, value)

    prediction = predict_daily_orders(project)
    orders = float(results.get("predicted_daily_orders", prediction["daily_orders"]))
    break_even = break_even_daily_orders(project, results)
    scenarios = break_even_scenarios(project, results, steps=20)
    chart_path = _save_break_even_chart(project, scenarios, break_even, orders)
    bench = benchmark_metrics(project, results)
    validation = validate_project(project)
    curves = prediction["volume_fluctuation"]

    lines: List[str] = []
    add = lines.append
    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    add("")
    add(f"**Verdict:** {_verdict(results)}")
    add("")

    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Longitude / Latitude | {project.longitude:.6f} / {project.latitude:.6f} |")
    add("")

    add("## 2. Category Composition")
    add("")
    add("| Category | Proportion | Unit price | Unit contribution | Contribution margin |")
    add("| --- | --- | --- | --- | --- |")
    for row in results.get("category_contributions", []):
        add(
            f"| {row['category']} | {_pct(row['proportion'])} | {_money(row['unit_price'])} | "
            f"{_money(row['unit_contribution'])} | {_pct(row['contribution_margin_rate'])} |"
        )
    if not results.get("category_contributions"):
        add("| - | - | - | - | - |")
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    add("| Stage | Value |")
    add("| --- | --- |")
    add(f"| Exposure (daily) | {prediction['exposure']:.1f} |")
    add(f"| Location factor | {prediction['location_factor']:.2f} |")
    add(f"| Category match | {prediction['category_match']:.3f} |")
    add(f"| In-store conversion rate | {_pct(prediction['in_store_conversion_rate'])} |")
    add(f"| Platform subsidy rate | {_pct(prediction['subsidy_rate'])} |")
    add(f"| Price elasticity | {prediction['price_elasticity']:.2f} |")
    add(f"| Order conversion rate | {_pct(prediction['order_conversion_rate'])} |")
    add(f"| Category influence factor | {prediction['category_influence_factor']:.2f} |")
    add("")
    add(f"Volume fluctuation ({curves['decomposition_method']}):")
    add("")
    add(f"- Weekday orders (Mon-Fri): {', '.join(f'{v:.1f}' for v in curves['weekday'])}")
    add(f"- Weekend orders (Sat-Sun): {', '.join(f'{v:.1f}' for v in curves['weekend'])}")
    add(f"- Holiday orders: {', '.join(f'{v:.1f}' for v in curves['holiday'])} (uplift {curves['holiday_uplift']:.2f}x)")
    add("")

    add("## 4. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("| --- | --- |")
    add(f"| Average daily orders | {orders:.1f} |")
    add(f"| Customer unit price | {_money(float(results.get('avg_item_price', 0.0)))} |")
    add(f"| Gross profit margin | {_pct(float(results.get('gross_profit_margin', 0.0)))} |")
    add(f"| Net profit (monthly) | {_money(float(results.get('net_profit', 0.0)))} |")
    payback = float(results.get("payback_period_months", -1.0))
    payback_text = "never pays back" if payback < 0 else f"{payback:.1f} months"
    add(f"| Payback period | {payback_text} |")
    add("")

    add("## 5. Monthly Cost Structure")
    add("")
    add("| Item | Monthly amount |")
    add("| --- | --- |")
    add(f"| Revenue | {_money(float(results.get('monthly_revenue', 0.0)))} |")
    add(f"| Gross profit | {_money(float(results.get('monthly_gross_profit', 0.0)))} |")
    add(f"| Variable costs | {_money(float(results.get('monthly_variable_cost', 0.0)))} |")
    add(f"| Contribution | {_money(float(results.get('monthly_contribution', 0.0)))} |")
    add(f"| Fixed costs (incl. depreciation) | {_money(float(results.get('monthly_fixed_cost', 0.0)))} |")
    add("")

    add("## 6. Break-even Analysis")
    add("")
    if break_even < 0:
        add("Break-even is unreachable: each order loses money at current cost levels.")
    else:
        add(f"Break-even volume: **{break_even:.1f} orders per day** (forecast: {orders:.1f}).")
    add("")
    add("| Daily orders | Monthly revenue | Monthly net profit |")
    add("| --- | --- | --- |")
    for row in scenarios[::4]:
        add(f"| {row['order_volume']:.1f} | {_money(row['monthly_revenue'])} | {_money(row['monthly_net_profit'])} |")
    add("")
    add(f"![Break-even chart]({chart_path.name})")
    add("")

    add("## 7. Sensitivity Ranking")
    add("")
    add("Change in monthly net profit when each factor increases by 10%:")
    add("")
    add("| Rank | Factor | Net profit change |")
    add("| --- | --- | --- |")
    for rank, (factor, change) in enumerate(results.get("sensitivity_analysis", []), start=1):
        add(f"| {rank} | {factor} | {_money(float(change))} |")
    add("")

    add("## 8. Benchmark Comparison")
    add("")
    for message in compare_with_benchmarks(bench):
        add(f"- {message}")
    add("")

    add("## 9. Recommendations")
    add("")
    for suggestion in results.get("suggestions", []):
        add(f"- {suggestion}")
    add("")

    add("## 10. Validation Notes")
    add("")
    if not validation["errors"] and not validation["warnings"]:
        add("- No validation issues found.")
    for message in validation["errors"]:
        add(f"- [ERROR] {message}")
    for message in validation["warnings"]:
        add(f"- [WARNING] {message}")
    add("")

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
