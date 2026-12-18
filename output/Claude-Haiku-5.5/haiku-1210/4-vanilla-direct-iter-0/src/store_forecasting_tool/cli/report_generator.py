"""Markdown feasibility report and break-even / cost structure charts."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Dict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.benchmarks import DAYS_PER_MONTH  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

COST_LABELS = {
    "ingredient": "Ingredients",
    "packaging": "Packaging",
    "commission": "Commission",
    "platform_fee": "Platform fee",
    "rent": "Rent",
    "labor": "Labor",
    "marketing": "Marketing",
    "depreciation": "Depreciation",
}


def _finite(value: float) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def _money(value: float) -> str:
    return f"{float(value):,.2f}"


def _pct(value: float) -> str:
    return f"{float(value) * 100:.2f}%"


def _months(value: float) -> str:
    if not _finite(value):
        return "Never (no positive net profit)"
    return f"{value:.1f} months"


def _draw_break_even_chart(analysis: Dict[str, object], path: Path) -> None:
    price = float(analysis["avg_item_price"])
    fixed = float(analysis["monthly_fixed_costs"])
    variable_ratio = float(analysis["variable_cost_ratio"])
    daily = float(analysis["predicted_daily_orders"])
    break_even = float(analysis["break_even_daily_orders"])

    candidates = [daily * 2.0, 10.0]
    if _finite(break_even):
        candidates.append(break_even * 2.0)
    x_max = max(candidates)
    xs = [x_max * i / 100.0 for i in range(101)]
    revenue = [price * x * DAYS_PER_MONTH for x in xs]
    total_cost = [fixed + price * variable_ratio * x * DAYS_PER_MONTH for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Revenue", color="tab:green")
    ax.plot(xs, total_cost, label="Total cost", color="tab:red")
    ax.axvline(daily, color="tab:blue", linestyle="--", label=f"Forecast ({daily:.1f} orders/day)")
    if _finite(break_even):
        ax.scatter(
            [break_even],
            [price * break_even * DAYS_PER_MONTH],
            color="black",
            zorder=5,
            label=f"Break-even ({break_even:.1f} orders/day)",
        )
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title("Cost-Volume-Profit (Break-even) Analysis")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _draw_cost_chart(analysis: Dict[str, object], path: Path) -> None:
    breakdown = analysis["cost_breakdown"]
    labels = [COST_LABELS.get(key, key) for key in breakdown]
    values = [float(breakdown[key]) for key in breakdown]

    fig, ax = plt.subplots(figsize=(8, 5))
    colors = ["tab:orange" if key in ("rent", "labor", "marketing", "depreciation") else "tab:blue"
              for key in breakdown]
    ax.barh(labels, values, color=colors)
    ax.set_xlabel("Monthly amount")
    ax.set_title("Monthly Cost Structure (blue: variable, orange: fixed)")
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def generate_md_report(project: Project, analysis_results: Dict[str, object]) -> str:
    """Write a Markdown feasibility report and its charts. Returns the report path."""
    if "sensitivity_analysis" in analysis_results and "suggestions" in analysis_results:
        merged = dict(analysis_results)
    else:
        merged = {**analysis_results, **perform_sensitivity_analysis(project, analysis_results)}

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    cost_chart_path = EVALUATION_DIR / f"{project.name}_cost_structure.png"
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    _draw_break_even_chart(merged, chart_path)
    _draw_cost_chart(merged, cost_chart_path)

    prediction = predict_daily_orders(project)
    revenue = float(merged["monthly_revenue"])
    breakdown = merged["cost_breakdown"]
    sensitivity = merged.get("sensitivity_analysis", [])
    suggestions = merged.get("suggestions", [])
    key_factors = merged.get("key_factors", [name for name, _ in sensitivity[:3]])

    lines = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("|------|-------|")
    lines.append(f"| City | {project.city} |")
    lines.append(f"| Region | {project.area} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Coordinates (lat, lon) | {project.latitude}, {project.longitude} |")
    category_text = ", ".join(f"{k} ({v:.0%})" for k, v in project.categories.items())
    lines.append(f"| Category composition | {category_text} |")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value |")
    lines.append("|-----|-------|")
    lines.append(f"| Average daily orders | {float(merged['predicted_daily_orders']):.1f} |")
    lines.append(f"| Average item price | {_money(merged['avg_item_price'])} |")
    lines.append(f"| Customer unit price (after subsidy) | {_money(merged['customer_unit_price'])} |")
    lines.append(f"| Monthly revenue | {_money(revenue)} |")
    lines.append(f"| Gross profit margin | {_pct(merged['gross_profit_margin'])} |")
    lines.append(f"| Monthly net profit | {_money(merged['net_profit'])} |")
    lines.append(f"| Annual net profit | {_money(merged['annual_net_profit'])} |")
    lines.append(f"| Payback period | {_months(merged['payback_period_months'])} |")
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    lines.append("| Stage | Value |")
    lines.append("|-------|-------|")
    lines.append(f"| Exposure visits per day | {prediction['exposure_visits']:.1f} |")
    lines.append(f"| Location factor | {prediction['location_factor']:.2f} |")
    lines.append(f"| Category match score | {prediction['category_match_score']:.3f} |")
    lines.append(f"| In-store conversion rate | {_pct(prediction['in_store_conversion_rate'])} |")
    lines.append(f"| Order conversion rate | {_pct(prediction['order_conversion_rate'])} |")
    lines.append(f"| Platform subsidy rate | {_pct(prediction['subsidy_rate'])} |")
    lines.append(f"| Price elasticity | {prediction['price_elasticity']:.2f} |")
    lines.append(f"| Category influence factor | {prediction['category_influence_factor']:.2f} |")
    lines.append("")
    lines.append("| Day type | Multiplier | Expected orders/day |")
    lines.append("|----------|------------|---------------------|")
    for day_type in ("weekday", "weekend", "holiday"):
        lines.append(
            f"| {day_type.capitalize()} | {prediction['period_multipliers'][day_type]:.3f} | "
            f"{prediction['period_order_curves'][day_type]:.1f} |"
        )
    lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    lines.append("| Cost item | Monthly amount | Share of revenue |")
    lines.append("|-----------|----------------|------------------|")
    for key, value in breakdown.items():
        share = value / revenue if revenue > 0 else 0.0
        lines.append(f"| {COST_LABELS.get(key, key)} | {_money(value)} | {_pct(share)} |")
    lines.append("")
    lines.append(f"![Monthly cost structure]({cost_chart_path.name})")
    lines.append("")

    lines.append("## 5. Break-even (Cost-Volume-Profit) Analysis")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|--------|-------|")
    be_daily = merged["break_even_daily_orders"]
    be_revenue = merged["break_even_monthly_revenue"]
    lines.append(f"| Monthly fixed costs | {_money(merged['monthly_fixed_costs'])} |")
    lines.append(f"| Contribution per order | {_money(merged['contribution_per_order'])} |")
    lines.append(
        f"| Break-even daily orders | "
        f"{'Not reachable' if not _finite(be_daily) else f'{be_daily:.1f}'} |"
    )
    lines.append(
        f"| Break-even monthly revenue | "
        f"{'Not reachable' if not _finite(be_revenue) else _money(be_revenue)} |"
    )
    lines.append(f"| Margin of safety | {_pct(merged['margin_of_safety'])} |")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_path.name})")
    lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    lines.append("Net profit swing when each factor moves by +/-10% (ranked by absolute impact).")
    lines.append("")
    lines.append("| Rank | Factor | Net profit swing |")
    lines.append("|------|--------|------------------|")
    for rank, (factor, swing) in enumerate(sensitivity, start=1):
        lines.append(f"| {rank} | {factor} | {_money(swing)} |")
    lines.append("")
    lines.append("### Key factors affecting profitability")
    lines.append("")
    for factor in key_factors:
        lines.append(f"- **{factor}**")
    lines.append("")

    lines.append("## 7. Improvement Suggestions")
    lines.append("")
    for index, item in enumerate(suggestions, start=1):
        lines.append(f"{index}. {item}")
    lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
