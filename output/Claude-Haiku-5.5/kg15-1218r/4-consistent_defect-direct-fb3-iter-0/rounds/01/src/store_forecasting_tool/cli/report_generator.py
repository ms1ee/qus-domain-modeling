"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..analysis.cost_analyzer import get_cost_structure, perform_sensitivity_analysis  # noqa: E402
from ..analysis.time_series import DAY_LABELS, build_weekly_profile  # noqa: E402
from ..core.project_models import PARAMETER_ORDER, Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
KEY_FACTOR_RANK_LIMIT = 5


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _payback_text(value: float) -> str:
    if not math.isfinite(value):
        return "Never (no payback under current assumptions)"
    return f"{value:.1f} months"


def _break_even_text(value: float) -> str:
    return f"{value:,.2f}" if math.isfinite(value) else "Not reachable"


def _table(headers: List[str], rows: List[List[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _draw_break_even_chart(project: Project, structure: Dict[str, object]) -> Path:
    days = float(structure["operating_days"])
    price = float(structure["unit_price"])
    variable_ratio = float(structure["variable_cost_ratio"])
    fixed = float(structure["fixed_costs"])
    predicted = float(structure["daily_orders"])
    break_even = float(structure["break_even_daily_orders"])

    candidates = [predicted * 2.0, 10.0]
    if math.isfinite(break_even):
        candidates.append(break_even * 1.5)
    upper = max(candidates)

    xs = np.linspace(0.0, upper, 100)
    revenue = xs * days * price
    total_cost = fixed + revenue * variable_ratio

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue")
    ax.plot(xs, total_cost, label="Total cost")
    ax.axvline(predicted, linestyle="--", color="gray", label=f"Forecast ({predicted:.1f}/day)")
    if math.isfinite(break_even):
        ax.scatter(
            [break_even],
            [break_even * days * price],
            color="red",
            zorder=5,
            label=f"Break-even ({break_even:.1f}/day)",
        )
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _build_markdown(project: Project, analysis: dict, structure: dict) -> str:
    sections: List[str] = []
    sections.append(f"# Feasibility Analysis Report: {project.name}\n")

    sections.append("## 1. Project Overview\n")
    sections.append(_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region / area", project.area],
            ["Business district type", project.business_circle_type],
            ["Longitude", f"{project.longitude:.6f}"],
            ["Latitude", f"{project.latitude:.6f}"],
            ["Category mix", ", ".join(f"{k}: {v:.0%}" for k, v in project.categories.items())],
        ],
    ))

    sections.append("\n## 2. Key Performance Indicators\n")
    sections.append(_table(
        ["Indicator", "Value"],
        [
            ["Average daily orders", f"{analysis['predicted_daily_orders']:.1f}"],
            ["Customer unit price (after subsidy)", _money(analysis["avg_item_price"])],
            ["Monthly revenue", _money(analysis["monthly_revenue"])],
            ["Gross profit margin", _pct(analysis["gross_profit_margin"])],
            ["Monthly net profit", _money(analysis["net_profit"])],
            ["Payback period", _payback_text(analysis["payback_period_months"])],
        ],
    ))

    sections.append("\n## 3. Order Volume Fluctuation Profile\n")
    profile = analysis.get("weekly_profile") or build_weekly_profile(analysis["predicted_daily_orders"])
    sections.append(_table(
        ["Period", "Average daily orders"],
        [
            ["Weekday", f"{profile['weekday']:.1f}"],
            ["Weekend", f"{profile['weekend']:.1f}"],
            ["Holiday", f"{profile['holiday']:.1f}"],
        ],
    ))
    sections.append("")
    sections.append(_table(
        ["Day", "Daily orders"],
        [[day, f"{profile['daily_curve'][day]:.1f}"] for day in DAY_LABELS],
    ))
    sections.append(
        f"\nDecomposition method: {profile.get('decomposition_method', 'STL-style')}; "
        f"holiday multiplier: {profile.get('holiday_multiplier', 1.0):.2f}."
    )

    sections.append("\n## 4. Cost Structure (Monthly)\n")
    cost_rows: List[List[str]] = []
    for key, amount in analysis["variable_cost_breakdown"].items():
        cost_rows.append([key.replace("_", " ").capitalize(), "Variable", _money(amount)])
    for key, amount in analysis["fixed_cost_breakdown"].items():
        cost_rows.append([key.replace("_", " ").capitalize(), "Fixed", _money(amount)])
    sections.append(_table(["Cost item", "Type", "Monthly amount"], cost_rows))

    sections.append("\n### Tiered Cost Structure\n")
    bulk_multiplier = float(analysis.get("bulk_purchase_multiplier", 1.0))
    subsidy_applied = bool(analysis.get("delivery_subsidy_applied", False))
    sections.append(_table(
        ["Tier", "Status"],
        [
            ["Bulk purchasing (ingredient discount)",
             "Applied (multiplier " + f"{bulk_multiplier:.2f})" if bulk_multiplier < 1.0 else "Not reached"],
            ["Delivery subsidy (platform fee discount)",
             "Applied" if subsidy_applied else "Not reached"],
            ["Effective ingredient cost ratio",
             _pct(float(analysis.get("ingredient_cost_ratio_effective", structure["ingredient_cost_ratio_effective"])))],
            ["Effective platform fee rate",
             _pct(float(analysis.get("platform_fee_rate_effective", structure["platform_fee_rate_effective"])))],
        ],
    ))

    sections.append("\n## 5. Break-even Analysis\n")
    forecast = analysis["predicted_daily_orders"]
    break_even = analysis["break_even_daily_orders"]
    if math.isfinite(break_even) and forecast > 0:
        safety = (forecast - break_even) / forecast
        safety_text = f"{safety:.2%}"
    else:
        safety_text = "N/A"
    sections.append(_table(
        ["Metric", "Value"],
        [
            ["Break-even daily orders", _break_even_text(break_even)],
            ["Break-even monthly revenue", _break_even_text(analysis["break_even_monthly_revenue"])],
            ["Forecast daily orders", f"{forecast:.2f}"],
            ["Margin of safety", safety_text],
            ["Contribution margin ratio", _pct(analysis["contribution_margin_ratio"])],
            ["Contribution per order", _money(analysis["contribution_per_order"])],
        ],
    ))

    sections.append("\n## 6. Sensitivity Ranking\n")
    ranking = analysis["sensitivity_analysis"]
    rank_of = {name: index + 1 for index, (name, _) in enumerate(ranking)}
    impact_of = {name: value for name, value in ranking}
    sections.append(_table(
        ["Rank", "Factor", "Net profit impact (+10% change)"],
        [[rank_of[name], name, _money(value)] for name, value in ranking],
    ))

    sections.append("\n## 7. Key Profitability Factors (in input order)\n")
    key_names = {name for name, _ in ranking[:KEY_FACTOR_RANK_LIMIT]}
    key_rows = [
        [name, rank_of[name], _money(impact_of[name])]
        for name in PARAMETER_ORDER
        if name in key_names
    ]
    sections.append(_table(["Factor", "Rank", "Net profit impact (+10% change)"], key_rows))

    sections.append("\n## 8. Recommendations\n")
    for suggestion in analysis["suggestions"]:
        sections.append(f"- {suggestion}")
    sections.append("")
    return "\n".join(sections)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the Markdown feasibility report and the break-even chart; return the .md path."""
    merged = dict(analysis_results)
    if "sensitivity_analysis" not in merged or "suggestions" not in merged:
        merged.update(perform_sensitivity_analysis(project, analysis_results))

    structure = get_cost_structure(project, merged)
    _draw_break_even_chart(project, structure)
    report_text = _build_markdown(project, merged, structure)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(report_text, encoding="utf-8")
    return str(md_path)
