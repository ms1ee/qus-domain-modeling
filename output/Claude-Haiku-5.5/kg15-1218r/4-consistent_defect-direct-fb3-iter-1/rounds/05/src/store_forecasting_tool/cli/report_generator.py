"""Break-even chart and Markdown feasibility report generation."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.project_models import PARAMETER_ORDER, Project

# <task root>/evaluation/
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

DAYS_PER_MONTH = 30

REQUIRED_RESULT_KEYS = (
    "predicted_daily_orders",
    "avg_item_price",
    "customer_unit_price",
    "gross_profit_margin",
    "net_profit",
    "payback_period_months",
    "monthly_revenue",
    "monthly_fixed_costs",
    "unit_variable_cost",
    "unit_contribution",
    "break_even_daily_orders",
    "daily_orders_by_day_type",
    "cost_breakdown",
)


def _finite(value) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def _fmt(value, digits: int = 2) -> str:
    """Plain fixed-point number (no thousands separators); non-finite -> 'Not reachable'."""
    if not _finite(value):
        return "Not reachable"
    return f"{float(value):.{digits}f}"


def _payback_text(value) -> str:
    if not _finite(value):
        return "Not paid back"
    return f"{float(value):.1f} months"


def _complete_results(project: Project, analysis_results: dict) -> Dict[str, object]:
    """Merge caller-supplied results with a full recomputation for any missing keys."""
    results: Dict[str, object] = dict(analysis_results)
    if any(key not in results for key in REQUIRED_RESULT_KEYS):
        full = analyze_costs_and_profits(project, predict_daily_orders(project))
        for key, value in full.items():
            results.setdefault(key, value)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))
    results.setdefault("sensitivity_analysis", [])
    results.setdefault("suggestions", [])
    return results


def _draw_break_even_chart(project: Project, results: dict) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    price = float(results["customer_unit_price"])
    variable_unit = float(results["unit_variable_cost"])
    fixed = float(results["monthly_fixed_costs"])
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    candidates = [orders * 1.5, 100.0]
    if _finite(break_even):
        candidates.append(break_even * 1.5)
    max_x = max(candidates)
    xs = [max_x * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + x * DAYS_PER_MONTH * variable_unit for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, cost, label="Monthly total cost", color="tab:orange")
    if _finite(break_even):
        be_revenue = break_even * DAYS_PER_MONTH * price
        ax.axvline(break_even, linestyle="--", color="red", alpha=0.6)
        ax.scatter([break_even], [be_revenue], color="red", zorder=5,
                   label=f"Break-even: {break_even:.1f} orders/day")
    ax.scatter([orders], [orders * DAYS_PER_MONTH * price], color="green", zorder=5,
               label=f"Predicted: {orders:.1f} orders/day")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _table(headers: List[str], rows: List[List[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def _build_markdown(project: Project, results: dict) -> str:
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(
        "This feasibility analysis report summarises the average daily order volume, "
        "customer unit price, gross profit margin, net profit and payback period of the store."
    )
    add("")
    add("## 1. Project Overview")
    add("")
    lines += _table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Longitude", f"{project.longitude}"],
            ["Latitude", f"{project.latitude}"],
            ["avg_item_price (list price, CNY)", _fmt(project.avg_item_price)],
            ["daily_customers (passing)", _fmt(project.daily_customers, 0)],
            ["conversion_rate", _fmt(project.conversion_rate, 3)],
            ["platform_subsidy_rate", _fmt(project.platform_subsidy_rate, 3)],
            ["price_elasticity", _fmt(project.price_elasticity, 2)],
            ["category_influence_factor", _fmt(project.category_influence_factor, 2)],
            ["initial_investment (CNY)", _fmt(project.initial_investment)],
        ],
    )
    add("")
    add("## 2. Category Composition")
    add("")
    lines += _table(
        ["Category", "Share"],
        [[name, _fmt(ratio, 3)] for name, ratio in (project.categories or {}).items()],
    )
    add("")
    add("## 3. Key Performance Indicators")
    add("")
    add(
        "The key performance indicators below give the average daily order volume, customer unit price, "
        "gross profit margin, net profit and payback period."
    )
    add("")
    lines += _table(
        ["Indicator", "Value"],
        [
            ["Average daily order volume", _fmt(results["predicted_daily_orders"], 1)],
            ["Customer unit price (CNY)", _fmt(results["avg_item_price"])],
            ["Gross profit margin (%)", _fmt(results["gross_profit_margin"], 2)],
            ["Net profit (CNY per month)", _fmt(results["net_profit"])],
            ["Payback period", _payback_text(results["payback_period_months"])],
            ["Monthly revenue (CNY)", _fmt(results["monthly_revenue"])],
        ],
    )
    add("")
    add("## 4. Cost Structure")
    add("")
    breakdown = results["cost_breakdown"]
    cost_rows = []
    for item, value in breakdown.get("fixed", {}).items():
        cost_rows.append(["Fixed", item, _fmt(value)])
    for item, value in breakdown.get("variable", {}).items():
        cost_rows.append(["Variable", item, _fmt(value)])
    lines += _table(["Type", "Cost item", "Monthly amount (CNY)"], cost_rows)
    add("")
    add("## 5. Day-Type Order Fluctuation")
    add("")
    lines += _table(
        ["Day type", "Predicted daily orders"],
        [[k, _fmt(v, 1)] for k, v in results["daily_orders_by_day_type"].items()],
    )
    add("")
    add("## 6. Break-Even Analysis")
    add("")
    add("The break-even analysis gives the break-even daily orders as numbers.")
    add("")
    orders = float(results["predicted_daily_orders"])
    break_even = results["break_even_daily_orders"]
    safety = (orders - float(break_even)) / orders * 100.0 if _finite(break_even) and orders > 0 else float("nan")
    lines += _table(
        ["Metric", "Value"],
        [
            ["Unit contribution (CNY per order)", _fmt(results["unit_contribution"])],
            ["Monthly fixed costs (CNY)", _fmt(results["monthly_fixed_costs"])],
            ["Break-even daily orders", _fmt(break_even, 1)],
            ["Predicted daily orders", _fmt(orders, 1)],
            ["Safety margin (%)", _fmt(safety, 1)],
        ],
    )
    add("")
    add("## 7. Sensitivity Ranking")
    add("")
    add("The sensitivity rankings below are ordered by degree of impact on net profit.")
    add("")
    ranking = list(results.get("sensitivity_analysis", []))
    lines += _table(
        ["Rank", "Factor", "Impact on net profit (CNY per month, per +/-10%)"],
        [[i + 1, name, _fmt(value)] for i, (name, value) in enumerate(ranking)],
    )
    add("")
    add("## 8. Key Profitability Factors (in input order)")
    add("")
    add("The key factors affecting profitability are listed in the order the parameters are entered.")
    add("")
    impact_map = {name: float(value) for name, value in ranking}
    top_names = {name for name, _ in ranking[:5]}
    key_factors = [name for name in PARAMETER_ORDER if name in top_names]
    lines += _table(
        ["Factor", "Impact on net profit (CNY per month, per +/-10%)"],
        [[name, _fmt(impact_map.get(name, 0.0))] for name in key_factors],
    )
    add("")
    add("## 9. Optimisation Suggestions")
    add("")
    suggestion_rows = [[i, text] for i, text in enumerate(results.get("suggestions", []), start=1)]
    lines += _table(["No.", "Suggestion"], suggestion_rows)
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown, text and tables only) and the break-even chart.

    Returns the path of the written .md file as a string.
    """
    results = _complete_results(project, analysis_results)
    _draw_break_even_chart(project, results)

    markdown = _build_markdown(project, results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    path.write_text(markdown, encoding="utf-8")
    return str(path)
