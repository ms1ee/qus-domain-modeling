"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    analyze_costs_and_profits,
    get_cost_structure,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..analysis.time_series import DAY_LABELS, build_weekly_profile  # noqa: E402
from ..core.project_models import PARAMETER_ORDER, Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
KEY_FACTOR_RANK_LIMIT = 5


def _num(value: float) -> str:
    """Plain numeric formatting (no thousands separator) with two decimals."""
    return f"{float(value):.2f}"


def _pct(value: float) -> str:
    return f"{float(value) * 100:.2f}%"


def _payback_text(value: float) -> str:
    if not math.isfinite(value):
        return "Never (no payback under current assumptions)"
    return f"{_num(value)} months"


def _break_even_text(value: float) -> str:
    return _num(value) if math.isfinite(value) else "Not reachable"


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
    ax.axvline(predicted, linestyle="--", color="gray", label=f"Forecast ({predicted:.2f}/day)")
    if math.isfinite(break_even):
        ax.scatter(
            [break_even],
            [break_even * days * price],
            color="red",
            zorder=5,
            label=f"Break-even ({break_even:.2f}/day)",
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
    profile = analysis.get("weekly_profile") or build_weekly_profile(analysis["predicted_daily_orders"])
    bulk_multiplier = float(analysis.get("bulk_purchase_multiplier", 1.0))
    subsidy_applied = bool(analysis.get("delivery_subsidy_applied", False))
    ingredient_effective = float(analysis.get("ingredient_cost_ratio_effective", structure["ingredient_cost_ratio_effective"]))
    platform_effective = float(analysis.get("platform_fee_rate_effective", structure["platform_fee_rate_effective"]))
    forecast = analysis["predicted_daily_orders"]
    break_even = analysis["break_even_daily_orders"]
    ranking = analysis["sensitivity_analysis"]
    rank_of = {name: index + 1 for index, (name, _) in enumerate(ranking)}
    impact_of = {name: value for name, value in ranking}

    sections.append(f"# Feasibility Analysis Report: {project.name}\n")

    sections.append("## 1. Summary\n")
    sections.append(
        f"The average daily order volume is {_num(forecast)} and the customer unit price is "
        f"{_num(analysis['avg_item_price'])}. The gross profit margin is "
        f"{_pct(analysis['gross_profit_margin'])}, the net profit is "
        f"{_num(analysis['net_profit'])} per month, and the payback period is "
        f"{_payback_text(analysis['payback_period_months'])}. The break-even analysis gives "
        f"{_break_even_text(break_even)} break-even daily orders. The sensitivity rankings are "
        "shown below by degree of impact, and the key factors affecting profitability are listed "
        "in input order. Recommendations on operational optimization are listed at the end."
    )
    sections.append("")

    sections.append("## 2. Project Overview\n")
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

    sections.append("\n## 3. Key Performance Indicators\n")
    sections.append(_table(
        ["Indicator", "Value"],
        [
            ["Average daily order volume", _num(forecast)],
            ["Customer unit price", _num(analysis["avg_item_price"])],
            ["Monthly revenue", _num(analysis["monthly_revenue"])],
            ["Gross profit margin", _pct(analysis["gross_profit_margin"])],
            ["Net profit (monthly)", _num(analysis["net_profit"])],
            ["Payback period", _payback_text(analysis["payback_period_months"])],
        ],
    ))

    sections.append("\n## 4. Order Volume Fluctuation Profile\n")
    sections.append(
        "The order volume fluctuation curves for the weekday, weekend and holiday periods are "
        "generated with an STL-style time series decomposition."
    )
    sections.append("")
    sections.append(_table(
        ["Period", "Average daily orders"],
        [
            ["Weekday", _num(profile["weekday"])],
            ["Weekend", _num(profile["weekend"])],
            ["Holiday", _num(profile["holiday"])],
        ],
    ))
    sections.append("")
    sections.append(_table(
        ["Day", "Daily orders"],
        [[day, _num(profile["daily_curve"][day])] for day in DAY_LABELS],
    ))
    sections.append(
        f"\nDecomposition method: {profile.get('decomposition_method', 'STL-style')}; "
        f"holiday multiplier: {_num(profile.get('holiday_multiplier', 1.0))}."
    )

    sections.append("\n## 5. Cost Structure (Monthly)\n")
    cost_rows: List[List[str]] = []
    for key, amount in analysis["variable_cost_breakdown"].items():
        cost_rows.append([key.replace("_", " ").capitalize(), "Variable", _num(amount)])
    for key, amount in analysis["fixed_cost_breakdown"].items():
        cost_rows.append([key.replace("_", " ").capitalize(), "Fixed", _num(amount)])
    sections.append(_table(["Cost item", "Type", "Monthly amount"], cost_rows))

    sections.append("\n### Tiered Cost Structure\n")
    sections.append(
        "The tiered cost structure includes ingredient discounts for bulk purchasing and "
        "delivery subsidies once order thresholds are reached."
    )
    sections.append("")
    sections.append(_table(
        ["Tier", "Status"],
        [
            ["Bulk purchasing (ingredient discount)",
             f"Applied (multiplier {_num(bulk_multiplier)})" if bulk_multiplier < 1.0 else "Not reached"],
            ["Delivery subsidy (platform fee discount)",
             "Applied" if subsidy_applied else "Not reached"],
            ["Effective ingredient cost ratio", _pct(ingredient_effective)],
            ["Effective platform fee rate", _pct(platform_effective)],
        ],
    ))

    sections.append("\n## 6. Break-even Analysis\n")
    if math.isfinite(break_even) and forecast > 0:
        safety_text = f"{(forecast - break_even) / forecast * 100:.2f}%"
    else:
        safety_text = "N/A"
    sections.append(_table(
        ["Metric", "Value"],
        [
            ["Break-even daily orders", _break_even_text(break_even)],
            ["Break-even monthly revenue", _break_even_text(analysis["break_even_monthly_revenue"])],
            ["Forecast daily orders", _num(forecast)],
            ["Margin of safety", safety_text],
            ["Contribution margin ratio", _pct(analysis["contribution_margin_ratio"])],
            ["Contribution per order", _num(analysis["contribution_per_order"])],
        ],
    ))

    sections.append("\n## 7. Sensitivity Rankings and Key Factors Affecting Profitability\n")
    sections.append(
        "Factors are listed in the fixed input order. The rank column gives the degree of impact "
        "on monthly net profit; rank 1 has the largest impact."
    )
    sections.append("")
    ordered_names = [name for name in PARAMETER_ORDER if name in impact_of]
    sections.append(_table(
        ["Factor", "Rank", "Net profit impact (+10% change)", "Key factor"],
        [
            [
                name,
                rank_of[name],
                _num(impact_of[name]),
                "Yes" if rank_of[name] <= KEY_FACTOR_RANK_LIMIT else "No",
            ]
            for name in ordered_names
        ],
    ))

    sections.append("\n## 8. Recommendations\n")
    for suggestion in analysis["suggestions"]:
        sections.append(f"- {suggestion}")
    sections.append("")
    return "\n".join(sections)


def _complete_analysis(project: Project, analysis_results: dict) -> dict:
    """Fill any analysis fields missing from the caller's dict with freshly computed values."""
    base = analyze_costs_and_profits(project, predict_daily_orders(project))
    merged = dict(base)
    merged.update(dict(analysis_results))
    if "sensitivity_analysis" not in merged or "suggestions" not in merged:
        merged.update(perform_sensitivity_analysis(project, merged))
    return merged


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the Markdown feasibility report and the break-even chart; return the .md path."""
    merged = _complete_analysis(project, analysis_results)
    structure = get_cost_structure(project, merged)
    _draw_break_even_chart(project, structure)
    report_text = _build_markdown(project, merged, structure)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(report_text, encoding="utf-8")
    return str(md_path)
