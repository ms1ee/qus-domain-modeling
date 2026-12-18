"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Dict, List, Mapping

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import FACTOR_LABELS, perform_sensitivity_analysis  # noqa: E402
from ..config import BENCHMARKS, DAYS_PER_MONTH  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validation import compare_with_benchmarks  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

SCENARIO_RATIOS = (0.50, 0.75, 1.00, 1.25, 1.50)


def _break_even_chart(project: Project, analysis: Mapping[str, object], chart_path: Path) -> None:
    price = float(analysis["avg_item_price"])
    variable = float(analysis["variable_cost_per_order"])
    fixed = float(analysis["monthly_fixed_costs"])
    predicted = float(analysis["predicted_daily_orders"])
    break_even = float(analysis["break_even_daily_orders"])

    max_orders = max(predicted * 2.0, break_even * 1.5, 10.0)
    xs = [max_orders * i / 100.0 for i in range(101)]
    revenue = [x * price * DAYS_PER_MONTH for x in xs]
    cost = [fixed + x * variable * DAYS_PER_MONTH for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, color="tab:green", label="Monthly revenue")
    ax.plot(xs, cost, color="tab:red", label="Monthly total cost")
    ax.axvline(predicted, color="tab:blue", linestyle=":", label=f"Forecast ({predicted:.1f} orders/day)")
    if break_even > 0:
        ax.axvline(break_even, color="gray", linestyle="--")
        ax.scatter(
            [break_even],
            [break_even * price * DAYS_PER_MONTH],
            color="black",
            zorder=5,
            label=f"Break-even ({break_even:.1f} orders/day)",
        )
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    chart_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)


def _scenario_rows(analysis: Mapping[str, object]) -> List[str]:
    price = float(analysis["avg_item_price"])
    variable = float(analysis["variable_cost_per_order"])
    fixed = float(analysis["monthly_fixed_costs"])
    predicted = float(analysis["predicted_daily_orders"])
    rows = [
        "| Scenario | Daily orders | Monthly revenue (CNY) | Monthly net profit (CNY) |",
        "|---|---|---|---|",
    ]
    for ratio in SCENARIO_RATIOS:
        orders = predicted * ratio
        revenue = orders * price * DAYS_PER_MONTH
        profit = revenue - orders * variable * DAYS_PER_MONTH - fixed
        rows.append(f"| {ratio:.0%} of forecast | {orders:.1f} | {revenue:,.0f} | {profit:,.0f} |")
    return rows


def _payback_text(payback: float) -> str:
    if payback < 0:
        return "Not within operating horizon (never pays back)"
    return f"{payback:.1f} months"


def _build_markdown(project: Project, analysis: Mapping[str, object],
                    sensitivity: List, suggestions: List[str], chart_name: str) -> str:
    lines: List[str] = []
    add = lines.append
    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    add("")
    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("|---|---|")
    add(f"| City | {project.city or '-'} |")
    add(f"| Region | {project.area or '-'} |")
    add(f"| Business district type | {project.business_circle_type or '-'} |")
    add(f"| Location (longitude, latitude) | {project.longitude:.5f}, {project.latitude:.5f} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value | Unit |")
    add("|---|---|---|")
    add(f"| Average daily orders | {analysis['predicted_daily_orders']:.1f} | orders/day |")
    add(f"| Customer unit price (after subsidy) | {analysis['avg_item_price']:.2f} | CNY |")
    add(f"| Gross profit margin | {analysis['gross_profit_margin']:.1%} | % |")
    add(f"| Monthly net profit | {analysis['net_profit']:,.0f} | CNY/month |")
    add(f"| Payback period | {_payback_text(float(analysis['payback_period_months']))} | months |")
    add(f"| Contribution margin rate | {analysis['contribution_margin_rate']:.1%} | % |")
    add(f"| Unit contribution | {analysis['unit_contribution']:.2f} | CNY/order |")
    be = float(analysis["break_even_daily_orders"])
    add(f"| Break-even orders | {be:.1f} | orders/day |" if be >= 0 else "| Break-even orders | not reachable | orders/day |")
    add("")

    add("## 3. Category Mix")
    add("")
    add("| Category | Share of sales |")
    add("|---|---|")
    for name, share in project.normalized_categories().items():
        add(f"| {name} | {share:.1%} |")
    add("")

    add("## 4. Cost Structure")
    add("")
    add("Fixed costs (monthly):")
    add("")
    add("| Item | CNY/month |")
    add("|---|---|")
    add(f"| Rent | {analysis['monthly_rent']:,.0f} |")
    add(f"| Core personnel salaries | {analysis['monthly_labor_cost']:,.0f} |")
    add(f"| Promotion / marketing | {analysis['monthly_marketing_cost']:,.0f} |")
    add(f"| Equipment depreciation | {analysis['equipment_depreciation']:,.0f} |")
    add(f"| **Total fixed** | **{analysis['monthly_fixed_costs']:,.0f}** |")
    add("")
    add("Variable costs (per order):")
    add("")
    add("| Item | CNY/order |")
    add("|---|---|")
    add(f"| Ingredients | {analysis['ingredient_cost_per_order']:.2f} |")
    add(f"| Packaging | {analysis['packaging_cost_per_order']:.2f} |")
    add(f"| Commission | {analysis['commission_cost_per_order']:.2f} |")
    add(f"| Platform fee | {analysis['platform_fee_per_order']:.2f} |")
    add(f"| **Total variable** | **{analysis['variable_cost_per_order']:.2f}** |")
    add("")
    tiers = analysis.get("applied_tiers", [])
    if tiers:
        add("Applied tiered cost rules:")
        add("")
        for tier in tiers:
            add(f"- {tier}")
        add("")

    add("## 5. Break-even Analysis")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")
    lines.extend(_scenario_rows(analysis))
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    add("Net profit swing (CNY/month) for a +/-10% change in each factor.")
    add("")
    add("| Rank | Factor | Sensitivity score |")
    add("|---|---|---|")
    for rank, (factor, score) in enumerate(sensitivity, start=1):
        label = FACTOR_LABELS.get(factor, factor)
        add(f"| {rank} | {label} | {float(score):,.2f} |")
    add("")

    add("## 7. Benchmark Comparison")
    add("")
    metrics = {
        "gross_profit_margin": float(analysis["gross_profit_margin"]),
        "contribution_margin_rate": float(analysis["contribution_margin_rate"]),
        "conversion_rate": project.conversion_rate,
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "payback_period_months": float(analysis["payback_period_months"]),
    }
    for note in compare_with_benchmarks(metrics):
        add(f"- {note}")
    add("")

    add("## 8. Recommendations")
    add("")
    for suggestion in suggestions:
        add(f"- {suggestion}")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Mapping[str, object]) -> str:
    """Write the feasibility report (Markdown) and break-even chart.

    Returns the path of the written .md file.
    """
    analysis: Dict[str, object] = dict(analysis_results)
    if "sensitivity_analysis" in analysis and "suggestions" in analysis:
        sensitivity = list(analysis["sensitivity_analysis"])
        suggestions = list(analysis["suggestions"])
    else:
        extra = perform_sensitivity_analysis(project, analysis)
        sensitivity = list(extra["sensitivity_analysis"])
        suggestions = list(extra["suggestions"])

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_name = f"{project.name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    _break_even_chart(project, analysis, chart_path)

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    content = _build_markdown(project, analysis, sensitivity, suggestions, chart_name)
    report_path.write_text(content, encoding="utf-8")
    return str(report_path)
