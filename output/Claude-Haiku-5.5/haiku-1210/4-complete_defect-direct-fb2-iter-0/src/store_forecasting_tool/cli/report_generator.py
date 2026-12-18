"""Markdown feasibility report generation with a break-even chart."""
from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import build_break_even_curve, perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validation import format_validation, validate_project  # noqa: E402

# <task root>/evaluation  (sibling of src/)
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

_VARIABLE_ITEMS = {"ingredient", "packaging", "commission", "platform_fee"}


def _fmt_payback(value: float) -> str:
    return "Never at current volume" if math.isinf(value) else f"{value:.1f} months"


def _fmt_break_even(value: float) -> str:
    return "Not reachable (non-positive contribution)" if math.isinf(value) else f"{value:.1f} orders/day"


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _draw_break_even_chart(project: Project, analysis: Dict[str, Any], path: Path) -> None:
    curve = build_break_even_curve(project, analysis)
    xs = curve["daily_orders"]
    fig, ax = plt.subplots(figsize=(9, 6))

    colours = {"-10% price": "tab:blue", "base price": "tab:orange", "+10% price": "tab:purple"}
    for label, data in curve["scenarios"].items():
        ax.plot(xs, data["revenue"], color=colours.get(label), label=f"Revenue ({label})")
    ax.plot(xs, curve["scenarios"]["base price"]["cost"], "k--", label="Total cost")

    for label, point in curve["break_even_points"].items():
        if point is not None:
            ax.plot(point[0], point[1], "o", color=colours.get(label), markersize=7,
                    label=f"Break-even {label}: {point[0]:.1f}/day")

    be = analysis.get("break_even_daily_orders", float("inf"))
    if math.isfinite(be):
        ax.axvline(be, color="red", linestyle=":", linewidth=1, label=f"Base break-even ({be:.1f}/day)")
    predicted = analysis["predicted_daily_orders"]
    ax.axvline(predicted, color="green", linestyle="-.", linewidth=1,
               label=f"Predicted orders ({predicted:.1f}/day)")

    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _build_markdown(project: Project, analysis: Dict[str, Any], chart_name: str,
                    validation: Dict[str, List[str]]) -> str:
    lines: List[str] = [
        f"# Store Feasibility Report: {project.name}",
        "",
        f"_Generated on {datetime.now():%Y-%m-%d %H:%M}_",
        "",
        "## 1. Store Profile",
        "",
    ]
    lines += _md_table(
        ["Item", "Value"],
        [
            ("City", project.city),
            ("Region", project.area),
            ("Business district type", project.business_circle_type),
            ("Coordinates (lon, lat)", f"{project.longitude:.5f}, {project.latitude:.5f}"),
            ("Menu average item price (CNY)", f"{project.avg_item_price:.2f}"),
            ("Customer flow (daily)", f"{project.daily_customers:,.0f}"),
            ("Initial investment (CNY)", f"{project.initial_investment:,.2f}"),
        ],
    )
    lines += ["", "### Category composition", ""]
    cat_rows = [(k, f"{v:.1%}") for k, v in project.categories.items()] or [("-", "-")]
    lines += _md_table(["Category", "Proportion"], cat_rows)

    lines += ["", "## 2. Key Performance Indicators", ""]
    lines += _md_table(
        ["Indicator", "Value"],
        [
            ("Average daily orders", f"{analysis['predicted_daily_orders']:.1f}"),
            ("Customer unit price (CNY, after subsidy)", f"{analysis['avg_item_price']:.2f}"),
            ("Platform subsidy rate", f"{analysis['subsidy_rate']:.1%}"),
            ("Gross profit margin", f"{analysis['gross_profit_margin']:.1%}"),
            ("Monthly revenue (CNY)", f"{analysis['monthly_revenue']:,.2f}"),
            ("Monthly net profit (CNY)", f"{analysis['net_profit']:,.2f}"),
            ("Payback period", _fmt_payback(analysis["payback_period_months"])),
        ],
    )

    lines += ["", "## 3. Cost Structure (monthly, CNY)", ""]
    revenue = analysis["monthly_revenue"]
    cost_rows = []
    for item, amount in analysis["cost_breakdown"].items():
        classification = "Variable" if item in _VARIABLE_ITEMS else "Fixed"
        share = amount / revenue if revenue > 0 else 0.0
        cost_rows.append((item.replace("_", " ").title(), classification, f"{amount:,.2f}", f"{share:.1%}"))
    cost_rows.append(("Delivery subsidy income", "Income", f"{analysis['monthly_subsidy_income']:,.2f}",
                      f"{(analysis['monthly_subsidy_income'] / revenue if revenue > 0 else 0.0):.1%}"))
    lines += _md_table(["Cost item", "Type", "Amount", "Share of revenue"], cost_rows)
    lines += [
        "",
        f"- Contribution per order: {analysis['contribution_per_order']:.2f} CNY",
        f"- Monthly contribution: {analysis['monthly_contribution']:,.2f} CNY",
        f"- Monthly fixed cost: {analysis['monthly_fixed_cost']:,.2f} CNY",
        f"- Ingredient tier multiplier: {analysis['ingredient_tier_multiplier']:.2f}",
        f"- Delivery subsidy tier rate: {analysis['delivery_subsidy_rate']:.1%}",
    ]

    fluct = analysis.get("daily_orders_fluctuation")
    if fluct:
        lines += ["", "## 4. Order Volume Fluctuation (STL decomposition)", ""]
        lines += _md_table(
            ["Day type", "Expected daily orders"],
            [("Weekday", f"{fluct['weekday']:.1f}"),
             ("Weekend", f"{fluct['weekend']:.1f}"),
             ("Holiday", f"{fluct['holiday']:.1f}")],
        )
        lines += ["", "Weekly curve (Mon-Sun):", ""]
        lines += _md_table(["Day"] + list(fluct["day_labels"]),
                           [["Orders"] + [f"{v:.1f}" for v in fluct["weekly_curve"]]])

    curve = build_break_even_curve(project, analysis)
    lines += ["", "## 5. Break-even Analysis", ""]
    lines.append(f"- Break-even daily orders (base scenario): {_fmt_break_even(analysis['break_even_daily_orders'])}")
    lines.append(f"- Predicted daily orders: {analysis['predicted_daily_orders']:.1f}")
    lines += ["", "Break-even under price scenarios:", ""]
    be_rows = []
    for label, point in curve["break_even_points"].items():
        be_rows.append((label, "Not reached in plotted range" if point is None else f"{point[0]:.1f} orders/day"))
    lines += _md_table(["Scenario", "Break-even orders"], be_rows)
    lines += ["", f"![Break-even chart]({chart_name})"]

    lines += ["", "## 6. Sensitivity Ranking (net profit change when factor rises 10%)", ""]
    sensitivity = analysis.get("sensitivity_analysis", [])
    lines += _md_table(
        ["Rank", "Factor", "Change in monthly net profit (CNY)"],
        [(i + 1, name, f"{delta:+,.2f}") for i, (name, delta) in enumerate(sensitivity)],
    )

    lines += ["", "## 7. Suggestions", ""]
    for suggestion in analysis.get("suggestions", []):
        lines.append(f"- {suggestion}")

    lines += ["", "## 8. Input Validation Notes", "", "```text", format_validation(validation), "```", ""]
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report (Markdown) and break-even chart to EVALUATION_DIR.

    analysis_results may already contain the sensitivity keys; if not, they are computed.
    Returns the path (string) of the written .md file.
    """
    analysis = dict(analysis_results)
    if "sensitivity_analysis" not in analysis or "suggestions" not in analysis:
        analysis.update(perform_sensitivity_analysis(project, analysis))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _draw_break_even_chart(project, analysis, chart_path)

    validation = validate_project(project)
    markdown = _build_markdown(project, analysis, chart_path.name, validation)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
