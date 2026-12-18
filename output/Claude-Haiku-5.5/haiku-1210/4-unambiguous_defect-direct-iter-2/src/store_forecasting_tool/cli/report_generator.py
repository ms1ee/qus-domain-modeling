"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    BREAK_EVEN_CAP,
    PAYBACK_CAP_MONTHS,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project  # noqa: E402
from ..core.validators import benchmark_prompts  # noqa: E402

# <task root>/src/store_forecasting_tool/cli/report_generator.py -> parents[3] is the task root
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

FACTOR_LABELS: Dict[str, str] = {
    "daily_orders": "Daily order volume",
    "unit_price": "Customer unit price",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "commission_rate": "Delivery commission rate",
    "platform_fee_rate": "Platform fee rate",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
}


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value:.1%}"


def _payback_text(months: float) -> str:
    if months >= PAYBACK_CAP_MONTHS:
        return "Not paid back within the forecast horizon"
    return f"{months:.1f} months"


def _break_even_text(value: float) -> str:
    if value >= BREAK_EVEN_CAP:
        return "Not reachable (non-positive contribution)"
    return f"{value:,.1f} orders/day"


def _render_break_even_chart(project: Project, results: dict, path: Path) -> Path:
    """Plot daily profit vs. order volume under several scenarios."""
    contribution = float(results["contribution_per_order"])
    daily_fixed = float(results["daily_fixed_costs"])
    predicted = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    reference = break_even if break_even < BREAK_EVEN_CAP else predicted
    max_x = max(predicted * 2.0, reference * 1.5, 10.0)
    xs = [max_x * i / 100.0 for i in range(101)]

    # (label, contribution multiplier, fixed cost multiplier)
    scenarios = [
        ("Base case", 1.0, 1.0),
        ("Unit price -10%", 0.9, 1.0),
        ("Fixed costs +10%", 1.0, 1.1),
    ]

    fig, ax = plt.subplots(figsize=(8, 5))
    for label, contribution_mult, fixed_mult in scenarios:
        scenario_contribution = contribution * contribution_mult
        scenario_fixed = daily_fixed * fixed_mult
        profits = [x * scenario_contribution - scenario_fixed for x in xs]
        if scenario_contribution > 0:
            be = scenario_fixed / scenario_contribution
            ax.plot(xs, profits, label=f"{label} (break-even {be:,.0f}/day)")
            ax.scatter([be], [0.0], zorder=5)
        else:
            ax.plot(xs, profits, label=f"{label} (no break-even)")

    ax.axhline(0.0, color="gray", linewidth=1)
    ax.axvline(predicted, color="black", linestyle="--", linewidth=1, label="Predicted daily orders")
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Daily profit (currency)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _build_markdown(
    project: Project, results: dict, chart_name: str, prediction_fluct: dict | None
) -> str:
    lines: List[str] = []
    add = lines.append
    breakdown = results.get("cost_breakdown", {"fixed": {}, "variable": {}})
    fixed = breakdown.get("fixed", {})
    variable = breakdown.get("variable", {})
    revenue = float(results.get("monthly_revenue", 0.0))
    sensitivity = list(results.get("sensitivity_analysis", []))
    suggestions = list(results.get("suggestions", []))

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("|---|---|")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Coordinates (lon, lat) | {project.longitude:.6f}, {project.latitude:.6f} |")
    add(f"| Initial investment | {_money(project.initial_investment)} |")
    mix = ", ".join(f"{k} {v:.0%}" for k, v in project.categories.items()) or "n/a"
    add(f"| Category mix | {mix} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| Indicator | Value |")
    add("|---|---|")
    add(f"| Average daily orders | {results.get('predicted_daily_orders', 0.0):,.1f} |")
    add(f"| Customer unit price (after subsidy) | {_money(results.get('avg_item_price', 0.0))} |")
    add(f"| List item price | {_money(results.get('list_item_price', project.avg_item_price))} |")
    add(f"| Gross profit margin | {_pct(results.get('gross_profit_margin', 0.0))} |")
    add(f"| Monthly revenue | {_money(revenue)} |")
    add(f"| Net profit (monthly) | {_money(results.get('net_profit', 0.0))} |")
    add(f"| Payback period | {_payback_text(results.get('payback_period_months', PAYBACK_CAP_MONTHS))} |")
    add(f"| Break-even daily orders | {_break_even_text(results.get('break_even_daily_orders', BREAK_EVEN_CAP))} |")
    add(f"| Margin of safety | {_pct(results.get('margin_of_safety', 0.0))} |")
    add("")

    add("## 3. Cost Structure (monthly)")
    add("")
    add("| Cost item | Type | Monthly amount | Share of revenue |")
    add("|---|---|---|---|")
    for name, value in fixed.items():
        share = value / revenue if revenue > 0 else 0.0
        add(f"| {name.replace('_', ' ').title()} | Fixed | {_money(value)} | {_pct(share)} |")
    for name, value in variable.items():
        share = value / revenue if revenue > 0 else 0.0
        add(f"| {name.replace('_', ' ').title()} | Variable | {_money(value)} | {_pct(share)} |")
    add("")
    add(f"Variable cost per order: {_money(results.get('variable_cost_per_order', 0.0))}; "
        f"contribution per order: {_money(results.get('contribution_per_order', 0.0))} "
        f"({_pct(results.get('contribution_margin_ratio', 0.0))} margin).")
    add("")

    add("## 4. Break-even Analysis")
    add("")
    add(f"Break-even volume: {_break_even_text(results.get('break_even_daily_orders', BREAK_EVEN_CAP))}. "
        "The chart below compares daily profit against order volume for several scenarios.")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 5. Sensitivity Ranking")
    add("")
    if sensitivity:
        add("| Rank | Factor | Impact on monthly net profit (+10% change) |")
        add("|---|---|---|")
        for rank, (factor, impact) in enumerate(sensitivity, start=1):
            label = FACTOR_LABELS.get(factor, factor.replace("_", " ").title())
            add(f"| {rank} | {label} | {float(impact):+,.2f} |")
    else:
        add("No sensitivity data available.")
    add("")

    add("## 6. Key Factors Affecting Profitability")
    add("")
    if sensitivity:
        for factor, impact in sensitivity[:3]:
            label = FACTOR_LABELS.get(factor, factor.replace("_", " ").title())
            direction = "raises" if float(impact) > 0 else "reduces"
            add(f"- **{label}**: a 10% increase {direction} monthly net profit by "
                f"{abs(float(impact)):,.2f}.")
    else:
        add("No key factors identified.")
    add("")

    add("## 7. Industry Benchmark Comparison")
    add("")
    for prompt in benchmark_prompts(project):
        add(f"- {prompt}")
    add("")

    add("## 8. Recommendations")
    add("")
    if suggestions:
        for index, text in enumerate(suggestions, start=1):
            add(f"{index}. {text}")
    else:
        add("No recommendations available.")
    add("")

    if prediction_fluct:
        add("## 9. Order Fluctuation by Day Type")
        add("")
        add("| Day type | Average daily orders |")
        add("|---|---|")
        add(f"| Weekday | {prediction_fluct.get('weekday', 0.0):,.1f} |")
        add(f"| Weekend | {prediction_fluct.get('weekend', 0.0):,.1f} |")
        add(f"| Holiday | {prediction_fluct.get('holiday', 0.0):,.1f} |")
        add("")

    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the Markdown feasibility report and break-even chart.

    analysis_results is the analyze_costs_and_profits dict, optionally merged with
    perform_sensitivity_analysis keys. Returns the path of the written .md file.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _render_break_even_chart(project, results, chart_path)

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    content = _build_markdown(project, results, chart_path.name, results.get("fluctuation"))
    md_path.write_text(content, encoding="utf-8")
    return str(md_path)
