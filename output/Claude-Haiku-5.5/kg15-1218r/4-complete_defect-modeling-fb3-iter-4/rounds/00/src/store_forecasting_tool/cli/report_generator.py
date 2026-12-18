"""Markdown feasibility report generation with a break-even chart."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    MAX_BREAK_EVEN_ORDERS,
    PAYBACK_TARGET_MONTHS,
    MAX_PAYBACK_MONTHS,
    build_break_even_scenarios,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.benchmarks import INDUSTRY_BENCHMARKS  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _fmt_money(value: float) -> str:
    return f"{value:,.2f}"


def _fmt_orders(value: float) -> str:
    if value >= MAX_BREAK_EVEN_ORDERS:
        return "Not reachable"
    return f"{value:,.1f}"


def _fmt_payback(value: float) -> str:
    if value >= MAX_PAYBACK_MONTHS:
        return "Never (no payback under current assumptions)"
    return f"{value:.1f} months"


def _verdict(analysis: dict) -> str:
    net = float(analysis["net_profit"])
    payback = float(analysis["payback_period_months"])
    if net > 0 and payback <= PAYBACK_TARGET_MONTHS:
        return "Feasible"
    if net > 0:
        return "Feasible with caution (payback exceeds target)"
    return "Not feasible under current assumptions"


def _draw_chart(analysis: dict, scenarios: list[dict], chart_path: Path, project_name: str) -> None:
    fig, ax = plt.subplots(figsize=(8, 5))
    for scenario in scenarios:
        be = scenario["break_even_daily_orders"]
        ax.plot(
            scenario["orders"],
            scenario["profits"],
            label=f"{scenario['name']} (break-even {_fmt_orders(be)}/day)",
        )
        if be < MAX_BREAK_EVEN_ORDERS:
            ax.scatter([be], [0.0], zorder=5)
    ax.axhline(0.0, color="grey", linewidth=0.8)
    ax.axvline(
        float(analysis["predicted_daily_orders"]),
        color="red",
        linestyle="--",
        label=f"Predicted orders ({analysis['predicted_daily_orders']:,.0f}/day)",
    )
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly profit")
    ax.set_title(f"Break-even analysis - {project_name}")
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)


def _build_markdown(
    project: Any,
    analysis: dict,
    prediction: dict,
    sensitivity: list[tuple[str, float]],
    suggestions: list[str],
    chart_name: str,
) -> str:
    lines: list[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"- Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}")
    lines.append(f"- City: {project.city}")
    lines.append(f"- Region: {project.area}")
    lines.append(f"- Business district type: {project.business_circle_type}")
    lines.append(f"- Location: longitude {project.longitude}, latitude {project.latitude}")
    lines.append(f"- Feasibility verdict: **{_verdict(analysis)}**")
    lines.append("")

    lines.append("## 1. Key Performance Indicators")
    lines.append("")
    lines.append("| Indicator | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average daily order volume | {analysis['predicted_daily_orders']:,.1f} |")
    lines.append(f"| Customer unit price | {_fmt_money(analysis['customer_unit_price'])} |")
    lines.append(f"| Gross profit margin | {analysis['gross_profit_margin']:.1%} |")
    lines.append(f"| Monthly net profit | {_fmt_money(analysis['net_profit'])} |")
    lines.append(f"| Payback period | {_fmt_payback(analysis['payback_period_months'])} |")
    lines.append(f"| Monthly revenue | {_fmt_money(analysis['monthly_revenue'])} |")
    lines.append(f"| Break-even daily orders | {_fmt_orders(analysis['break_even_daily_orders'])} |")
    lines.append("")

    lines.append("## 2. Order Volume Forecast")
    lines.append("")
    lines.append("Conversion chain: exposure -> in-store conversion -> order conversion.")
    lines.append("")
    lines.append("| Stage | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Location factor | {prediction['location_factor']:.2f} |")
    lines.append(f"| Exposure rate | {prediction['exposure_rate']:.1%} |")
    lines.append(f"| Exposed customers per day | {prediction['exposed_customers']:,.1f} |")
    lines.append(f"| Category match score | {prediction['category_match_score']:.2f} |")
    lines.append(f"| In-store conversion rate | {prediction['in_store_conversion_rate']:.1%} |")
    lines.append(f"| Platform subsidy rate | {prediction['platform_subsidy_rate']:.1%} |")
    lines.append(f"| Price elasticity coefficient | {prediction['price_elasticity_coefficient']:.2f} |")
    lines.append(f"| Price demand multiplier | {prediction['price_demand_multiplier']:.4f} |")
    lines.append(f"| Order conversion rate | {prediction['order_conversion_rate']:.1%} |")
    lines.append(f"| Category influence factor | {prediction['category_influence_factor']:.2f} |")
    lines.append("")
    lines.append("### Order volume fluctuation (STL decomposition)")
    lines.append("")
    lines.append("| Period | Seasonality index | Daily order volumes |")
    lines.append("| --- | --- | --- |")
    for curve in prediction["fluctuation_curves"]:
        volumes = ", ".join(f"{v:,.1f}" for v in curve["daily_order_volumes"])
        lines.append(
            f"| {curve['period_type']} | {curve['seasonality_index']:.3f} | {volumes} |"
        )
    lines.append("")

    lines.append("## 3. Cost Structure")
    lines.append("")
    lines.append("| Cost item | Type | Monthly amount |")
    lines.append("| --- | --- | --- |")
    fixed = analysis["fixed_cost_breakdown"]
    for label, key in (
        ("Rent", "rent"),
        ("Core personnel salaries", "labor"),
        ("Promotion / marketing", "marketing"),
        ("Equipment depreciation", "depreciation"),
    ):
        lines.append(f"| {label} | Fixed | {_fmt_money(fixed[key])} |")
    variable_labels = {
        "ingredient_cost_ratio": "Ingredients",
        "packaging_cost_ratio": "Packaging",
        "commission_rate": "Commission",
        "platform_fee_rate": "Platform fees",
    }
    for key, amount in analysis["variable_cost_breakdown"].items():
        lines.append(f"| {variable_labels.get(key, key)} | Variable | {_fmt_money(amount)} |")
    lines.append("")
    lines.append(f"- Unit contribution per order: {_fmt_money(analysis['unit_contribution'])}")
    lines.append(f"- Contribution margin ratio: {analysis['contribution_margin_ratio']:.1%}")
    lines.append("")

    lines.append("## 4. Benchmark Comparison")
    lines.append("")
    lines.append("| Metric | Value | Benchmark | Allowed range | Status |")
    lines.append("| --- | --- | --- | --- | --- |")
    for metric, value in analysis["metric_values"].items():
        bench = INDUSTRY_BENCHMARKS.get(metric)
        if bench is None:
            continue
        if value < bench.min_allowed:
            status = "Below range"
        elif value > bench.max_allowed:
            status = "Above range"
        else:
            status = "Within range"
        lines.append(
            f"| {metric} | {value:.1%} | {bench.benchmark_value:.1%} | "
            f"{bench.min_allowed:.0%}-{bench.max_allowed:.0%} | {status} |"
        )
    lines.append("")

    lines.append("## 5. Break-even Analysis")
    lines.append("")
    scenarios = build_break_even_scenarios(project, analysis)
    lines.append("| Scenario | Unit price | Unit contribution | Break-even daily orders |")
    lines.append("| --- | --- | --- | --- |")
    for scenario in scenarios:
        lines.append(
            f"| {scenario['name']} | {_fmt_money(scenario['unit_price'])} | "
            f"{_fmt_money(scenario['unit_contribution'])} | "
            f"{_fmt_orders(scenario['break_even_daily_orders'])} |"
        )
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    lines.append("Score = elasticity of monthly net profit to a 10% change in the factor.")
    lines.append("")
    lines.append("| Rank | Factor | Sensitivity score |")
    lines.append("| --- | --- | --- |")
    for rank, (factor, score) in enumerate(sensitivity, start=1):
        lines.append(f"| {rank} | {factor} | {score:.4f} |")
    lines.append("")

    lines.append("## 7. Suggestions")
    lines.append("")
    if suggestions:
        for suggestion in suggestions:
            lines.append(f"- {suggestion}")
    else:
        lines.append("- No specific suggestions; all key indicators are within expectations.")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(
        "*Forecasts are model-based estimates; monetary values are monthly unless stated otherwise.*"
    )
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Any, analysis_results: dict) -> str:
    """Generate the Markdown feasibility report and break-even chart.

    Args:
        project: the Project being evaluated.
        analysis_results: dict returned by analyze_costs_and_profits, optionally
            merged with the keys returned by perform_sensitivity_analysis.

    Returns:
        Path (as string) of the written .md report file.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    scenarios = build_break_even_scenarios(project, results)
    _draw_chart(results, scenarios, chart_path, project.name)

    markdown = _build_markdown(
        project,
        results,
        prediction,
        list(results["sensitivity_analysis"]),
        list(results["suggestions"]),
        chart_path.name,
    )
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
