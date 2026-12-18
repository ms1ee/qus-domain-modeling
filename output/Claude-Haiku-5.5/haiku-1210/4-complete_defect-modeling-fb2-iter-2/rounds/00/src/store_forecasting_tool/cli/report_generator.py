"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    build_break_even_scenarios,
    perform_sensitivity_analysis,
)
from ..core.benchmarks import compare_with_benchmarks  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validation import validate_project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _percent(value: float) -> str:
    return f"{value * 100:.2f}%"


def _payback_text(months: float) -> str:
    if months < 0:
        return "Not paid back within the model horizon"
    return f"{months:.1f} months"


def _row(*cells: Any) -> str:
    return "| " + " | ".join(str(c) for c in cells) + " |"


def _render_break_even_chart(project: Project, results: Dict[str, Any], path: Path) -> None:
    scenarios = build_break_even_scenarios(results)
    volumes = [s["orderVolume"] for s in scenarios]
    revenue = [s["totalRevenue"] for s in scenarios]
    cost = [s["totalCost"] for s in scenarios]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(volumes, revenue, label="Total revenue", color="tab:blue")
    ax.plot(volumes, cost, label="Total cost", color="tab:red")
    predicted = float(results.get("predicted_daily_orders", 0.0))
    ax.axvline(predicted, linestyle="--", color="gray", label=f"Predicted daily orders ({predicted:.1f})")
    break_even = float(results.get("break_even_daily_orders", -1.0))
    if break_even > 0:
        ax.axvline(break_even, linestyle=":", color="green", label=f"Break-even ({break_even:.1f})")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis - {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _build_markdown(
    project: Project,
    results: Dict[str, Any],
    chart_name: str,
    validation_messages: List[str],
    benchmark_lines: List[str],
) -> str:
    prediction = results.get("prediction", {})
    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}")
    lines.append("")

    lines.append("## 1. Store Overview")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(_row("City", project.city or "-"))
    lines.append(_row("Region", project.area or "-"))
    lines.append(_row("Business district type", project.business_circle_type or "-"))
    lines.append(_row("Coordinates (lon, lat)", f"{project.longitude}, {project.latitude}"))
    categories = ", ".join(f"{k}: {v:.0%}" for k, v in project.categories.items()) or "-"
    lines.append(_row("Category proportions", categories))
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| Indicator | Value |")
    lines.append("| --- | --- |")
    lines.append(_row("Average daily order volume", f"{results['predicted_daily_orders']:.2f}"))
    lines.append(_row("Customer unit price (after subsidy)", _money(results["avg_item_price"])))
    lines.append(_row("Gross profit margin", _percent(results["gross_profit_margin"])))
    lines.append(_row("Monthly net profit", _money(results["net_profit"])))
    lines.append(_row("Payback period", _payback_text(results["payback_period_months"])))
    lines.append("")

    if prediction:
        lines.append("### Forecast chain")
        lines.append("")
        lines.append("| Stage | Value |")
        lines.append("| --- | --- |")
        lines.append(_row("Exposed customers (location-adjusted)", prediction.get("exposed_customers", "-")))
        lines.append(_row("Location factor", prediction.get("location_factor", "-")))
        lines.append(_row("Category match score", prediction.get("category_match_score", "-")))
        lines.append(_row("In-store conversion rate", prediction.get("in_store_conversion_rate", "-")))
        lines.append(_row("Order conversion rate", prediction.get("order_conversion_rate", "-")))
        lines.append(_row("Platform subsidy rate", prediction.get("platform_subsidy_rate", "-")))
        lines.append(_row("Price elasticity coefficient", prediction.get("price_elasticity_coefficient", "-")))
        lines.append("")

    lines.append("## 3. Cost Structure")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(_row("Ingredient cost per order", _money(results["ingredient_cost_per_order"])))
    lines.append(_row("Packaging cost per order", _money(results["packaging_cost_per_order"])))
    lines.append(_row("Commission per order", _money(results["commission_cost_per_order"])))
    lines.append(_row("Platform fee per order", _money(results["platform_fee_per_order"])))
    lines.append(_row("Unit contribution per order", _money(results["unit_contribution"])))
    lines.append(_row("Contribution margin ratio", _percent(results["contribution_margin_ratio"])))
    lines.append(_row("Monthly revenue", _money(results["monthly_revenue"])))
    lines.append(_row("Monthly variable cost", _money(results["monthly_variable_cost"])))
    lines.append(_row("Monthly fixed cost (incl. depreciation)", _money(results["monthly_fixed_cost"])))
    tiers = ", ".join(results.get("applied_tier_rules", [])) or "none"
    lines.append(_row("Applied tiered cost rules", tiers))
    lines.append("")

    lines.append("## 4. Break-Even Analysis")
    lines.append("")
    be_daily = results["break_even_daily_orders"]
    be_text = f"{be_daily:.2f} orders/day" if be_daily >= 0 else "Not reachable (contribution is not positive)"
    lines.append(f"- Break-even average daily orders: {be_text}")
    be_rev = results["break_even_monthly_revenue"]
    be_rev_text = _money(be_rev) if be_rev >= 0 else "Not reachable"
    lines.append(f"- Break-even monthly revenue: {be_rev_text}")
    lines.append("")
    lines.append("| Daily orders | Monthly revenue | Monthly cost | Monthly profit |")
    lines.append("| --- | --- | --- | --- |")
    for scenario in build_break_even_scenarios(results):
        lines.append(
            _row(
                f"{scenario['orderVolume']:.2f}",
                _money(scenario["totalRevenue"]),
                _money(scenario["totalCost"]),
                _money(scenario["profit"]),
            )
        )
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")

    lines.append("## 5. Sensitivity Ranking")
    lines.append("")
    lines.append("Parameters are shocked by +/-10%; impact is the average change in monthly net profit.")
    lines.append("")
    lines.append("| Rank | Parameter | Impact score |")
    lines.append("| --- | --- | --- |")
    for rank, (name, impact) in enumerate(results.get("sensitivity_analysis", []), start=1):
        lines.append(_row(rank, name, f"{impact:,.2f}"))
    lines.append("")

    lines.append("## 6. Recommendations")
    lines.append("")
    for suggestion in results.get("suggestions", []):
        lines.append(f"- {suggestion}")
    lines.append("")

    lines.append("## 7. Benchmark Comparison")
    lines.append("")
    for line in benchmark_lines:
        lines.append(f"- {line}")
    lines.append("")

    lines.append("## 8. Input Validation")
    lines.append("")
    if validation_messages:
        for message in validation_messages:
            lines.append(f"- {message}")
    else:
        lines.append("- All parameters passed validation.")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report (Markdown) and break-even chart; return the .md path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _render_break_even_chart(project, results, chart_path)

    content = _build_markdown(
        project,
        results,
        chart_path.name,
        validate_project(project),
        compare_with_benchmarks(project, results),
    )
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(content, encoding="utf-8")
    return str(md_path)
