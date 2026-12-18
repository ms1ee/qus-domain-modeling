"""Markdown feasibility report generation with CVP and sensitivity charts."""
from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.project_models import safe_filename

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
DAYS_PER_MONTH = 30


def _finite(value: float) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def _money(value: float) -> str:
    return f"{value:,.2f}" if _finite(value) else "N/A"


def _payback_text(value: float) -> str:
    if not _finite(value):
        return "Not recoverable (net profit <= 0)"
    return f"{value:.1f} months"


def _complete_results(project, analysis_results: dict) -> dict:
    results = dict(analysis_results)
    required = ("predicted_daily_orders", "avg_item_price", "net_profit",
                "monthly_fixed_cost", "variable_cost_per_order", "break_even_daily_orders")
    if any(key not in results for key in required):
        prediction = predict_daily_orders(project)
        analysis = analyze_costs_and_profits(project, prediction)
        results = {**prediction, **analysis, **results}
    if "suggestions" not in results or "sensitivity_analysis" not in results:
        results.update(perform_sensitivity_analysis(project, results))
    return results


def _draw_break_even_chart(project, results: dict, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    price = float(results["avg_item_price"])
    fixed = float(results["monthly_fixed_cost"])
    vpo = float(results["variable_cost_per_order"])
    daily = float(results["predicted_daily_orders"])
    be = float(results["break_even_daily_orders"])

    upper = max(daily * 2.0, be * 2.0 if _finite(be) else 0.0, 1.0)
    xs = [upper * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    total_cost = [fixed + x * DAYS_PER_MONTH * vpo for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Revenue", color="tab:blue")
    ax.plot(xs, total_cost, label="Total cost", color="tab:orange")
    ax.axhline(fixed, linestyle="--", color="gray", label="Fixed cost")
    if _finite(be):
        ax.scatter([be], [be * DAYS_PER_MONTH * price], color="red", zorder=5,
                   label=f"Break-even ({be:.1f} orders/day)")
    ax.scatter([daily], [daily * DAYS_PER_MONTH * price], color="green", zorder=5,
               label=f"Predicted ({daily:.1f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"{project.name} - Cost-Volume-Profit Analysis")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _draw_sensitivity_chart(project, ranking: List[Tuple[str, float]], path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    labels = [name for name, _ in ranking][::-1]
    values = [value for _, value in ranking][::-1]
    fig, ax = plt.subplots(figsize=(8, max(3.0, 0.4 * len(labels) + 1.0)))
    ax.barh(labels, values, color="steelblue")
    ax.set_xlabel("Net profit swing for a +/-10% change")
    ax.set_title(f"{project.name} - Sensitivity Ranking")
    ax.grid(True, axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def generate_md_report(project, analysis_results) -> str:
    """Write the feasibility report to evaluation/ and return the .md file path."""
    results = _complete_results(project, analysis_results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    chart_be_name = f"{project.name}_break_even_chart.png"
    chart_sens_name = f"{project.name}_sensitivity_chart.png"
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    _draw_break_even_chart(project, results, EVALUATION_DIR / chart_be_name)
    ranking = list(results.get("sensitivity_analysis", []))
    has_sensitivity_chart = bool(ranking)
    if has_sensitivity_chart:
        _draw_sensitivity_chart(project, ranking, EVALUATION_DIR / chart_sens_name)

    daily = float(results["predicted_daily_orders"])
    be_daily = float(results["break_even_daily_orders"])
    be_revenue = float(results["break_even_revenue"])
    safety = (daily - be_daily) / daily * 100.0 if _finite(be_daily) and daily > 0 else float("nan")
    fixed_breakdown: Dict[str, float] = results.get("fixed_cost_breakdown", {})
    cost_breakdown: Dict[str, float] = results.get("cost_per_order_breakdown", {})
    curves: Dict[str, List[float]] = results.get("volume_curves", {})
    suggestions: List[str] = list(results.get("suggestions", []))

    lines: List[str] = []
    lines.append(f"# {project.name} Feasibility Analysis Report")
    lines.append("")
    lines.append(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("|---|---|")
    lines.append(f"| City | {project.city} |")
    lines.append(f"| Region | {project.area} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Coordinates (lon, lat) | {project.longitude:.5f}, {project.latitude:.5f} |")
    lines.append(f"| Category mix | {', '.join(f'{k}: {v:.0%}' for k, v in project.categories.items())} |")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value |")
    lines.append("|---|---|")
    lines.append(f"| Average daily orders | {daily:.1f} orders/day |")
    lines.append(f"| Customer unit price (after subsidy) | {_money(float(results['customer_unit_price']))} |")
    lines.append(f"| Average item price | {_money(float(results['avg_item_price']))} |")
    lines.append(f"| Gross profit margin | {float(results['gross_profit_margin']):.2f}% |")
    lines.append(f"| Net profit (monthly) | {_money(float(results['net_profit']))} |")
    lines.append(f"| Payback period | {_payback_text(float(results['payback_period_months']))} |")
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    lines.append("| Stage | Value |")
    lines.append("|---|---|")
    lines.append(f"| Exposure prediction (location factor {float(results.get('location_factor', 1.0)):.2f}) | "
                 f"{float(results.get('exposure_prediction', 0.0)):.1f} visitors/day |")
    lines.append(f"| In-store conversion rate | {float(results.get('in_store_conversion_rate', 0.0)):.2%} |")
    lines.append(f"| Order conversion rate | {float(results.get('order_conversion_rate', 0.0)):.2%} |")
    lines.append(f"| Category match factor | {float(results.get('category_match_factor', 1.0)):.3f} |")
    lines.append(f"| Platform subsidy rate | {float(results.get('subsidy_rate', 0.0)):.2%} |")
    lines.append(f"| Price elasticity coefficient | {float(results.get('price_elasticity', 0.0)):.2f} |")
    lines.append("")
    lines.append("### Volume fluctuation curves (orders/day)")
    lines.append("")
    lines.append("| Period type | Values |")
    lines.append("|---|---|")
    for period, values in curves.items():
        lines.append(f"| {period} | {', '.join(f'{v:.1f}' for v in values)} |")
    lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    lines.append("| Fixed cost item (monthly) | Amount |")
    lines.append("|---|---|")
    for item, amount in fixed_breakdown.items():
        lines.append(f"| {item} | {_money(float(amount))} |")
    lines.append(f"| **Total fixed cost** | **{_money(float(results['monthly_fixed_cost']))}** |")
    lines.append("")
    lines.append("| Variable cost per order | Amount |")
    lines.append("|---|---|")
    for item, amount in cost_breakdown.items():
        lines.append(f"| {item} | {_money(float(amount))} |")
    lines.append(f"| **Total variable cost per order** | **{_money(float(results['variable_cost_per_order']))}** |")
    lines.append("")
    lines.append(f"- Contribution per order: {_money(float(results['contribution_per_order']))} "
                 f"({float(results['contribution_margin_rate']):.2f}% margin)")
    lines.append(f"- Ingredient bulk discount applied: {float(results.get('ingredient_discount', 0.0)):.0%}")
    lines.append(f"- Delivery subsidy discount applied: {float(results.get('delivery_discount', 0.0)):.0%}")
    lines.append("")

    lines.append("## 5. Break-even (Cost-Volume-Profit) Analysis")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|---|---|")
    lines.append(f"| Break-even daily orders | "
                 f"{f'{be_daily:.1f} orders/day' if _finite(be_daily) else 'Not reachable'} |")
    lines.append(f"| Break-even monthly revenue | "
                 f"{_money(be_revenue) if _finite(be_revenue) else 'Not reachable'} |")
    lines.append(f"| Safety margin | "
                 f"{f'{safety:.1f}%' if _finite(safety) else 'N/A'} |")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_be_name})")
    lines.append("")

    lines.append("## 6. Sensitivity Ranking and Key Profit Factors")
    lines.append("")
    lines.append("| Rank | Factor | Net profit swing (+/-10%) |")
    lines.append("|---|---|---|")
    for rank, (name, value) in enumerate(ranking, start=1):
        lines.append(f"| {rank} | {name} | {_money(float(value))} |")
    lines.append("")
    top = ranking[:3]
    if top:
        lines.append("Key factors affecting profitability:")
        lines.append("")
        for name, value in top:
            lines.append(f"- **{name}**: a 10% change moves monthly net profit by {_money(float(value))}")
        lines.append("")
    if has_sensitivity_chart:
        lines.append(f"![Sensitivity chart]({chart_sens_name})")
        lines.append("")

    lines.append("## 7. Improvement Suggestions")
    lines.append("")
    for idx, text in enumerate(suggestions, start=1):
        lines.append(f"{idx}. {text}")
    lines.append("")

    md_path.write_text("\n".join(lines), encoding="utf-8")
    return str(md_path)
