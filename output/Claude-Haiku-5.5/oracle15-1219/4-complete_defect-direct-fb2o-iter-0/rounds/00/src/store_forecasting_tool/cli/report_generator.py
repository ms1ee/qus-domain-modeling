"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Iterable, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.config import get_settings  # noqa: E402
from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import Project  # noqa: E402

# src/store_forecasting_tool/cli/report_generator.py -> <task root>/evaluation/
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

SCENARIO_MULTIPLIERS = (0.7, 0.85, 1.0, 1.15, 1.3)


def _finite(value: float) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def _fmt_money(value: float) -> str:
    return f"{value:,.2f}" if _finite(value) else "N/A"


def _fmt_pct(value: float) -> str:
    return f"{value:.1%}" if _finite(value) else "N/A"


def _fmt_orders(value: float) -> str:
    return f"{value:,.1f}" if _finite(value) else "Not reachable"


def _fmt_payback(value: float) -> str:
    if not _finite(value):
        return "Never (no payback under current assumptions)"
    return f"{value:.1f} months"


def _table(headers: Sequence[str], rows: Iterable[Sequence[object]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def _draw_break_even_chart(project: Project, a: dict, path: Path) -> None:
    price = float(a["avg_item_price"])
    var_ratio = float(a["variable_cost_ratio"])
    fixed = float(a["monthly_fixed_cost"])
    days = int(a["operating_days_per_month"])
    orders = float(a["predicted_daily_orders"])
    be = float(a["break_even_daily_orders"])

    candidates = [orders * 2.0, 10.0]
    if _finite(be):
        candidates.append(be * 1.5)
    x_max = max(candidates)
    xs = [x_max * i / 100.0 for i in range(101)]
    revenue = [x * days * price for x in xs]
    total_cost = [fixed + r * var_ratio for r in revenue]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))

    ax1.plot(xs, revenue, label="Revenue", color="tab:green")
    ax1.plot(xs, total_cost, label="Total cost", color="tab:red")
    ax1.axhline(fixed, linestyle="--", color="gray", label="Fixed cost")
    if _finite(be):
        ax1.axvline(be, linestyle="--", color="tab:purple", label=f"Break-even ({be:.1f}/day)")
    ax1.axvline(orders, linestyle=":", color="tab:blue", label=f"Predicted ({orders:.1f}/day)")
    ax1.set_xlabel("Daily orders")
    ax1.set_ylabel("Monthly amount")
    ax1.set_title(f"Break-even analysis: {project.name}")
    ax1.legend(fontsize=8)
    ax1.grid(alpha=0.3)

    scenario_orders = [orders * m for m in SCENARIO_MULTIPLIERS]
    scenario_profit = [
        x * days * price * (1.0 - var_ratio) - fixed for x in scenario_orders
    ]
    colors = ["tab:red" if p < 0 else "tab:green" for p in scenario_profit]
    labels = [f"{int(round(m * 100))}%" for m in SCENARIO_MULTIPLIERS]
    ax2.bar(labels, scenario_profit, color=colors)
    ax2.axhline(0, color="black", linewidth=0.8)
    ax2.set_xlabel("Order volume scenario (vs. predicted)")
    ax2.set_ylabel("Monthly net profit")
    ax2.set_title("Net profit under order volume scenarios")
    ax2.grid(alpha=0.3, axis="y")

    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _build_markdown(project: Project, a: dict, chart_name: str) -> str:
    lines: List[str] = []
    fixed = a["fixed_cost_breakdown"]
    rates = a["applied_rates"]
    settings = get_settings()

    lines.append(f"# Store Feasibility Report: {project.name}")
    lines.append("")
    lines.append("## 1. Store Profile")
    lines += _table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region / area", project.area],
            ["Business district type", project.business_circle_type],
            ["Coordinates (lon, lat)", f"{project.longitude}, {project.latitude}"],
            ["Average item price (list)", _fmt_money(project.avg_item_price)],
            ["Initial investment", _fmt_money(project.initial_investment)],
        ],
    )
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines += _table(
        ["Indicator", "Value"],
        [
            ["Average daily orders", _fmt_orders(a["predicted_daily_orders"])],
            ["Customer unit price (after subsidy)", _fmt_money(a["avg_item_price"])],
            ["Gross profit margin", _fmt_pct(a["gross_profit_margin"])],
            ["Monthly revenue", _fmt_money(a["monthly_revenue"])],
            ["Monthly net profit", _fmt_money(a["net_profit"])],
            ["Payback period", _fmt_payback(a["payback_period_months"])],
            ["Break-even daily orders", _fmt_orders(a["break_even_daily_orders"])],
        ],
    )
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.append(
        f"- Platform subsidy rate: {settings.subsidy_rate:.1%}; price elasticity: {settings.price_elasticity}; "
        f"category influence factor: {settings.category_influence}"
    )
    lines += _table(
        ["Period", "Average daily orders"],
        [
            ["Weekday", _fmt_orders(a["weekday_orders"])],
            ["Weekend", _fmt_orders(a["weekend_orders"])],
            ["Holiday", _fmt_orders(a["holiday_orders"])],
        ],
    )
    lines.append("")
    curve = a.get("weekly_order_curve", {})
    if curve:
        lines.append("Weekly order fluctuation curve:")
        lines.append("")
        lines += _table(["Day", "Orders"], [[d, _fmt_orders(v)] for d, v in curve.items()])
        lines.append("")

    lines.append("## 4. Cost Structure")
    lines += _table(
        ["Fixed cost item", "Monthly amount"],
        [[k.replace("_", " ").capitalize(), _fmt_money(v)] for k, v in fixed.items()]
        + [["Total fixed cost", _fmt_money(a["monthly_fixed_cost"])]],
    )
    lines.append("")
    lines += _table(
        ["Variable cost item", "Rate (of revenue)"],
        [[k.replace("_", " ").capitalize(), _fmt_pct(v)] for k, v in rates.items()]
        + [["Total variable cost ratio", _fmt_pct(a["variable_cost_ratio"])]],
    )
    lines.append("")
    lines.append(f"- Contribution per order: {_fmt_money(a['contribution_per_order'])}")
    cat_contrib = a.get("category_unit_contribution", {})
    if cat_contrib:
        lines.append("")
        lines += _table(
            ["Category", "Allocated unit contribution"],
            [[k, _fmt_money(v)] for k, v in cat_contrib.items()],
        )
    lines.append("")

    lines.append("## 5. Break-even Analysis")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    lines.append("Change in monthly net profit when each factor rises by 10%:")
    lines.append("")
    sens = a.get("sensitivity_analysis", [])
    lines += _table(
        ["Rank", "Factor", "Change in monthly net profit"],
        [[i + 1, name, _fmt_money(delta)] for i, (name, delta) in enumerate(sens)],
    )
    lines.append("")

    lines.append("## 7. Suggestions")
    for item in a.get("suggestions", []):
        lines.append(f"- {item}")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a Markdown feasibility report and break-even chart to EVALUATION_DIR.

    Args:
        project: the evaluated project.
        analysis_results: output of analyze_costs_and_profits, optionally already
            merged with the perform_sensitivity_analysis keys.

    Returns:
        Path (as str) of the written .md file.
    """
    analysis = dict(analysis_results)
    if "sensitivity_analysis" not in analysis or "suggestions" not in analysis:
        analysis.update(perform_sensitivity_analysis(project, analysis))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _draw_break_even_chart(project, analysis, chart_path)

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(_build_markdown(project, analysis, chart_path.name), encoding="utf-8")
    return str(md_path)
