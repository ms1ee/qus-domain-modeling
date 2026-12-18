"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    build_economics,
    calculate_payback_months,
    category_contribution_analysis,
    compute_break_even,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.paths import EVALUATION_DIR  # noqa: E402
from ..core.project_models import Project, SENSITIVITY_PARAMETERS  # noqa: E402
from ..core.validation import BENCHMARKS  # noqa: E402

__all__ = ["EVALUATION_DIR", "generate_md_report", "save_break_even_chart"]

COST_ITEM_LABELS = {
    "Core personnel labor": "Core personnel salaries",
    "Promotion expense": "Promotional expenses",
}


def _safe_file_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "_", name).strip() or "project"


def _cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |",
             "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(_cell(c) for c in row) + " |")
    return "\n".join(lines)


def _plain(value: float) -> str:
    """Plain numeric text without thousands separators (two decimals)."""
    return f"{float(value):.2f}"


def save_break_even_chart(project: Project, break_even: Dict[str, Any]) -> str:
    """Draw the break-even chart into EVALUATION_DIR and return its path."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{_safe_file_name(project.name)}_break_even_chart.png"

    volumes = break_even["volume_grid"]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(volumes, break_even["revenue_curve"], label="Monthly revenue")
    ax.plot(volumes, break_even["cost_curve"], label="Monthly total cost")
    if break_even["reachable"]:
        be_volume = break_even["breakeven_daily_orders"]
        be_revenue = break_even["breakeven_monthly_revenue"]
        ax.axvline(be_volume, linestyle="--", color="gray", label="Break-even daily orders")
        ax.scatter([be_volume], [be_revenue], color="red", zorder=5, label="Break-even point")
    ax.axvline(break_even["current_daily_orders"], linestyle=":", color="green",
               label="Forecast daily orders")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return str(path)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report in Markdown and return the file path.

    analysis_results may come from analyze_costs_and_profits, optionally merged
    with the output of perform_sensitivity_analysis.
    """
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    daily = float(results["predicted_daily_orders"])
    price = float(results["avg_item_price"])
    eco = build_economics(project, daily, price)
    be = compute_break_even(project, daily, price)
    prediction = predict_daily_orders(project)
    payback = results.get("payback_period_months")
    if payback is None:
        payback = calculate_payback_months(project.initial_investment, eco["monthly_net_profit"])
    payback = float(payback)
    gross_margin = float(results.get("gross_profit_margin", eco["gross_profit_margin"]))
    net_profit = float(results.get("net_profit", eco["monthly_net_profit"]))

    save_break_even_chart(project, be)

    pairs = [(str(n), float(v)) for n, v in results["sensitivity_analysis"]]
    impact_of = dict(pairs)
    # Ranking by degree of impact (names are not repeated here; see the entry-order list).
    ranked = sorted(pairs, key=lambda p: p[1], reverse=True)
    rank_of = {name: i + 1 for i, (name, _) in enumerate(ranked)}
    entry_index = {name: i + 1 for i, name in enumerate(SENSITIVITY_PARAMETERS)}

    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append("This report is a text-and-table feasibility analysis of a satellite store. "
                 "It covers the forecast of order volume, the fixed and variable cost "
                 "structure, the break-even analysis, the sensitivity ranking and the "
                 "improvement suggestions.")
    lines.append("")

    lines.append("## 1. Project Overview")
    lines.append("")
    lines.append(_table(["Item", "Value"], [
        ("Store name", project.name),
        ("City", project.city or "-"),
        ("Area (region)", project.area or "-"),
        ("Business district type", project.business_circle_type or "-"),
        ("Longitude", f"{project.longitude:.6f}"),
        ("Latitude", f"{project.latitude:.6f}"),
        ("Initial investment (CNY)", _plain(project.initial_investment)),
    ]))
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("The key performance indicators are average daily order volume, customer unit "
                 "price, gross profit margin, net profit and payback period.")
    lines.append("")
    lines.append(_table(["KPI", "Value", "Industry benchmark"], [
        ("Average daily order volume", _plain(daily), "-"),
        ("Customer unit price (CNY)", _plain(price), "-"),
        ("Gross profit margin (%)", _plain(gross_margin),
         f"{BENCHMARKS['gross_profit_margin'].industryValue:g}%"),
        ("Net profit (monthly, CNY)", _plain(net_profit), "> 0"),
        ("Payback period (months)", _plain(payback),
         f"{BENCHMARKS['payback_period'].industryValue:g}"),
    ]))
    lines.append("")
    if payback < 0:
        lines.append("A payback period of -1.00 means the store never pays back at the "
                     "current volume.")
        lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    lines.append("The forecast follows the conversion chain: exposure (location factor) -> "
                 "in-store conversion (category match) -> order conversion (price sensitivity "
                 "under the platform subsidy rate and price elasticity coefficient). A time "
                 "series decomposition (STL) generates the order volume fluctuation curves for "
                 "weekday, weekend and holiday periods.")
    lines.append("")
    lines.append(_table(["Forecast parameter", "Value"], [
        ("Exposure base factor (location)", _plain(prediction['exposure_base_factor'])),
        ("Exposure customers per day", _plain(prediction['exposure_customers'])),
        ("Category influence factor", _plain(prediction['category_influence_factor'])),
        ("In-store conversion rate", f"{prediction['in_store_conversion_rate']:.4f}"),
        ("Order conversion rate", f"{prediction['order_conversion_rate']:.4f}"),
        ("Platform subsidy rate", f"{prediction['subsidy_rate']:.2%}"),
        ("Price elasticity coefficient", _plain(prediction['price_elasticity_coefficient'])),
        ("Predicted average daily orders", _plain(prediction['predicted_daily_orders'])),
    ]))
    lines.append("")
    lines.append("Order volume fluctuation curves (STL decomposition) by time period:")
    lines.append("")
    curve_rows = []
    for period in ("weekday", "weekend", "holiday"):
        curve = prediction["order_volume_curves"][period]
        trend = curve["trend"]
        seasonal = curve["seasonal"]
        residual = curve["residual"]
        curve_rows.append((
            period.capitalize(),
            _plain(sum(trend) / len(trend)),
            _plain(max(seasonal) - min(seasonal)),
            _plain(max(abs(r) for r in residual)),
        ))
    lines.append(_table(["Period type", "Mean trend (orders/day)",
                         "Seasonal range (orders)", "Max residual (orders)"], curve_rows))
    lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    lines.append("Costs are split into fixed costs and variable costs. Fixed costs include rent, "
                 "core personnel salaries, promotional expenses and equipment depreciation. "
                 "Variable costs include ingredients, packaging, sales commission and platform "
                 "commission.")
    lines.append("")
    revenue = eco["monthly_revenue"]
    cost_rows = []
    for item in eco["cost_breakdown"]:
        share = item["amount"] / revenue * 100.0 if revenue > 0 else 0.0
        label = COST_ITEM_LABELS.get(item["item"], item["item"])
        cost_rows.append((label, item["cost_type"].capitalize(),
                          _plain(item["amount"]), _plain(share)))
    cost_rows.append(("Monthly revenue", "-", _plain(revenue), "100.00"))
    lines.append(_table(["Cost item", "Type", "Monthly amount (CNY)", "Share of revenue (%)"], cost_rows))
    lines.append("")
    lines.append(f"Tiered cost structure: ingredient discounts for bulk purchasing applied: "
                 f"{eco['ingredient_discount']:.2f}. Delivery subsidies for reaching order "
                 f"thresholds applied on platform fees: {eco['delivery_discount']:.2f}.")
    lines.append("")

    lines.append("## 5. Break-even Analysis")
    lines.append("")
    lines.append("The break-even analysis gives the break-even order volume and revenue under "
                 "pessimistic, base and optimistic order volume scenarios. Figures are given "
                 "as numbers only.")
    lines.append("")
    reachable = be["reachable"]
    lines.append(_table(["Metric", "Value"], [
        ("Fixed costs per month (CNY)", _plain(be['monthly_fixed_costs'])),
        ("Contribution per order (CNY)", _plain(be['contribution_per_order'])),
        ("Variable cost ratio", f"{be['variable_cost_ratio']:.4f}"),
        ("Break-even daily orders", _plain(be['breakeven_daily_orders']) if reachable else "Not reachable"),
        ("Break-even monthly orders", _plain(be['breakeven_monthly_orders']) if reachable else "Not reachable"),
        ("Break-even daily revenue (CNY)", _plain(be['breakeven_daily_revenue']) if reachable else "Not reachable"),
        ("Break-even monthly revenue (CNY)", _plain(be['breakeven_monthly_revenue']) if reachable else "Not reachable"),
        ("Margin of safety (%)", _plain(be['margin_of_safety_pct'])),
    ]))
    lines.append("")
    lines.append("Scenario analysis:")
    lines.append("")
    lines.append(_table(["Scenario", "Daily orders", "Monthly revenue (CNY)",
                         "Monthly total cost (CNY)", "Net profit (monthly, CNY)"],
                        [(s["scenario"], _plain(s['daily_orders']), _plain(s['monthly_revenue']),
                          _plain(s['monthly_total_cost']), _plain(s['monthly_net_profit']))
                         for s in be["scenarios"]]))
    lines.append("")

    lines.append("## 6. Sensitivity Ranking (by degree of impact)")
    lines.append("")
    lines.append("The sensitivity rankings order the parameters by their degree of impact. Each "
                 "parameter is increased by 10% and the resulting relative change in net profit "
                 "is measured. Each row refers to the parameter by its entry order, which is "
                 "named in section 7.")
    lines.append("")
    lines.append(_table(["Rank", "Entry order", "Degree of impact (%)", "Degree of impact (ratio)"],
                        [(i + 1, entry_index.get(name, "-"), _plain(value * 100.0), f"{value:.4f}")
                         for i, (name, value) in enumerate(ranked)]))
    lines.append("")

    lines.append("## 7. Key Factors Affecting Profitability (in entry order)")
    lines.append("")
    lines.append("At least three key factors affecting profitability are listed below in the "
                 "fixed order in which the parameters are entered, together with their "
                 "sensitivity rank.")
    lines.append("")
    entry_rows = []
    for order, name in enumerate(SENSITIVITY_PARAMETERS, start=1):
        if name in impact_of:
            entry_rows.append((order, name, rank_of[name], _plain(impact_of[name] * 100.0),
                               f"{impact_of[name]:.4f}"))
    lines.append(_table(["Entry order", "Parameter", "Sensitivity rank",
                         "Degree of impact (%)", "Degree of impact (ratio)"], entry_rows))
    lines.append("")

    lines.append("## 8. Category Contribution")
    lines.append("")
    lines.append("The unit contribution of each category reflects the profitability and cost "
                 "efficiency of its product mix.")
    lines.append("")
    cat_rows = category_contribution_analysis(project, daily, price)
    if cat_rows:
        lines.append(_table(["Category", "Proportion", "Influence factor",
                             "Unit contribution (CNY)", "Weighted contribution (CNY)"],
                            [(r["category"], f"{r['proportion']:.2%}", _plain(r['influence_factor']),
                              _plain(r['unit_contribution']), _plain(r['weighted_contribution']))
                             for r in cat_rows]))
    else:
        lines.append("No category composition available.")
    lines.append("")

    lines.append("## 9. Improvement Suggestions")
    lines.append("")
    lines.append("The following key areas for operational optimization are suggested from the "
                 "data-driven analysis:")
    lines.append("")
    for i, text in enumerate(results["suggestions"], start=1):
        lines.append(f"{i}. {text}")
    lines.append("")

    content = "\n".join(lines) + "\n"
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{_safe_file_name(project.name)}_feasibility_report.md"
    md_path.write_text(content, encoding="utf-8")
    return str(md_path)
