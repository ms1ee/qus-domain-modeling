"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import datetime
from pathlib import Path
from typing import Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..core.project_models import Project  # noqa: E402
from ..analysis.prediction_engine import get_parameters, predict_daily_orders  # noqa: E402
from ..analysis.cost_analyzer import (  # noqa: E402
    BREAK_EVEN_CAP,
    DAYS_PER_MONTH,
    PAYBACK_GOOD_MONTHS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

_REQUIRED_KEYS = (
    "unit_contribution",
    "effective_unit_price",
    "fixed_monthly_costs",
    "break_even_daily_orders",
    "monthly_subsidy_income",
    "variable_cost_ratio",
)


def _complete_results(project: Project, analysis_results: dict) -> dict:
    if all(key in analysis_results for key in _REQUIRED_KEYS):
        return dict(analysis_results)
    prediction = predict_daily_orders(project)
    merged = dict(analyze_costs_and_profits(project, prediction))
    merged.update(analysis_results)
    return merged


def _safe_name(name: str) -> str:
    return name.replace("/", "_").replace("\\", "_")


def _plot_break_even(project: Project, results: dict, path: Path) -> Path:
    price = float(results["effective_unit_price"])
    contribution = float(results["unit_contribution"])
    fixed = float(results["fixed_monthly_costs"])
    subsidy = float(results["monthly_subsidy_income"])
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    var_ratio = 1.0 - contribution / price if price > 0 else 0.0

    x_max = max(orders * 2.0, 10.0)
    if break_even < BREAK_EVEN_CAP:
        x_max = max(x_max, break_even * 1.5)
    xs = [x_max * i / 100.0 for i in range(101)]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(
        xs,
        [fixed + DAYS_PER_MONTH * x * price * var_ratio for x in xs],
        color="black",
        linestyle="--",
        label="Total cost",
    )
    scenarios = [(0.9, "Price -10%"), (1.0, "Base price"), (1.1, "Price +10%")]
    markers = ["o", "s", "^"]
    for (factor, label), marker in zip(scenarios, markers):
        revenue = [DAYS_PER_MONTH * x * price * factor + subsidy for x in xs]
        ax.plot(xs, revenue, label=f"Revenue ({label})")
        denom = DAYS_PER_MONTH * price * factor * (1.0 - var_ratio)
        if denom > 0:
            be_x = (fixed - subsidy) / denom
            if 0 <= be_x <= x_max:
                be_y = DAYS_PER_MONTH * be_x * price * factor + subsidy
                ax.scatter([be_x], [be_y], marker=marker, s=60, zorder=5)
                ax.annotate(
                    f"{be_x:.1f}",
                    (be_x, be_y),
                    textcoords="offset points",
                    xytext=(5, 8),
                    fontsize=8,
                )
    ax.axvline(orders, color="gray", linestyle=":", label=f"Predicted orders ({orders:.1f}/day)")
    ax.set_title(f"Break-even Analysis: {project.name}")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _table(headers: Sequence[str], rows: List[Sequence[object]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def _fmt(value: float, digits: int = 2) -> str:
    return f"{value:,.{digits}f}"


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart; return the .md path."""
    results = _complete_results(project, analysis_results)
    if "sensitivity_analysis" in results and "suggestions" in results:
        ranking = list(results["sensitivity_analysis"])
        suggestions = list(results["suggestions"])
    else:
        sens = perform_sensitivity_analysis(project, results)
        ranking = list(sens["sensitivity_analysis"])
        suggestions = list(sens["suggestions"])

    prediction = predict_daily_orders(project)
    params = get_parameters()
    safe = _safe_name(project.name)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = _plot_break_even(
        project, results, EVALUATION_DIR / f"{safe}_break_even_chart.png"
    )

    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    payback_ok = bool(results.get("payback_achieved", net > 0))
    break_even = float(results["break_even_daily_orders"])
    if net > 0 and payback_ok and payback <= PAYBACK_GOOD_MONTHS:
        verdict = "FEASIBLE: the store is profitable and pays back within the target period."
    elif net > 0:
        verdict = (
            f"MARGINALLY FEASIBLE: the store is profitable, but the payback period "
            f"({payback:.1f} months) exceeds the {PAYBACK_GOOD_MONTHS:.0f}-month target."
        )
    else:
        verdict = "NOT FEASIBLE under current assumptions: the store does not reach break-even."

    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated: {datetime.datetime.now():%Y-%m-%d %H:%M}")
    lines.append("")
    lines.append("## 1. Project Overview")
    lines.append("")
    lines.extend(
        _table(
            ["Item", "Value"],
            [
                ["City", project.city],
                ["Region (area)", project.area],
                ["Business district type", project.business_circle_type],
                ["Coordinates (lon, lat)", f"{project.longitude:.4f}, {project.latitude:.4f}"],
                ["Daily passenger flow", _fmt(project.daily_customers, 0)],
                ["Average item price (list)", _fmt(project.avg_item_price)],
                ["Initial investment", _fmt(project.initial_investment, 0)],
            ],
        )
    )
    lines.append("")
    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    payback_text = (
        f"{payback:.1f}" if payback_ok else "Not achieved (capped at 999.0 in the model)"
    )
    lines.extend(
        _table(
            ["Indicator", "Value"],
            [
                ["Average daily orders", _fmt(float(results["predicted_daily_orders"]), 1)],
                ["Customer unit price (after subsidy)", _fmt(float(results["avg_item_price"]))],
                ["Gross profit margin (%)", _fmt(float(results["gross_profit_margin"]), 1)],
                ["Monthly net profit", _fmt(net, 0)],
                ["Payback period (months)", payback_text],
                ["Break-even daily orders", _fmt(min(break_even, BREAK_EVEN_CAP), 1)],
            ],
        )
    )
    lines.append("")
    lines.append("## 3. Forecasting Assumptions")
    lines.append("")
    lines.extend(
        _table(
            ["Parameter", "Value"],
            [
                ["Platform subsidy rate", f"{params['platform_subsidy_rate']:.1%}"],
                ["Price elasticity coefficient", _fmt(params["price_elasticity"])],
                ["Category influence factor", _fmt(params["category_influence"])],
                ["Exposure factor", _fmt(float(prediction["exposure_factor"]))],
                ["Category match factor", _fmt(float(prediction["category_match"]))],
                ["Order conversion rate", f"{float(prediction['order_conversion_rate']):.2%}"],
            ],
        )
    )
    lines.append("")
    lines.append("## 4. Cost Structure and Contribution")
    lines.append("")
    lines.extend(
        _table(
            ["Item", "Value"],
            [
                ["Fixed monthly costs (rent, labor, marketing, depreciation)", _fmt(float(results["fixed_monthly_costs"]), 0)],
                ["Variable cost ratio", f"{float(results['variable_cost_ratio']):.2%}"],
                ["Unit contribution per order", _fmt(float(results["unit_contribution"]))],
                ["Monthly delivery subsidy income", _fmt(float(results["monthly_subsidy_income"]), 0)],
                ["Monthly revenue", _fmt(float(results.get("monthly_revenue", 0.0)), 0)],
            ],
        )
    )
    contrib_by_cat = results.get("monthly_contribution_by_category", {})
    if contrib_by_cat:
        lines.append("")
        lines.extend(
            _table(
                ["Category", "Monthly contribution"],
                [[name, _fmt(value, 0)] for name, value in contrib_by_cat.items()],
            )
        )
    lines.append("")
    lines.append("## 5. Order Volume Fluctuation")
    lines.append("")
    period = prediction["period_orders"]
    lines.extend(
        _table(
            ["Period", "Average daily orders"],
            [
                ["Weekday", _fmt(float(period["weekday"]), 1)],
                ["Weekend", _fmt(float(period["weekend"]), 1)],
                ["Holiday", _fmt(float(period["holiday"]), 1)],
            ],
        )
    )
    lines.append("")
    lines.append("## 6. Break-even Analysis")
    lines.append("")
    lines.append(f"Break-even point: {min(break_even, BREAK_EVEN_CAP):,.1f} orders per day.")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_path.name})")
    lines.append("")
    lines.append("## 7. Sensitivity Ranking")
    lines.append("")
    lines.append("Monthly net profit change when each factor rises by 10% (ranked by absolute impact):")
    lines.append("")
    lines.extend(
        _table(
            ["Rank", "Factor", "Net profit impact per +10%"],
            [[i + 1, name, _fmt(float(value), 2)] for i, (name, value) in enumerate(ranking)],
        )
    )
    lines.append("")
    lines.append("## 8. Suggestions")
    lines.append("")
    for suggestion in suggestions:
        lines.append(f"- {suggestion}")
    lines.append("")
    lines.append("## 9. Feasibility Conclusion")
    lines.append("")
    lines.append(verdict)
    lines.append("")

    report_path = EVALUATION_DIR / f"{safe}_feasibility_report.md"
    with open(report_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return str(report_path)
