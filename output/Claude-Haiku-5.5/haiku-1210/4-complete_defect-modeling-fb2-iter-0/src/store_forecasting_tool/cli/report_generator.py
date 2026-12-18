"""Markdown feasibility report generation with break-even chart."""

from __future__ import annotations

import math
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
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validation import validate_project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    if not math.isfinite(value):
        return "N/A"
    return f"{value:,.2f}"


def _payback_text(value) -> str:
    if value is None or not math.isfinite(float(value)):
        return "Not recoverable under current assumptions (never pays back)"
    return f"{float(value):.2f} months"


def _save_break_even_chart(project: Project, scenarios: Dict[str, Any], path: Path) -> None:
    rows = scenarios["scenarios"]
    volumes = [row["order_volume"] for row in rows]
    revenue = [row["total_revenue"] for row in rows]
    cost = [row["total_cost"] for row in rows]
    break_even = scenarios["break_even_daily_orders"]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(volumes, revenue, marker="o", label="Monthly revenue")
    ax.plot(volumes, cost, marker="s", label="Monthly total cost")
    if math.isfinite(break_even):
        ax.axvline(break_even, color="red", linestyle="--", label=f"Break-even ~ {break_even:.1f} orders/day")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _table(headers: List[str], rows: List[List[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def _render_markdown(
    project: Project,
    results: Dict[str, Any],
    prediction: Dict[str, Any],
    scenarios: Dict[str, Any],
    chart_name: str,
) -> str:
    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {datetime.now().isoformat(timespec='seconds')}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.extend(
        _table(
            ["Item", "Value"],
            [
                ["City", project.city],
                ["Region / area", project.area],
                ["Business district type", project.business_circle_type],
                ["Location (longitude, latitude)", f"{project.longitude}, {project.latitude}"],
                ["Initial investment", _money(float(project.initial_investment))],
            ],
        )
    )
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.extend(
        _table(
            ["Indicator", "Value"],
            [
                ["Average daily orders", f"{float(results['predicted_daily_orders']):.2f}"],
                ["Customer unit price (after subsidy)", _money(float(results["avg_item_price"]))],
                ["Gross profit margin", f"{float(results['gross_profit_margin']):.2%}"],
                ["Monthly net profit", _money(float(results["net_profit"]))],
                ["Payback period", _payback_text(results.get("payback_period_months"))],
            ],
        )
    )
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.extend(
        _table(
            ["Conversion stage", "Rate"],
            [[s["stage_name"], f"{float(s['conversion_rate']):.4f}"] for s in prediction["conversion_stages"]],
        )
    )
    lines.append("")
    lines.extend(
        _table(
            ["Period", "Average daily orders", "Fluctuation factor"],
            [
                [
                    period,
                    f"{float(prediction['period_daily_orders'][period]):.2f}",
                    f"{float(prediction['period_fluctuation_factors'][period]):.4f}",
                ]
                for period in ("weekday", "weekend", "holiday")
            ],
        )
    )
    lines.append("")
    lines.append(
        f"Platform subsidy rate: {float(prediction['platform_subsidy_rate']):.2%}; "
        f"price elasticity: {float(prediction['price_elasticity']):.2f}; "
        f"category influence factor: {float(prediction['category_influence_factor']):.2f}; "
        f"category match factor: {float(prediction['category_match_factor']):.4f}."
    )
    lines.append("")

    lines.append("## 4. Cost Structure")
    lines.extend(
        _table(
            ["Cost item", "Expense type", "Behaviour", "Monthly amount"],
            [
                [c["name"], c["expense_type"], c["cost_behavior"], _money(float(c["monthly_amount"]))]
                for c in results.get("cost_items", [])
            ],
        )
    )
    lines.append("")
    lines.append(f"Monthly revenue: {_money(float(results.get('monthly_revenue', 0.0)))}")
    lines.append("")
    if results.get("applied_tiers"):
        lines.append("Applied tiered cost rules:")
        for tier in results["applied_tiers"]:
            lines.append(f"- {tier}")
        lines.append("")

    lines.append("## 5. Break-even Analysis")
    be = scenarios["break_even_daily_orders"]
    be_text = f"{be:.2f} orders/day" if math.isfinite(be) else "Not reachable (non-positive unit contribution)"
    lines.append(f"- Break-even average daily orders: {be_text}")
    lines.append(f"- Monthly fixed costs: {_money(float(scenarios['monthly_fixed_costs']))}")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")
    lines.extend(
        _table(
            ["Daily orders", "Monthly revenue", "Monthly total cost", "Monthly profit"],
            [
                [
                    f"{row['order_volume']:.2f}",
                    _money(row["total_revenue"]),
                    _money(row["total_cost"]),
                    _money(row["profit"]),
                ]
                for row in scenarios["scenarios"]
            ],
        )
    )
    lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    ranking = results.get("sensitivity_analysis", [])
    if ranking:
        lines.extend(
            _table(
                ["Rank", "Parameter", "Impact score (net profit change per 10%)"],
                [[i + 1, name, f"{float(score):.2f}"] for i, (name, score) in enumerate(ranking)],
            )
        )
    else:
        lines.append("No sensitivity data available.")
    lines.append("")

    lines.append("## 7. Suggestions")
    suggestions = results.get("suggestions", [])
    if suggestions:
        for item in suggestions:
            lines.append(f"- {item}")
    else:
        lines.append("No suggestions.")
    lines.append("")

    lines.append("## 8. Validation Notes")
    messages = validate_project(project)
    if messages:
        for message in messages:
            lines.append(f"- {message}")
    else:
        lines.append("- All inputs passed range, benchmark and consistency checks.")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write a Markdown feasibility report and a break-even chart.

    ``analysis_results`` is the ``analyze_costs_and_profits`` dictionary, with or
    without the ``perform_sensitivity_analysis`` keys merged in. Returns the path
    of the written ``.md`` file as a string. The chart is written to
    ``EVALUATION_DIR / f"{project.name}_break_even_chart.png"``.
    """
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        extra = perform_sensitivity_analysis(project, results)
        results = {**extra, **results}

    prediction = predict_daily_orders(project)
    scenarios = build_break_even_scenarios(project, results)

    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _save_break_even_chart(project, scenarios, chart_path)

    markdown = _render_markdown(project, results, prediction, scenarios, chart_path.name)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
