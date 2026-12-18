"""Markdown feasibility report and chart generation."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import List, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..analysis.cost_analyzer import BREAK_EVEN_UNREACHABLE, MAX_PAYBACK_MONTHS  # noqa: E402
from ..core.project_models import Project  # noqa: E402

# src/store_forecasting_tool/cli/report_generator.py -> parents[3] is the task root
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    return f"{float(value):,.2f}"


def _pct(value: float) -> str:
    return f"{float(value):.2%}"


def _payback_text(months: float) -> str:
    if months >= MAX_PAYBACK_MONTHS:
        return f"Not recovered within {MAX_PAYBACK_MONTHS:.0f} months"
    return f"{months:.1f} months"


def _table(headers: List[str], rows: List[List[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def render_break_even_chart(project: Project, analysis_results: dict) -> Path:
    """Draw revenue vs. total cost against daily order volume and save the PNG."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"

    days = float(analysis_results.get("days_per_month", 30))
    price = float(analysis_results.get("avg_item_price", project.avg_item_price))
    variable_ratio = float(analysis_results.get("variable_cost_ratio", 0.0))
    fixed = float(analysis_results.get("total_monthly_fixed_cost", 0.0))
    daily = float(analysis_results.get("predicted_daily_orders", 0.0))
    break_even = float(analysis_results.get("break_even_daily_orders", BREAK_EVEN_UNREACHABLE))
    reachable = break_even < BREAK_EVEN_UNREACHABLE

    x_max = max(daily * 2.0, 10.0)
    if reachable:
        x_max = max(x_max, break_even * 1.5)
    xs = np.linspace(0.0, x_max, 120)
    revenue = xs * days * price
    cost = fixed + xs * days * price * variable_ratio

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, cost, label="Monthly total cost", color="tab:red")
    if reachable:
        ax.axvline(break_even, linestyle="--", color="gray",
                   label=f"Break-even: {break_even:.1f} orders/day")
        ax.scatter([break_even], [break_even * days * price], color="black", zorder=5)
    ax.axvline(daily, linestyle=":", color="green", label=f"Predicted: {daily:.1f} orders/day")
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def render_sensitivity_chart(project: Project, analysis_results: dict) -> Optional[Path]:
    """Draw a horizontal bar chart of the sensitivity ranking; None if unavailable."""
    ranking = analysis_results.get("sensitivity_analysis")
    if not ranking:
        return None
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_sensitivity_chart.png"

    labels = [str(item[0]) for item in ranking][::-1]
    values = [float(item[1]) for item in ranking][::-1]
    colors = ["tab:green" if v >= 0 else "tab:red" for v in values]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(labels, values, color=colors)
    ax.axvline(0, color="black", linewidth=0.8)
    ax.set_xlabel("Profit elasticity (net profit % change per 1% factor change)")
    ax.set_title(f"Sensitivity ranking: {project.name}")
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a Markdown feasibility report and return the path of the .md file."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = render_break_even_chart(project, analysis_results)
    sensitivity_path = render_sensitivity_chart(project, analysis_results)

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    results = analysis_results
    lines: List[str] = []

    lines.append(f"# Feasibility Report: {project.name}")
    lines.append("")
    lines.append(f"_Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}_")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines.extend(_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Coordinates (lon, lat)", f"{project.longitude:.6f}, {project.latitude:.6f}"],
        ],
    ))
    lines.append("")

    lines.append("## 2. Input Parameters")
    lines.append("")
    lines.extend(_table(
        ["Parameter", "Value"],
        [
            ["List item price", _money(project.avg_item_price)],
            ["Daily passing customers", f"{project.daily_customers:,.0f}"],
            ["Baseline order conversion rate", _pct(project.conversion_rate)],
            ["Ingredient cost ratio", _pct(project.ingredient_cost_ratio)],
            ["Packaging cost ratio", _pct(project.packaging_cost_ratio)],
            ["Monthly rent", _money(project.monthly_rent)],
            ["Monthly labor cost", _money(project.monthly_labor_cost)],
            ["Monthly marketing cost", _money(project.monthly_marketing_cost)],
            ["Delivery commission rate", _pct(project.commission_rate)],
            ["Platform fee rate", _pct(project.platform_fee_rate)],
            ["Initial investment", _money(project.initial_investment)],
        ],
    ))
    lines.append("")
    lines.append("**Category proportions**")
    lines.append("")
    lines.extend(_table(
        ["Category", "Ratio"],
        [[name, _pct(ratio)] for name, ratio in project.categories.items()],
    ))
    lines.append("")

    lines.append("## 3. Key Performance Indicators")
    lines.append("")
    lines.extend(_table(
        ["Indicator", "Value"],
        [
            ["Average daily orders", f"{results.get('predicted_daily_orders', 0.0):.1f}"],
            ["Customer unit price (after subsidy)", _money(results.get("avg_item_price", 0.0))],
            ["Gross profit margin", _pct(results.get("gross_profit_margin", 0.0))],
            ["Monthly revenue", _money(results.get("monthly_revenue", 0.0))],
            ["Monthly net profit", _money(results.get("net_profit", 0.0))],
            ["Net profit margin", _pct(results.get("net_margin", 0.0))],
            ["Payback period", _payback_text(results.get("payback_period_months", MAX_PAYBACK_MONTHS))],
            ["Payback status", str(results.get("payback_status", "n/a"))],
        ],
    ))
    lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    breakdown = results.get("cost_breakdown", {}) or {}
    revenue = float(results.get("monthly_revenue", 0.0))
    cost_rows = []
    for key, value in breakdown.items():
        share = value / revenue if revenue > 0 else 0.0
        kind = "Fixed" if key in ("rent", "labor", "marketing", "depreciation") else "Variable"
        cost_rows.append([key.replace("_", " ").title(), kind, _money(value), _pct(share)])
    if cost_rows:
        lines.extend(_table(["Cost item", "Type", "Monthly amount", "Share of revenue"], cost_rows))
    else:
        lines.append("_No cost breakdown available._")
    lines.append("")
    lines.append(f"- Unit contribution per order: {_money(results.get('unit_contribution', 0.0))}")
    lines.append(f"- Contribution margin ratio: {_pct(results.get('contribution_margin_ratio', 0.0))}")
    lines.append("")

    category_contribution = results.get("category_contribution", {}) or {}
    if category_contribution:
        lines.append("**Category contribution**")
        lines.append("")
        lines.extend(_table(
            ["Category", "Ratio", "Unit price", "Unit contribution", "Monthly contribution"],
            [
                [name, _pct(item["ratio"]), _money(item["unit_price"]),
                 _money(item["unit_contribution"]), _money(item["monthly_contribution"])]
                for name, item in category_contribution.items()
            ],
        ))
        lines.append("")

    lines.append("## 5. Break-even Analysis")
    lines.append("")
    break_even = float(results.get("break_even_daily_orders", BREAK_EVEN_UNREACHABLE))
    if break_even >= BREAK_EVEN_UNREACHABLE:
        lines.append("Break-even is not reachable with the current unit contribution.")
    else:
        lines.append(f"- Break-even daily orders: {break_even:.1f}")
        lines.append(f"- Predicted daily orders: {results.get('predicted_daily_orders', 0.0):.1f}")
        lines.append(f"- Safety margin above break-even: {_pct(results.get('safety_margin_ratio', 0.0))}")
    lines.append(f"- Total monthly fixed cost (incl. depreciation): {_money(results.get('total_monthly_fixed_cost', 0.0))}")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_path.name})")
    lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    ranking = results.get("sensitivity_analysis")
    if ranking:
        lines.extend(_table(
            ["Rank", "Factor", "Profit elasticity"],
            [[str(i + 1), str(name), f"{float(value):+.4f}"] for i, (name, value) in enumerate(ranking)],
        ))
        lines.append("")
        if sensitivity_path is not None:
            lines.append(f"![Sensitivity chart]({sensitivity_path.name})")
            lines.append("")
    else:
        lines.append("_Sensitivity analysis was not run._")
        lines.append("")

    lines.append("## 7. Improvement Suggestions")
    lines.append("")
    suggestions = results.get("suggestions") or []
    if suggestions:
        for index, text in enumerate(suggestions, start=1):
            lines.append(f"{index}. {text}")
    else:
        lines.append("_No suggestions available._")
    lines.append("")

    md_path.write_text("\n".join(lines), encoding="utf-8")
    return str(md_path)
