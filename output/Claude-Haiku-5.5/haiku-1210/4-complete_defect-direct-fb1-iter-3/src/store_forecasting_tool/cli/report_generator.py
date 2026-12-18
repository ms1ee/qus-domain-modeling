"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    MAX_BREAK_EVEN_ORDERS,
    PAYBACK_CAP_MONTHS,
    TARGET_PAYBACK_MONTHS,
    compute_monthly_economics,
    cost_parameters,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _safe_name(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", str(name).strip(), flags=re.UNICODE).strip("_")
    return cleaned or "project"


def _render_break_even_chart(project: Project, results: Dict[str, Any], path: Path) -> None:
    params = cost_parameters(project)
    price = float(results["avg_item_price"])
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    x_max = max(orders * 2.0, break_even * 1.5, 10.0)
    xs = [x_max * i / 100.0 for i in range(101)]
    revenue: List[float] = []
    total_cost: List[float] = []
    for x in xs:
        econ = compute_monthly_economics(x, price, params)
        revenue.append(econ["monthly_revenue"])
        total_cost.append(econ["monthly_fixed_cost"] + econ["monthly_variable_cost"])

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue")
    ax.plot(xs, total_cost, label="Monthly total cost")
    if break_even < MAX_BREAK_EVEN_ORDERS:
        ax.axvline(break_even, linestyle="--", color="gray",
                   label=f"Break-even: {break_even:.1f} orders/day")

    for label, factor in (("50%", 0.5), ("80%", 0.8), ("100%", 1.0), ("120%", 1.2), ("150%", 1.5)):
        scenario_orders = orders * factor
        econ = compute_monthly_economics(scenario_orders, price, params)
        ax.scatter([scenario_orders], [econ["monthly_revenue"]], zorder=3)
        ax.annotate(
            f"{label}\nnet {econ['monthly_net_profit']:,.0f}",
            (scenario_orders, econ["monthly_revenue"]),
            textcoords="offset points",
            xytext=(5, 8),
            fontsize=8,
        )

    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="upper left")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _payback_text(payback: float) -> str:
    if payback >= PAYBACK_CAP_MONTHS:
        return f"Not reached (capped at {PAYBACK_CAP_MONTHS:.0f})"
    return f"{payback:.1f}"


def _verdict(net: float, payback: float) -> str:
    if net > 0 and payback <= TARGET_PAYBACK_MONTHS:
        return "Feasible"
    if net > 0:
        return "Feasible with caution (payback longer than target)"
    return "Not feasible under current assumptions"


def _build_markdown(project: Project, results: Dict[str, Any], chart_name: str) -> str:
    lines: List[str] = []
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    categories = ", ".join(f"{k} {v * 100:.1f}%" for k, v in project.categories.items()) or "N/A"

    lines += [f"# Feasibility Analysis Report: {project.name}", ""]

    lines += ["## 1. Store Profile", "", "| Item | Value |", "|---|---|"]
    lines += [
        f"| City | {project.city or 'N/A'} |",
        f"| Region | {project.area or 'N/A'} |",
        f"| Business district type | {project.business_circle_type} |",
        f"| Coordinates (lon, lat) | {project.longitude:.5f}, {project.latitude:.5f} |",
        f"| Category mix | {categories} |",
        f"| List item price | {project.avg_item_price:,.2f} |",
        f"| Daily customer flow | {project.daily_customers:,.0f} |",
        f"| Initial investment | {project.initial_investment:,.2f} |",
        "",
    ]

    lines += ["## 2. Key Performance Indicators", "", "| KPI | Value |", "|---|---|"]
    lines += [
        f"| Average daily orders | {results['predicted_daily_orders']:,.1f} |",
        f"| Customer unit price (after subsidy) | {results['avg_item_price']:,.2f} |",
        f"| Gross profit margin | {results['gross_profit_margin']:.2f}% |",
        f"| Monthly net profit | {net:,.2f} |",
        f"| Payback period (months) | {_payback_text(payback)} |",
        f"| Break-even daily orders | {results['break_even_daily_orders']:,.1f} |",
        f"| Feasibility verdict | {_verdict(net, payback)} |",
        "",
    ]

    lines += ["## 3. Cost Structure", "", "### Fixed costs (monthly)", "", "| Item | Amount |", "|---|---|"]
    for key, value in results["fixed_cost_breakdown"].items():
        lines.append(f"| {key.capitalize()} | {value:,.2f} |")
    lines += [f"| **Total** | **{results['monthly_fixed_cost']:,.2f}** |", "",
              "### Variable costs (per order)", "", "| Item | Amount |", "|---|---|"]
    for key, value in results["variable_cost_breakdown"].items():
        lines.append(f"| {key.replace('_', ' ').capitalize()} | {value:,.2f} |")
    lines += [
        f"| **Total** | **{results['variable_cost_per_order']:,.2f}** |",
        "",
        f"Contribution per order: {results['contribution_per_order']:,.2f} "
        f"({results['contribution_margin_rate']:.2f}% of unit price).",
        "",
    ]

    lines += ["## 4. Category Contribution", "", "| Category | Unit contribution |", "|---|---|"]
    for name, value in results.get("category_unit_contribution", {}).items():
        lines.append(f"| {name} | {value:,.2f} |")
    lines.append("")

    lines += [
        "## 5. Break-even Analysis",
        "",
        "Monthly revenue and total cost against daily order volume. "
        "Scenario markers show 50%-150% of the forecast volume.",
        "",
        f"![Break-even chart]({chart_name})",
        "",
    ]

    lines += ["## 6. Sensitivity Ranking", "",
              "Change in monthly net profit for a +10% change in each driver.", "",
              "| Rank | Factor | Net profit impact (%) |", "|---|---|---|"]
    for rank, (factor, impact) in enumerate(results.get("sensitivity_analysis", []), start=1):
        lines.append(f"| {rank} | {factor} | {float(impact):+.2f} |")
    lines.append("")

    lines += ["## 7. Recommendations", ""]
    for suggestion in results.get("suggestions", []):
        lines.append(f"- {suggestion}")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write a Markdown feasibility report and break-even chart.

    Sensitivity keys are computed when missing. Returns the path of the written .md file.
    """
    results = dict(analysis_results)
    if "suggestions" not in results or "sensitivity_analysis" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    safe = _safe_name(project.name)
    chart_name = f"{project.name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    _render_break_even_chart(project, results, chart_path)

    markdown = _build_markdown(project, results, chart_name)
    report_path = EVALUATION_DIR / f"{safe}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
