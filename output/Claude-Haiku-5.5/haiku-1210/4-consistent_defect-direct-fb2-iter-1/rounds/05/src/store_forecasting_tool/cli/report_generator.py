"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

from dataclasses import fields
from pathlib import Path
from typing import Any, Dict, List, Sequence

from ..analysis.cost_analyzer import (
    NEVER_PAYBACK_MONTHS,
    UNREACHABLE_BREAK_EVEN,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders
from ..core.paths import EVALUATION_DIR
from ..core.project_models import Project
from ..core.validation import benchmark_notes, consistency_warnings

KEY_FACTOR_COUNT = 5
MIN_SUGGESTIONS = 3
MAX_SUGGESTIONS = 5


def _cell(value: Any) -> str:
    """Render a table cell, escaping pipe characters so tables stay valid."""
    return str(value).replace("|", "\\|").replace("\n", " ")


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [
        "| " + " | ".join(_cell(h) for h in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_cell(cell) for cell in row) + " |")
    return "\n".join(lines)


def _num(value: Any) -> str:
    return str(round(float(value), 2))


def _payback_value(months: float) -> str:
    if months >= NEVER_PAYBACK_MONTHS:
        return f"{_num(months)} (sentinel: never pays back within the model horizon)"
    return _num(months)


def _break_even_value(orders: float) -> str:
    if orders >= UNREACHABLE_BREAK_EVEN:
        return f"{_num(orders)} (sentinel: break-even not reachable, contribution per order is not positive)"
    return _num(orders)


def _complete_results(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Fill in missing analysis keys, keeping supplied values; recompute sensitivity if invalid."""
    prediction = predict_daily_orders(project)
    computed = analyze_costs_and_profits(project, prediction)
    results: Dict[str, Any] = {**computed, **dict(analysis_results)}

    sensitivity = results.get("sensitivity_analysis")
    suggestions = results.get("suggestions")
    sensitivity_ok = bool(sensitivity) and all(
        isinstance(item, (list, tuple)) and len(item) == 2 for item in sensitivity
    )
    suggestions_ok = isinstance(suggestions, list) and MIN_SUGGESTIONS <= len(suggestions) <= MAX_SUGGESTIONS
    if not (sensitivity_ok and suggestions_ok):
        results = {**results, **perform_sensitivity_analysis(project, results)}
    return results


def _save_break_even_chart(project: Project, results: Dict[str, Any]) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    scenarios = results.get("break_even_scenarios", [])
    xs = [float(item[0]) for item in scenarios]
    ys = [float(item[1]) for item in scenarios]

    fig, ax = plt.subplots(figsize=(7, 4.5))
    if xs:
        ax.plot(xs, ys, marker="o", label="Net profit")
    ax.axhline(0.0, color="gray", linestyle="--", label="Break-even line")
    break_even = float(results["break_even_daily_orders"])
    if break_even < UNREACHABLE_BREAK_EVEN:
        ax.axvline(break_even, color="red", linestyle=":", label=f"Break-even orders ({break_even:.1f}/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Net profit (CNY/month)")
    ax.set_title(f"Break-even analysis - {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _key_factors_in_entry_order(ranked: List[tuple]) -> List[tuple]:
    entry_order = [f.name for f in fields(Project)]
    top = ranked[:KEY_FACTOR_COUNT]
    return sorted(top, key=lambda item: entry_order.index(item[0]) if item[0] in entry_order else len(entry_order))


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report (Markdown, text and tables only) and return its path."""
    results = _complete_results(project, analysis_results)

    _save_break_even_chart(project, results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    sensitivity = [(str(name), float(value)) for name, value in results["sensitivity_analysis"]]
    ranked = sorted(sensitivity, key=lambda item: item[1], reverse=True)
    key_factors = _key_factors_in_entry_order(ranked)
    suggestions = list(results["suggestions"])[:MAX_SUGGESTIONS]

    parts: List[str] = []
    parts.append(f"# Feasibility Analysis Report: {project.name}\n")

    parts.append("## 1. Basic Information\n")
    parts.append(_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Longitude / Latitude", f"{project.longitude}, {project.latitude}"],
            ["Average item price (base, CNY)", _num(project.avg_item_price)],
            ["Platform subsidy rate", f"{project.platform_subsidy_rate:.1%}"],
            ["Price elasticity", _num(project.price_elasticity)],
            ["Category influence factor", _num(project.category_influence)],
        ],
    ))
    parts.append("")

    parts.append("## 2. Key Performance Indicators\n")
    parts.append(_table(
        ["Indicator", "Value"],
        [
            ["Average daily orders", _num(results["predicted_daily_orders"])],
            ["Customer unit price (CNY)", _num(results["avg_item_price"])],
            ["Gross profit margin (%)", _num(results["gross_profit_margin"])],
            ["Net profit (CNY/month)", _num(results["net_profit"])],
            ["Payback period (months)", _payback_value(float(results["payback_period_months"]))],
        ],
    ))
    parts.append("")

    parts.append("## 3. Cost Structure and Contribution\n")
    parts.append(_table(
        ["Item", "Value"],
        [
            ["Monthly revenue (CNY)", _num(results["monthly_revenue"])],
            ["Monthly variable cost (CNY)", _num(results["monthly_variable_cost"])],
            ["Monthly fixed cost incl. depreciation (CNY)", _num(results["fixed_costs_monthly"])],
            ["Equipment depreciation per month (CNY)", _num(results["depreciation_monthly"])],
            ["Variable cost per order (CNY)", _num(results["variable_cost_per_order"])],
            ["Contribution per order (CNY)", _num(results["contribution_per_order"])],
            ["Ingredient bulk discount applied", f"{float(results['ingredient_discount']):.0%}"],
            ["Delivery subsidy per order (CNY)", _num(results["delivery_subsidy_per_order"])],
        ],
    ))
    parts.append("")
    category_contribution = results.get("category_contribution", {})
    if category_contribution:
        parts.append("### Category unit contribution\n")
        parts.append(_table(
            ["Category", "Unit contribution (CNY)"],
            [[name, _num(value)] for name, value in category_contribution.items()],
        ))
        parts.append("")

    parts.append("## 4. Break-even Analysis\n")
    parts.append(f"Break-even average daily orders: {_break_even_value(float(results['break_even_daily_orders']))}\n")
    parts.append(_table(
        ["Scenario average daily orders", "Net profit (CNY/month)"],
        [[_num(orders), _num(profit)] for orders, profit in results.get("break_even_scenarios", [])],
    ))
    parts.append("")

    parts.append("## 5. Sensitivity Analysis Ranking (by degree of impact)\n")
    parts.append("Swing = change in net profit (CNY/month) when the factor moves by +/-10%.\n")
    parts.append(_table(
        ["Rank", "Factor", "Net profit swing (CNY/month)"],
        [[rank, name, _num(value)] for rank, (name, value) in enumerate(ranked, start=1)],
    ))
    parts.append("")

    parts.append("## 6. Key Factors Affecting Net Profit (in parameter entry order)\n")
    parts.append(_table(
        ["Factor", "Net profit swing (CNY/month)"],
        [[name, _num(value)] for name, value in key_factors],
    ))
    parts.append("")

    parts.append("## 7. Benchmark Check and Consistency Notes\n")
    for note in benchmark_notes(project):
        parts.append(f"- {note}")
    for warning in consistency_warnings(project):
        parts.append(f"- Note: {warning}")
    parts.append("")

    parts.append("## 8. Improvement Suggestions\n")
    for index, suggestion in enumerate(suggestions, start=1):
        parts.append(f"{index}. {suggestion}")
    parts.append("")

    content = "\n".join(parts)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(content, encoding="utf-8")
    return str(report_path)
