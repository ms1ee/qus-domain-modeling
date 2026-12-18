"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

from dataclasses import fields
from pathlib import Path
from typing import Any, Dict, List, Sequence

from ..analysis.cost_analyzer import (
    NEVER_PAYBACK_MONTHS,
    UNREACHABLE_BREAK_EVEN,
    perform_sensitivity_analysis,
)
from ..core.paths import EVALUATION_DIR
from ..core.project_models import Project
from ..core.validation import benchmark_notes, consistency_warnings

KEY_FACTOR_COUNT = 5


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _payback_value(months: float) -> str:
    if months >= NEVER_PAYBACK_MONTHS:
        return f"{months:.1f} (sentinel: never pays back within the model horizon)"
    return f"{months:.1f}"


def _break_even_value(orders: float) -> str:
    if orders >= UNREACHABLE_BREAK_EVEN:
        return f"{orders:.2f} (sentinel: break-even not reachable, contribution per order is not positive)"
    return f"{orders:.2f}"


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


def _key_factors_in_entry_order(sensitivity: List[tuple]) -> List[tuple]:
    entry_order = [f.name for f in fields(Project)]
    top = sensitivity[:KEY_FACTOR_COUNT]
    return sorted(top, key=lambda item: entry_order.index(item[0]) if item[0] in entry_order else len(entry_order))


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report (Markdown, text and tables only) and return its path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results = {**results, **perform_sensitivity_analysis(project, results)}

    _save_break_even_chart(project, results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    sensitivity = [(str(name), float(value)) for name, value in results["sensitivity_analysis"]]
    key_factors = _key_factors_in_entry_order(sensitivity)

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
            ["Average item price (base, CNY)", f"{project.avg_item_price:.2f}"],
            ["Platform subsidy rate", f"{project.platform_subsidy_rate:.1%}"],
            ["Price elasticity", f"{project.price_elasticity:.2f}"],
            ["Category influence factor", f"{project.category_influence:.2f}"],
        ],
    ))
    parts.append("")

    parts.append("## 2. Key Performance Indicators\n")
    parts.append(_table(
        ["Indicator", "Value"],
        [
            ["Average daily orders", f"{results['predicted_daily_orders']:.2f}"],
            ["Customer unit price (CNY)", f"{results['avg_item_price']:.2f}"],
            ["Gross profit margin (%)", f"{results['gross_profit_margin']:.2f}"],
            ["Net profit (CNY/month)", f"{results['net_profit']:.2f}"],
            ["Payback period (months)", _payback_value(float(results["payback_period_months"]))],
        ],
    ))
    parts.append("")

    parts.append("## 3. Cost Structure and Contribution\n")
    parts.append(_table(
        ["Item", "Value"],
        [
            ["Monthly revenue (CNY)", f"{results['monthly_revenue']:.2f}"],
            ["Monthly variable cost (CNY)", f"{results['monthly_variable_cost']:.2f}"],
            ["Monthly fixed cost incl. depreciation (CNY)", f"{results['fixed_costs_monthly']:.2f}"],
            ["Equipment depreciation per month (CNY)", f"{results['depreciation_monthly']:.2f}"],
            ["Variable cost per order (CNY)", f"{results['variable_cost_per_order']:.2f}"],
            ["Contribution per order (CNY)", f"{results['contribution_per_order']:.2f}"],
            ["Ingredient bulk discount applied", f"{results['ingredient_discount']:.0%}"],
            ["Delivery subsidy per order (CNY)", f"{results['delivery_subsidy_per_order']:.2f}"],
        ],
    ))
    parts.append("")
    category_contribution = results.get("category_contribution", {})
    if category_contribution:
        parts.append("### Category unit contribution\n")
        parts.append(_table(
            ["Category", "Unit contribution (CNY)"],
            [[name, f"{value:.2f}"] for name, value in category_contribution.items()],
        ))
        parts.append("")

    parts.append("## 4. Break-even Analysis\n")
    parts.append(f"Break-even average daily orders: {_break_even_value(float(results['break_even_daily_orders']))}\n")
    parts.append(_table(
        ["Scenario average daily orders", "Net profit (CNY/month)"],
        [[f"{orders:.2f}", f"{profit:.2f}"] for orders, profit in results.get("break_even_scenarios", [])],
    ))
    parts.append("")

    parts.append("## 5. Sensitivity Analysis Ranking (by degree of impact)\n")
    parts.append("Swing = change in net profit (CNY/month) when the factor moves by +/-10%.\n")
    parts.append(_table(
        ["Rank", "Factor", "Net profit swing (CNY/month)"],
        [[rank, name, f"{value:.2f}"] for rank, (name, value) in enumerate(sensitivity, start=1)],
    ))
    parts.append("")

    parts.append("## 6. Key Factors Affecting Net Profit (in parameter entry order)\n")
    parts.append(_table(
        ["Factor", "Net profit swing (CNY/month)"],
        [[name, f"{value:.2f}"] for name, value in key_factors],
    ))
    parts.append("")

    parts.append("## 7. Benchmark Check and Consistency Notes\n")
    for note in benchmark_notes(project):
        parts.append(f"- {note}")
    for warning in consistency_warnings(project):
        parts.append(f"- Note: {warning}")
    parts.append("")

    parts.append("## 8. Improvement Suggestions\n")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        parts.append(f"{index}. {suggestion}")
    parts.append("")

    content = "\n".join(parts)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(content, encoding="utf-8")
    return str(report_path)
