"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    break_even_daily_orders,
    contribution_margin_analysis,
    monthly_financials,
    perform_sensitivity_analysis,
    scenario_profit_curve,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import PARAMETER_ORDER, Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _months(value: float) -> str:
    if math.isinf(value):
        return "Never pays back"
    return f"{value:.1f} months"


def _md_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(lines)


def _save_break_even_chart(project: Project, results: dict, break_even: float) -> Path:
    orders = float(results["predicted_daily_orders"])
    max_orders = max(2.0 * orders, 100.0)
    if math.isfinite(break_even):
        max_orders = max(max_orders, 1.5 * break_even)
    curve = scenario_profit_curve(project, max_orders)
    xs = [p[0] for p in curve]
    ys = [p[1] for p in curve]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, ys, color="#1f77b4", label="Monthly net profit")
    ax.axhline(0, color="gray", linewidth=1)
    ax.axvline(orders, color="green", linestyle="--", label=f"Predicted orders ({orders:.0f}/day)")
    if math.isfinite(break_even):
        ax.scatter([break_even], [0], color="red", zorder=5,
                   label=f"Break-even ({break_even:.0f}/day)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a Markdown feasibility report (text and tables only).

    Returns the path of the written .md file. The break-even chart is written
    separately to EVALUATION_DIR / f"{project.name}_break_even_chart.png".
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)
    orders = float(results["predicted_daily_orders"])
    break_even = results.get("break_even_daily_orders")
    if break_even is None:
        break_even = break_even_daily_orders(project)
    break_even = float(break_even)
    fin = monthly_financials(project, orders)
    contribution = contribution_margin_analysis(project)

    chart_path = _save_break_even_chart(project, results, break_even)

    lines: list[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines.append(_md_table(
        ["Item", "Value"],
        [
            ["Store name", project.name],
            ["City", project.city],
            ["Region / area", project.area],
            ["Business circle type", project.business_circle_type],
            ["Longitude", f"{project.longitude:.6f}"],
            ["Latitude", f"{project.latitude:.6f}"],
            ["Average item price", _money(project.avg_item_price)],
            ["Platform subsidy rate", _pct(project.platform_subsidy_rate)],
            ["Price elasticity", f"{project.price_elasticity:.2f}"],
            ["Category influence factor", f"{project.category_influence_factor:.2f}"],
        ],
    ))
    lines.append("")
    if project.categories:
        lines.append("### Category composition")
        lines.append("")
        lines.append(_md_table(
            ["Category", "Share"],
            [[name, _pct(share)] for name, share in project.categories.items()],
        ))
        lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append(_md_table(
        ["KPI", "Value"],
        [
            ["Average daily orders", f"{orders:.1f}"],
            ["Customer unit price (after subsidy)", _money(results["customer_unit_price"])],
            ["Gross profit margin", _pct(results["gross_profit_margin"])],
            ["Monthly net profit", _money(results["net_profit"])],
            ["Daily net profit", _money(results["daily_net_profit"])],
            ["Payback period", _months(float(results["payback_period_months"]))],
        ],
    ))
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    lines.append(_md_table(
        ["Period", "Average daily orders"],
        [
            ["Weekday", f"{prediction['period_orders']['weekday']:.1f}"],
            ["Weekend", f"{prediction['period_orders']['weekend']:.1f}"],
            ["Holiday", f"{prediction['period_orders']['holiday']:.1f}"],
        ],
    ))
    lines.append("")
    lines.append(_md_table(
        ["Day", "Forecast orders"],
        [[day, f"{value:.1f}"] for day, value in prediction["weekly_order_profile"].items()],
    ))
    lines.append("")
    lines.append(_md_table(
        ["Forecast step", "Value"],
        [
            ["Exposure (daily)", f"{prediction['exposure']:.1f}"],
            ["Category match score", f"{prediction['category_match']:.3f}"],
            ["In-store conversion rate", _pct(prediction["in_store_conversion"])],
            ["Subsidy demand multiplier", f"{prediction['subsidy_demand_multiplier']:.3f}"],
            ["Order conversion rate", _pct(prediction["order_conversion"])],
        ],
    ))
    lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    lines.append(_md_table(
        ["Cost item", "Monthly amount", "Type"],
        [
            ["Ingredients", _money(fin["ingredient_cost"]), "Variable"],
            ["Packaging", _money(fin["packaging_cost"]), "Variable"],
            ["Platform commission", _money(fin["commission_cost"]), "Variable"],
            ["Platform service fee", _money(fin["platform_fee"]), "Variable"],
            ["Rent", _money(project.monthly_rent), "Fixed"],
            ["Core labor", _money(project.monthly_labor_cost), "Fixed"],
            ["Marketing", _money(project.monthly_marketing_cost), "Fixed"],
            ["Equipment depreciation", _money(fin["depreciation"]), "Fixed"],
        ],
    ))
    lines.append("")
    lines.append(f"Ingredient bulk discount applied: {_pct(fin['ingredient_discount'])}; "
                 f"effective platform fee rate: {_pct(fin['platform_fee_rate_effective'])}.")
    lines.append("")
    lines.append(_md_table(
        ["Contribution metric", "Value"],
        [
            ["Blended unit contribution", _money(contribution["blended_unit_contribution"])],
            ["Contribution margin ratio", _pct(contribution["contribution_margin_ratio"])],
        ],
    ))
    lines.append("")
    if contribution["categories"]:
        lines.append(_md_table(
            ["Category", "Share", "Unit contribution", "Weighted contribution"],
            [
                [
                    row["category"],
                    _pct(row["share"]),
                    _money(row["unit_contribution"]),
                    _money(row["weighted_contribution"]),
                ]
                for row in contribution["categories"]
            ],
        ))
        lines.append("")

    lines.append("## 5. Break-even Analysis")
    lines.append("")
    be_text = f"{break_even:.1f}" if math.isfinite(break_even) else "Not reachable"
    if math.isfinite(break_even) and orders > 0:
        margin = (orders - break_even) / orders
        safety = f"{margin * 100:.1f}%"
    else:
        safety = "N/A"
    lines.append(_md_table(
        ["Break-even metric", "Value"],
        [
            ["Break-even average daily orders", be_text],
            ["Predicted average daily orders", f"{orders:.1f}"],
            ["Safety margin (orders above break-even)", safety],
            ["Contribution per order", _money(results.get("contribution_per_order", 0.0))],
            ["Monthly fixed costs", _money(results.get("monthly_fixed_costs", fin["fixed_costs"]))],
        ],
    ))
    lines.append("")
    scenario_rows = []
    for factor in (0.5, 0.75, 1.0, 1.25, 1.5):
        scenario_orders = orders * factor
        net = monthly_financials(project, scenario_orders)["monthly_net_profit"]
        scenario_rows.append([f"{factor * 100:.0f}%", f"{scenario_orders:.1f}", _money(net)])
    lines.append(_md_table(["Volume scenario", "Daily orders", "Monthly net profit"], scenario_rows))
    lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    impacts = results.get("sensitivity_analysis", [])
    lines.append(_md_table(
        ["Rank", "Factor", "Impact on monthly net profit (+10% change)"],
        [[str(i), name, _money(value)] for i, (name, value) in enumerate(impacts, start=1)],
    ))
    lines.append("")

    lines.append("## 7. Key Factors Affecting Profitability (input order)")
    lines.append("")
    top = impacts[:5]
    rank_lookup = {name: i for i, (name, _) in enumerate(impacts, start=1)}
    impact_lookup = {name: value for name, value in impacts}
    ordered = sorted(
        top,
        key=lambda item: PARAMETER_ORDER.index(item[0]) if item[0] in PARAMETER_ORDER else len(PARAMETER_ORDER),
    )
    lines.append(_md_table(
        ["Parameter", "Sensitivity rank", "Impact"],
        [[name, str(rank_lookup[name]), _money(impact_lookup[name])] for name, _ in ordered],
    ))
    lines.append("")

    lines.append("## 8. Improvement Suggestions")
    lines.append("")
    for i, suggestion in enumerate(results.get("suggestions", []), start=1):
        lines.append(f"{i}. {suggestion}")
    lines.append("")
    lines.append(f"_Break-even chart saved to: {chart_path.name}_")
    lines.append("")

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
