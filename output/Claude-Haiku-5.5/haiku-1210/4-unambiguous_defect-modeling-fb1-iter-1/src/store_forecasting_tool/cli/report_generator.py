"""Feasibility report (Markdown) and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import DAYS_PER_MONTH, perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _finite(value: Any) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def _fmt_num(value: Any, digits: int = 2) -> str:
    return f"{value:,.{digits}f}" if _fmt_finite_ok(value) else "n/a"


def _fmt_finite_ok(value: Any) -> bool:
    return _finite(value)


def _fmt_pct(value: Any) -> str:
    return f"{value * 100:.2f}%" if _finite(value) else "n/a"


def _fmt_payback(value: Any) -> str:
    if not _finite(value):
        return "not reached (never pays back)"
    return f"{value:.1f} months"


def _fmt_break_even(value: Any) -> str:
    if not _finite(value):
        return "n/a (no positive unit contribution)"
    return f"{value:.1f} orders/day"


def _draw_break_even_chart(project: Project, results: Dict[str, Any], chart_path: Path) -> Path:
    orders = float(results.get("predicted_daily_orders", 0.0))
    price = float(results.get("avg_item_price", project.avg_item_price))
    fixed_cost = float(results.get("monthly_fixed_cost", 0.0))
    variable_ratio = float(results.get("variable_cost_ratio", 0.0))
    break_even = results.get("break_even_daily_orders", float("inf"))

    upper = max(orders * 2.0, 50.0)
    if _finite(break_even):
        upper = max(upper, break_even * 1.5)
    xs = [upper * i / 100.0 for i in range(101)]
    revenue = [x * price * DAYS_PER_MONTH for x in xs]
    cost = [fixed_cost + r * variable_ratio for r in revenue]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, cost, label="Total monthly cost", color="tab:orange")
    if _finite(break_even):
        ax.axvline(break_even, linestyle="--", color="gray", linewidth=1)
        ax.scatter(
            [break_even],
            [break_even * price * DAYS_PER_MONTH],
            color="red",
            zorder=5,
            label=f"Break-even ({break_even:.1f} orders/day)",
        )
    ax.scatter(
        [orders],
        [orders * price * DAYS_PER_MONTH],
        color="green",
        zorder=5,
        label=f"Forecast ({orders:.1f} orders/day)",
    )
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("CNY per month")
    ax.set_title(f"Break-even analysis - {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _table(headers: List[str], rows: List[List[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def _build_markdown(project: Project, results: Dict[str, Any], chart_name: str) -> str:
    prediction = results.get("prediction_results", {}) or {}
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Report: {project.name}")
    add("")
    add(f"_Generated at {datetime.now():%Y-%m-%d %H:%M:%S}_")
    add("")

    add("## 1. Store Profile")
    add("")
    lines.extend(
        _table(
            ["Item", "Value"],
            [
                ["Store name", project.name],
                ["City", project.city or "n/a"],
                ["Region", project.area or "n/a"],
                ["Business district type", project.business_circle_type or "n/a"],
                ["Location (lon, lat)", f"{project.longitude:.4f}, {project.latitude:.4f}"],
                ["Initial investment (CNY)", _fmt_num(project.initial_investment)],
            ],
        )
    )
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    lines.extend(
        _table(
            ["KPI", "Value"],
            [
                ["Average daily orders", f"{results.get('predicted_daily_orders', 0):.2f} orders/day"],
                ["Customer unit price", f"{_fmt_num(results.get('avg_item_price'))} CNY"],
                ["Gross profit margin", _fmt_pct(results.get("gross_profit_margin"))],
                ["Net profit", f"{_fmt_num(results.get('net_profit'))} CNY/month"],
                ["Payback period", _fmt_payback(results.get("payback_period_months"))],
                ["Break-even daily orders", _fmt_break_even(results.get("break_even_daily_orders"))],
            ],
        )
    )
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    lines.extend(
        _table(
            ["Stage / parameter", "Value"],
            [
                ["Exposure (location-adjusted customers/day)", _fmt_num(prediction.get("exposure"))],
                ["Location factor", _fmt_num(prediction.get("location_factor"), 3)],
                ["Category match", _fmt_num(prediction.get("category_match"), 4)],
                ["In-store conversion rate", _fmt_pct(prediction.get("in_store_conversion_rate"))],
                ["Order conversion rate", _fmt_pct(prediction.get("order_conversion_rate"))],
                ["Platform subsidy rate", _fmt_pct(prediction.get("platform_subsidy_rate"))],
                ["Price elasticity coefficient", _fmt_num(prediction.get("price_elasticity_coefficient"))],
                ["Category influence factor", _fmt_num(prediction.get("category_influence_factor"))],
            ],
        )
    )
    add("")
    curves = prediction.get("fluctuation_curves", []) or []
    if curves:
        add("### Order fluctuation curves")
        add("")
        rows = []
        for curve in curves:
            values = curve.get("values", [])
            rows.append(
                [
                    curve.get("period_type", ""),
                    f"{sum(values):.1f}",
                    f"{max(values) if values else 0:.1f} (hour {values.index(max(values)) if values else 0})",
                    curve.get("trend_component", ""),
                    curve.get("seasonal_component", ""),
                ]
            )
        lines.extend(
            _table(["Period", "Daily orders", "Peak hourly orders", "Trend", "Seasonality"], rows)
        )
        add("")

    add("## 4. Cost Structure")
    add("")
    lines.extend(
        _table(
            ["Item", "Monthly amount (CNY)"],
            [
                ["Revenue", _fmt_num(results.get("monthly_revenue"))],
                ["Ingredient cost (variable)", _fmt_num(results.get("monthly_ingredient_cost"))],
                ["Packaging cost (variable)", _fmt_num(results.get("monthly_packaging_cost"))],
                ["Commission (variable)", _fmt_num(results.get("monthly_commission"))],
                ["Platform fee (variable)", _fmt_num(results.get("monthly_platform_fee"))],
                ["Rent (fixed)", _fmt_num(results.get("monthly_rent"))],
                ["Labor (fixed)", _fmt_num(results.get("monthly_labor_cost"))],
                ["Marketing (fixed)", _fmt_num(results.get("monthly_marketing_cost"))],
                ["Equipment depreciation (fixed)", _fmt_num(results.get("monthly_depreciation"))],
                ["Total fixed cost", _fmt_num(results.get("monthly_fixed_cost"))],
            ],
        )
    )
    add("")
    add(f"- Unit contribution per order: {_fmt_num(results.get('unit_contribution'))} CNY")
    add(f"- Contribution margin ratio: {_fmt_pct(results.get('contribution_margin_ratio'))}")
    add(f"- Variable cost ratio: {_fmt_pct(results.get('variable_cost_ratio'))}")
    rules = results.get("applied_tiered_rules", []) or []
    if rules:
        add("- Tiered cost rules applied:")
        for rule in rules:
            add(f"  - {rule}")
    else:
        add("- Tiered cost rules applied: none")
    add("")

    add("## 5. Break-Even Analysis")
    add("")
    add(
        f"The store breaks even at {_fmt_break_even(results.get('break_even_daily_orders'))}, "
        f"compared with a forecast of {results.get('predicted_daily_orders', 0):.2f} orders/day."
    )
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    sensitivity = results.get("sensitivity_analysis", []) or []
    rows = [
        [rank, name, _fmt_num(impact)]
        for rank, (name, impact) in enumerate(sensitivity, start=1)
    ]
    lines.extend(_table(["Rank", "Factor", "Net profit impact of +10% (CNY/month)"], rows))
    add("")
    if sensitivity:
        top = ", ".join(str(name) for name, _ in sensitivity[:3])
        add(f"Key factors affecting profitability: {top}.")
        add("")

    add("## 7. Improvement Suggestions")
    add("")
    suggestions = results.get("suggestions", []) or []
    for index, text in enumerate(suggestions, start=1):
        add(f"{index}. {text}")
    add("")

    add("## 8. Assumptions")
    add("")
    add(
        "- Monthly figures assume 30 operating days; equipment depreciation is spread over 36 months."
    )
    add(
        "- Order forecast: exposure x in-store conversion x order conversion x category influence factor."
    )
    add("- Platform subsidy reduces the customer unit price; demand responds via price elasticity.")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart.

    ``analysis_results`` is the output of ``analyze_costs_and_profits``, with or without
    the keys from ``perform_sensitivity_analysis`` merged in. The chart is written to
    ``EVALUATION_DIR / f"{project.name}_break_even_chart.png"``. Returns the path of the
    written Markdown file as a string.
    """
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _draw_break_even_chart(project, results, chart_path)

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    content = _build_markdown(project, results, chart_path.name)
    md_path.write_text(content, encoding="utf-8")
    return str(md_path)
