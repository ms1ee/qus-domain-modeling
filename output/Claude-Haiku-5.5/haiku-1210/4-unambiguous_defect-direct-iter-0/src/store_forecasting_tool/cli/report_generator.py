"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import DAYS_PER_MONTH, Project  # noqa: E402

# <task root>/evaluation  (parents[0]=cli, [1]=store_forecasting_tool, [2]=src, [3]=task root)
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

FACTOR_LABELS = {
    "avg_item_price": "Average item price",
    "daily_customers": "Daily passing customers",
    "conversion_rate": "In-store conversion rate",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
    "commission_rate": "Commission rate",
    "platform_fee_rate": "Platform fee rate",
    "initial_investment": "Initial investment",
    "platform_subsidy_rate": "Platform subsidy rate",
    "category_influence_factor": "Category influence factor",
}


def _safe_name(name: str) -> str:
    cleaned = re.sub(r"[^\w.\-]+", "_", str(name).strip())
    return cleaned.strip("_") or "project"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value:.2%}"


def _payback_text(months: float) -> str:
    if months < 0:
        return "Not paid back within the modelled horizon"
    return f"{months:.1f} months"


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _draw_break_even_chart(project: Project, results: Dict) -> Path:
    """Draw monthly revenue vs. total cost across daily order volumes and save as PNG."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{_safe_name(project.name)}_break_even_chart.png"

    orders = float(results.get("predicted_daily_orders", 0.0))
    price = float(results.get("avg_item_price", project.avg_item_price))
    variable = float(results.get("variable_cost_per_order", 0.0))
    fixed = float(results.get("monthly_fixed_costs", 0.0))
    break_even = float(results.get("break_even_daily_orders", -1.0))

    upper = max(orders * 2.0, break_even * 1.5 if break_even > 0 else 0.0, 10.0)
    xs = [upper * i / 60.0 for i in range(61)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + x * DAYS_PER_MONTH * variable for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, color="tab:blue", label="Monthly revenue")
    ax.plot(xs, cost, color="tab:orange", label="Monthly total cost")
    if break_even > 0:
        ax.axvline(break_even, color="red", linestyle="--",
                   label=f"Break-even: {break_even:.1f} orders/day")
        ax.scatter([break_even], [break_even * DAYS_PER_MONTH * price], color="red", zorder=5)
    for factor, label in ((0.5, "50% volume"), (1.0, "Forecast volume"), (1.5, "150% volume")):
        scenario = orders * factor
        if scenario > 0:
            ax.axvline(scenario, color="grey", linestyle=":", alpha=0.6)
            ax.annotate(label, xy=(scenario, 0), xytext=(scenario, 0),
                        fontsize=8, color="grey", rotation=90, va="bottom")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="upper left")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def generate_md_report(project: Project, analysis_results: Dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart.

    Args:
        project: the evaluated project.
        analysis_results: dict from analyze_costs_and_profits, optionally merged with
            the perform_sensitivity_analysis keys.

    Returns:
        Path (as string) of the written .md file.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    chart_path = _draw_break_even_chart(project, results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{_safe_name(project.name)}_feasibility_report.md"

    r = results
    lines: List[str] = [
        f"# Feasibility Report: {project.name}",
        "",
        f"Generated: {datetime.now():%Y-%m-%d %H:%M}",
        "",
        "## 1. Project Overview",
        "",
    ]
    lines += _md_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Coordinates (lon, lat)", f"{project.longitude:.4f}, {project.latitude:.4f}"],
            ["Initial investment", _money(project.initial_investment)],
            ["Platform subsidy rate", _pct(project.platform_subsidy_rate)],
            ["Price elasticity", f"{project.price_elasticity:.2f}"],
            ["Category influence factor", f"{project.category_influence_factor:.2f}"],
        ],
    )
    lines += ["", "### Category composition", ""]
    lines += _md_table(
        ["Category", "Share"],
        [[name, _pct(share)] for name, share in project.normalized_categories().items()],
    )

    lines += ["", "## 2. Key Performance Indicators", ""]
    lines += _md_table(
        ["KPI", "Value"],
        [
            ["Average daily orders", f"{r['predicted_daily_orders']:.1f}"],
            ["Customer unit price (after subsidy)", _money(r["avg_item_price"])],
            ["Gross profit margin", _pct(r["gross_profit_margin"])],
            ["Monthly revenue", _money(r["monthly_revenue"])],
            ["Monthly net profit", _money(r["net_profit"])],
            ["Annual net profit", _money(r["annual_net_profit"])],
            ["Payback period", _payback_text(r["payback_period_months"])],
        ],
    )

    lines += ["", "## 3. Cost Structure", ""]
    lines += _md_table(
        ["Cost item", "Value"],
        [
            ["Variable cost per order", _money(r["variable_cost_per_order"])],
            ["Contribution per order", _money(r["contribution_per_order"])],
            ["Contribution margin rate", _pct(r["contribution_margin_rate"])],
            ["Monthly fixed costs (incl. depreciation)", _money(r["monthly_fixed_costs"])],
            ["Monthly depreciation", _money(r["monthly_depreciation"])],
            ["Monthly variable costs", _money(r["monthly_variable_costs"])],
            ["Monthly total costs", _money(r["monthly_total_costs"])],
            ["Ingredient discount (tier)", _pct(r["ingredient_discount"])],
            ["Platform fee reduction (tier)", _pct(r["delivery_fee_reduction"])],
            ["Rent-to-revenue ratio", _pct(r["rent_to_revenue_ratio"])],
        ],
    )
    lines += ["", "### Category contribution", ""]
    lines += _md_table(
        ["Category", "Share", "Unit contribution", "Monthly contribution"],
        [
            [name, _pct(c["share"]), _money(c["unit_contribution"]), _money(c["monthly_contribution"])]
            for name, c in r["category_contribution"].items()
        ],
    )

    lines += ["", "## 4. Break-even Analysis", ""]
    be = r["break_even_daily_orders"]
    be_text = f"{be:.1f} orders/day" if be >= 0 else "Not achievable (non-positive contribution)"
    margin = r["safety_margin"]
    margin_text = _pct(margin) if margin >= 0 else "n/a"
    lines += _md_table(
        ["Metric", "Value"],
        [
            ["Break-even daily orders", be_text],
            ["Forecast daily orders", f"{r['predicted_daily_orders']:.1f}"],
            ["Safety margin", margin_text],
        ],
    )
    lines += ["", f"![Break-even chart]({chart_path.name})", ""]

    lines += ["", "## 5. Sensitivity Ranking (+10% change in each factor)", ""]
    ranking = r.get("sensitivity_analysis", [])
    lines += _md_table(
        ["Rank", "Factor", "Change in monthly net profit", "Direction"],
        [
            [i + 1, FACTOR_LABELS.get(name, name), f"{change:+,.2f}",
             "Profit increases" if change > 0 else ("Profit decreases" if change < 0 else "No effect")]
            for i, (name, change) in enumerate(ranking)
        ],
    )
    lines += ["", "### Key factors affecting profitability", ""]
    for name, change in ranking[:5]:
        lines.append(f"- {FACTOR_LABELS.get(name, name)}: {change:+,.2f} per +10% change")

    lines += ["", "## 6. Suggestions", ""]
    for i, tip in enumerate(r.get("suggestions", []), start=1):
        lines.append(f"{i}. {tip}")

    lines += ["", "## 7. Feasibility Conclusion", ""]
    if r["net_profit"] > 0 and 0 <= r["payback_period_months"] <= 24:
        conclusion = "The project is financially feasible: it is profitable and pays back within 24 months."
    elif r["net_profit"] > 0:
        conclusion = "The project is profitable but the payback period is long; review investment and costs."
    else:
        conclusion = "The project is not feasible under current assumptions: monthly net profit is negative."
    lines.append(conclusion)
    lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
