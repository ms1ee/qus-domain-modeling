"""Markdown feasibility report generation with break-even and sensitivity charts."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    NEVER_PAYBACK_MONTHS,
    PAYBACK_BENCHMARK_MONTHS,
    UNREACHABLE_BREAK_EVEN,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _table(headers: List[str], rows: List[List[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def _fmt_payback(value: float) -> str:
    if value >= NEVER_PAYBACK_MONTHS:
        return "Never pays back under current assumptions"
    return f"{value:.1f} months"


def _fmt_break_even(value: float) -> str:
    if value >= UNREACHABLE_BREAK_EVEN:
        return "Unreachable (negative unit contribution)"
    return f"{value:.1f} orders/day"


def _verdict(results: Dict[str, Any]) -> str:
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    if net <= 0:
        return "NOT FEASIBLE under current assumptions: the store does not reach a profitable operating state."
    if payback <= PAYBACK_BENCHMARK_MONTHS:
        return (
            f"FEASIBLE: positive monthly net profit with payback within "
            f"{PAYBACK_BENCHMARK_MONTHS:.0f} months."
        )
    return (
        "FEASIBLE WITH CAUTION: positive monthly net profit, but the payback period exceeds "
        f"{PAYBACK_BENCHMARK_MONTHS:.0f} months."
    )


def _plot_break_even(project, results: Dict[str, Any], path: Path) -> None:
    fixed = float(results["monthly_fixed_costs"])
    var_per_order = float(results["variable_cost_per_order"])
    price = float(results["avg_item_price"])
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    max_x = max(orders * 2.0, 10.0)
    if break_even < UNREACHABLE_BREAK_EVEN:
        max_x = max(max_x, break_even * 1.5)
    xs = [max_x * i / 50.0 for i in range(51)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    total_cost = [fixed + x * DAYS_PER_MONTH * var_per_order for x in xs]
    fixed_line = [fixed for _ in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Revenue", color="tab:blue")
    ax.plot(xs, total_cost, label="Total cost", color="tab:red")
    ax.plot(xs, fixed_line, label="Fixed cost", linestyle="--", color="gray")
    if break_even < UNREACHABLE_BREAK_EVEN:
        ax.axvline(break_even, color="purple", linestyle=":", label=f"Break-even ({break_even:.1f}/day)")
        ax.scatter([break_even], [break_even * DAYS_PER_MONTH * price], color="purple", zorder=5)
    ax.scatter(
        [orders], [orders * DAYS_PER_MONTH * price], color="green", zorder=5, label="Forecast operating point"
    )
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Break-even (CVP) analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_sensitivity(project, ranking: List[tuple], path: Path) -> None:
    names = [item[0] for item in ranking][::-1]
    values = [item[1] for item in ranking][::-1]
    colors = ["tab:green" if v >= 0 else "tab:red" for v in values]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(names, values, color=colors)
    ax.set_xlabel("Change in monthly net profit for +10% factor change (CNY)")
    ax.set_title(f"Sensitivity ranking: {project.name}")
    ax.axvline(0, color="black", linewidth=0.8)
    ax.grid(True, axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_fluctuation(project, fluctuation: Dict[str, Any], path: Path) -> None:
    days = fluctuation["day_names"]
    weekly = fluctuation["weekly_orders"]
    fig, ax = plt.subplots(figsize=(8, 4))
    colors = ["tab:orange" if d in ("Sat", "Sun") else "tab:blue" for d in days]
    ax.bar(days, weekly, color=colors)
    ax.set_ylabel("Predicted daily orders")
    ax.set_title(f"Weekly order fluctuation (STL): {project.name}")
    ax.grid(True, axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _build_markdown(
    project, results: Dict[str, Any], pred: Dict[str, Any], charts: Dict[str, str]
) -> str:
    fluct = pred["fluctuation"]
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("## 1. Store Profile")
    lines += _table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business circle type", project.business_circle_type],
            ["Coordinates (longitude, latitude)", f"{project.longitude:.4f}, {project.latitude:.4f}"],
        ],
    )
    add("")
    add("## 2. Category Composition")
    lines += _table(
        ["Category", "Share"],
        [[name, f"{share:.1%}"] for name, share in project.normalized_categories().items()],
    )
    add("")
    add("## 3. Key Performance Indicators")
    lines += _table(
        ["KPI", "Value"],
        [
            ["Average daily orders", f"{results['predicted_daily_orders']:.1f}"],
            ["Customer unit price (after subsidy)", f"{results['avg_item_price']:.2f} CNY"],
            ["Gross profit margin", f"{results['gross_profit_margin']:.1f}%"],
            ["Net profit (monthly)", f"{results['net_profit']:,.0f} CNY"],
            ["Payback period", _fmt_payback(results["payback_period_months"])],
            ["Break-even daily orders", _fmt_break_even(results["break_even_daily_orders"])],
        ],
    )
    add("")
    add(f"**Verdict:** {_verdict(results)}")
    add("")
    add("## 4. Order Volume Forecast Chain")
    lines += _table(
        ["Stage", "Value"],
        [
            ["Exposure (location factor applied)", f"{pred['exposure']:.1f} (factor {pred['location_factor']:.2f})"],
            ["In-store conversion rate", f"{pred['in_store_conversion_rate']:.2%} (category match {pred['category_match']:.3f})"],
            ["Order conversion rate", f"{pred['order_conversion_rate']:.2%}"],
            ["Platform subsidy rate", f"{pred['subsidy_rate']:.1%}"],
            ["Price elasticity coefficient", f"{pred['price_elasticity']:.2f}"],
            ["Demand uplift from subsidy", f"{pred['demand_uplift']:.3f}"],
            ["Category influence factor", f"{pred['category_influence']:.2f}"],
        ],
    )
    add("")
    add("## 5. Order Fluctuation Curves")
    lines += _table(
        ["Period", "Predicted orders/day"],
        [
            ["Weekdays (Mon-Fri)", f"{fluct['weekday_orders']:.1f}"],
            ["Weekends (Sat-Sun)", f"{fluct['weekend_orders']:.1f}"],
            ["Holidays", f"{fluct['holiday_orders']:.1f}"],
        ],
    )
    add("")
    lines += _table(
        ["Day"] + fluct["day_names"],
        [["Orders"] + [f"{v:.1f}" for v in fluct["weekly_orders"]]],
    )
    add("")
    add(f"![Weekly order fluctuation]({charts['fluctuation']})")
    add("")
    add("## 6. Cost Structure Analysis")
    fixed = results["fixed_cost_breakdown"]
    variable = results["variable_cost_breakdown"]
    lines += _table(
        ["Cost item", "Type", "Monthly amount (CNY)"],
        [
            ["Rent", "Fixed", f"{fixed['rent']:,.0f}"],
            ["Labor", "Fixed", f"{fixed['labor']:,.0f}"],
            ["Marketing", "Fixed", f"{fixed['marketing']:,.0f}"],
            ["Equipment depreciation", "Fixed", f"{fixed['depreciation']:,.0f}"],
            ["Ingredients", "Variable", f"{variable['ingredient']:,.0f}"],
            ["Packaging", "Variable", f"{variable['packaging']:,.0f}"],
            ["Commission", "Variable", f"{variable['commission']:,.0f}"],
            ["Platform fee", "Variable", f"{variable['platform_fee']:,.0f}"],
        ],
    )
    add("")
    add(
        f"Variable cost per order: {results['variable_cost_per_order']:.2f} CNY; "
        f"contribution per order: {results['contribution_per_order']:.2f} CNY "
        f"({results['contribution_margin_ratio']:.1%} of unit price)."
    )
    add("")
    add("### Category Contribution")
    lines += _table(
        ["Category", "Share", "Unit contribution (CNY)", "Monthly contribution (CNY)"],
        [
            [
                name,
                f"{item['share']:.1%}",
                f"{item['unit_contribution']:.2f}",
                f"{item['monthly_contribution']:,.0f}",
            ]
            for name, item in results["category_contribution"].items()
        ],
    )
    add("")
    add("## 7. Break-even (Cost-Volume-Profit) Analysis")
    add(f"![Break-even chart]({charts['break_even']})")
    add("")
    add(
        f"Monthly fixed costs of {results['monthly_fixed_costs']:,.0f} CNY must be covered by "
        f"contribution. Break-even volume: {_fmt_break_even(results['break_even_daily_orders'])}."
    )
    add("")
    add("## 8. Sensitivity Analysis")
    sensitivity = results.get("sensitivity_analysis", [])
    lines += _table(
        ["Rank", "Factor", "Impact on monthly net profit (+10%, CNY)"],
        [[i + 1, name, f"{delta:+,.0f}"] for i, (name, delta) in enumerate(sensitivity)],
    )
    add("")
    add(f"![Sensitivity chart]({charts['sensitivity']})")
    add("")
    add("## 9. Operational Improvement Suggestions")
    for index, item in enumerate(results.get("suggestions", []), start=1):
        add(f"{index}. {item}")
    add("")
    add("## 10. Feasibility Conclusion")
    add(_verdict(results))
    add("")
    return "\n".join(lines)


def generate_md_report(project, analysis_results) -> str:
    """Write a Markdown feasibility report and charts to EVALUATION_DIR; return the .md path."""
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    pred = predict_daily_orders(project)

    break_even_name = f"{project.name}_break_even_chart.png"
    sensitivity_name = f"{project.name}_sensitivity_chart.png"
    fluctuation_name = f"{project.name}_fluctuation_chart.png"
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    _plot_break_even(project, results, EVALUATION_DIR / break_even_name)
    _plot_sensitivity(project, results.get("sensitivity_analysis", []), EVALUATION_DIR / sensitivity_name)
    _plot_fluctuation(project, pred["fluctuation"], EVALUATION_DIR / fluctuation_name)

    charts = {
        "break_even": break_even_name,
        "sensitivity": sensitivity_name,
        "fluctuation": fluctuation_name,
    }
    markdown = _build_markdown(project, results, pred, charts)
    with report_path.open("w", encoding="utf-8") as handle:
        handle.write(markdown)
    return str(report_path)
