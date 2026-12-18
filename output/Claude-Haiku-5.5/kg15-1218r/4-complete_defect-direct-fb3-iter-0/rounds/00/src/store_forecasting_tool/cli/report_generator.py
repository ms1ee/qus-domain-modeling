"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    GROSS_MARGIN_BENCHMARK,
    MIN_SAFETY_MARGIN,
    PAYBACK_HORIZON_MONTHS,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import DAYS_PER_MONTH, Project  # noqa: E402
from ..core.validators import INDUSTRY_BENCHMARKS  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
SCENARIO_MULTIPLIERS = (0.8, 1.0, 1.2)
SCENARIO_LABELS = ("-20%", "Base", "+20%")


def _num(value, default: float = 0.0) -> float:
    if value is None:
        return default
    return float(value)


def _fmt_payback(value: float) -> str:
    if not math.isfinite(value):
        return "Never (no payback)"
    return f"{value:.1f} months"


def _fmt_breakeven(value: float) -> str:
    if not math.isfinite(value):
        return "Not reachable"
    return f"{value:,.1f} orders/day"


def _md_table(headers, rows) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |"]
    lines.append("| " + " | ".join("---" for _ in headers) + " |")
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def save_break_even_chart(project: Project, results: dict, path: Path) -> Path:
    """Draw revenue vs. total cost against daily order volume and save as PNG."""
    daily = _num(results.get("predicted_daily_orders"))
    price = _num(results.get("avg_item_price"))
    fixed = _num(results.get("monthly_fixed_costs"))
    var_per_order = _num(results.get("variable_cost_per_order"))
    breakeven = _num(results.get("break_even_daily_orders"), default=math.inf)
    be_finite = math.isfinite(breakeven)

    x_max = max(daily * 2.0, breakeven * 1.5 if be_finite else 0.0, 10.0)
    xs = np.linspace(0.0, x_max, 200)
    revenue = xs * DAYS_PER_MONTH * price
    total_cost = fixed + xs * DAYS_PER_MONTH * var_per_order

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, color="tab:green", label="Revenue")
    ax.plot(xs, total_cost, color="tab:red", label="Total cost (fixed + variable)")
    ax.fill_between(
        xs,
        total_cost,
        revenue,
        where=revenue >= total_cost,
        color="tab:green",
        alpha=0.1,
        label="Profit zone",
    )

    if be_finite:
        be_revenue = breakeven * DAYS_PER_MONTH * price
        ax.axvline(breakeven, linestyle="--", color="gray")
        ax.scatter([breakeven], [be_revenue], color="black", zorder=5)
        ax.annotate(
            f"Break-even: {breakeven:.1f} orders/day",
            xy=(breakeven, be_revenue),
            xytext=(10, 15),
            textcoords="offset points",
        )

    for multiplier, label in zip(SCENARIO_MULTIPLIERS, SCENARIO_LABELS):
        orders = daily * multiplier
        scenario_revenue = orders * DAYS_PER_MONTH * price
        ax.scatter([orders], [scenario_revenue], color="tab:blue", zorder=5)
        ax.annotate(
            f"{label} ({orders:.0f}/day)",
            xy=(orders, scenario_revenue),
            xytext=(-60, -20),
            textcoords="offset points",
        )

    ax.set_title(f"Break-even analysis: {project.name}")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="upper left")
    fig.tight_layout()
    path = Path(path)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _verdict(results: dict) -> str:
    net = _num(results.get("net_profit"))
    payback = _num(results.get("payback_period_months"), default=math.inf)
    daily = _num(results.get("predicted_daily_orders"))
    breakeven = _num(results.get("break_even_daily_orders"), default=math.inf)
    safety = (daily - breakeven) / daily if daily > 0 and math.isfinite(breakeven) else 0.0
    if net <= 0 or not math.isfinite(payback):
        return "NOT FEASIBLE under the current assumptions"
    if payback <= PAYBACK_HORIZON_MONTHS and safety >= MIN_SAFETY_MARGIN:
        return "FEASIBLE"
    return "MARGINALLY FEASIBLE: review the risks and suggestions below"


def build_markdown(project: Project, results: dict, prediction: dict, chart_name: str) -> str:
    """Assemble the feasibility report as Markdown text."""
    lines: list[str] = []
    daily = _num(results.get("predicted_daily_orders"))
    price = _num(results.get("avg_item_price"))
    breakeven = _num(results.get("break_even_daily_orders"), default=math.inf)
    safety = (daily - breakeven) / daily if daily > 0 and math.isfinite(breakeven) else 0.0

    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated on {datetime.now():%Y-%m-%d %H:%M}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines += _md_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Coordinates (lon, lat)", f"{project.longitude:.5f}, {project.latitude:.5f}"],
            ["Average item price (list)", f"{project.avg_item_price:,.2f}"],
            ["Initial investment", f"{project.initial_investment:,.2f}"],
        ],
    )
    lines.append("")
    lines += _md_table(
        ["Category", "Share"],
        [[name, f"{ratio:.1%}"] for name, ratio in project.categories.items()],
    )
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines += _md_table(
        ["Indicator", "Value"],
        [
            ["Average daily orders", f"{daily:,.1f}"],
            ["Customer unit price (after subsidy)", f"{price:,.2f}"],
            ["Gross profit margin", f"{_num(results.get('gross_profit_margin')):.1%}"],
            ["Monthly net profit", f"{_num(results.get('net_profit')):,.2f}"],
            ["Annual net profit", f"{_num(results.get('annual_net_profit')):,.2f}"],
            ["Payback period", _fmt_payback(_num(results.get("payback_period_months"), math.inf))],
            ["Break-even daily orders", _fmt_breakeven(breakeven)],
            ["Margin of safety", f"{safety:.1%}"],
        ],
    )
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    lines += _md_table(
        ["Stage", "Value"],
        [
            ["Location factor", f"{prediction['location_factor']:.2f}"],
            ["Exposure (daily)", f"{prediction['exposure']:,.1f}"],
            ["Category match score", f"{prediction['category_match']:.3f}"],
            ["In-store conversion", f"{prediction['in_store_conversion']:.1%}"],
            ["Demand uplift from subsidy", f"{prediction['demand_uplift']:.3f}"],
            ["Order conversion", f"{prediction['order_conversion']:.1%}"],
            ["Category influence factor", f"{prediction['category_influence']:.2f}"],
        ],
    )
    lines.append("")
    curves = prediction["fluctuation_curves"]
    lines += _md_table(
        ["Period", "Expected daily orders", "Factor"],
        [
            ["Weekday", f"{curves['weekday_orders']:,.1f}", f"{curves['weekday_factor']:.3f}"],
            ["Weekend", f"{curves['weekend_orders']:,.1f}", f"{curves['weekend_factor']:.3f}"],
            ["Holiday", f"{curves['holiday_orders']:,.1f}", f"{curves['holiday_factor']:.3f}"],
        ],
    )
    lines.append("")
    lines += _md_table(
        ["Day", "Expected orders"],
        [[day, f"{value:,.1f}"] for day, value in curves["weekly_orders"].items()],
    )
    lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    breakdown = results.get("cost_breakdown", {})
    rows = [
        [name.replace("_", " ").capitalize(), info["type"], f"{info['monthly']:,.2f}"]
        for name, info in breakdown.items()
    ]
    lines += _md_table(["Cost item", "Type", "Monthly amount"], rows)
    lines.append("")
    lines.append(f"- Monthly revenue: {_num(results.get('monthly_revenue')):,.2f}")
    lines.append(f"- Monthly variable costs: {_num(results.get('monthly_variable_costs')):,.2f}")
    lines.append(f"- Monthly fixed costs: {_num(results.get('monthly_fixed_costs')):,.2f}")
    lines.append(f"- Ingredient bulk discount applied: {_num(results.get('ingredient_discount')):.0%}")
    lines.append(f"- Platform fee rebate applied: {_num(results.get('platform_rebate')):.0%}")
    lines.append("")

    lines.append("## 5. Contribution Margin Analysis")
    lines.append("")
    lines += _md_table(
        ["Unit", "Unit contribution"],
        [
            ["Blended product (per order)", f"{_num(results.get('unit_contribution')):,.2f}"],
            *[
                [f"Category: {name}", f"{value:,.2f}"]
                for name, value in results.get("category_contribution", {}).items()
            ],
        ],
    )
    lines.append("")

    lines.append("## 6. Break-even Analysis")
    lines.append("")
    lines.append(f"- Break-even average daily orders: {_fmt_breakeven(breakeven)}")
    lines.append(f"- Current forecast: {daily:,.1f} orders/day")
    lines.append(f"- Margin of safety: {safety:.1%}")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")

    lines.append("## 7. Sensitivity Ranking")
    lines.append("")
    sensitivity = results.get("sensitivity_analysis", [])
    lines += _md_table(
        ["Rank", "Factor", "Net profit change for +10%"],
        [
            [rank, name, f"{impact:+,.2f}"]
            for rank, (name, impact) in enumerate(sensitivity, start=1)
        ],
    )
    lines.append("")

    lines.append("## 8. Benchmark Comparison")
    lines.append("")
    benchmark_rows = []
    for field_name, (low, high, label) in INDUSTRY_BENCHMARKS.items():
        value = float(getattr(project, field_name))
        status = "Within benchmark" if low <= value <= high else "Outside benchmark"
        benchmark_rows.append([label, f"{value:.1%}", f"{low:.0%}-{high:.0%}", status])
    gm_low, gm_high = GROSS_MARGIN_BENCHMARK
    gross_margin = _num(results.get("gross_profit_margin"))
    benchmark_rows.append(
        [
            "Gross profit margin",
            f"{gross_margin:.1%}",
            f"{gm_low:.0%}-{gm_high:.0%}",
            "Within benchmark" if gm_low <= gross_margin <= gm_high else "Outside benchmark",
        ]
    )
    lines += _md_table(["Metric", "Value", "Benchmark", "Status"], benchmark_rows)
    lines.append("")

    lines.append("## 9. Suggestions")
    lines.append("")
    for tip in results.get("suggestions", []):
        lines.append(f"- {tip}")
    lines.append("")

    lines.append("## 10. Conclusion")
    lines.append("")
    lines.append(f"**Verdict: {_verdict(results)}**")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the Markdown feasibility report and break-even chart.

    Returns the path of the written .md file as a string.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    save_break_even_chart(project, results, chart_path)

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    markdown = build_markdown(project, results, prediction, chart_path.name)
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
