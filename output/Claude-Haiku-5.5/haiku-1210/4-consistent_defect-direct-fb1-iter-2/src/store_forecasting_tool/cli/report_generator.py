"""Markdown feasibility reports and break-even charts."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    COST_CLASSIFICATION,
    DAYS_PER_MONTH,
    FACTOR_FIELDS,
    NEVER_SENTINEL,
    SENSITIVITY_FACTORS,
    _category_contribution,
    compute_financials,
    perform_sensitivity_analysis,
)
from ..core.paths import TASK_ROOT  # noqa: E402
from ..core.project_models import PROJECT_FIELD_ORDER, Project  # noqa: E402

EVALUATION_DIR = TASK_ROOT / "evaluation"
EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

KEY_FACTOR_COUNT = 4
SCENARIO_LEVELS = (0.70, 0.85, 1.00, 1.15, 1.30)


def format_payback(months: float) -> str:
    if months >= NEVER_SENTINEL:
        return "Not recovered within model horizon"
    return f"{months:,.1f} months"


def format_break_even(orders: float) -> str:
    if orders >= NEVER_SENTINEL:
        return "Not reachable (contribution per order is not positive)"
    return f"{orders:,.1f} orders/day"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _customer_price(r: Dict[str, Any]) -> float:
    return float(r.get("customer_unit_price", r["avg_item_price"]))


def _complete_results(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Fill in detail fields missing from a minimal analyze_costs_and_profits dict.

    Values already present are kept as given; missing ones are derived from the
    project and the forecast so that the report and chart can always be built.
    """
    results = dict(analysis_results)
    results.setdefault("avg_item_price", round(float(project.avg_item_price), 2))
    orders = float(results["predicted_daily_orders"])
    price = _customer_price(results)
    results.setdefault("customer_unit_price", round(price, 2))
    fin = compute_financials(project, orders, price)
    for key, value in fin.items():
        results.setdefault(key, value)
    results.setdefault("category_contribution", _category_contribution(
        project, orders, float(fin["contribution_per_order"])))
    results.setdefault("cost_classification", dict(COST_CLASSIFICATION))
    return results


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    def cell(value: Any) -> str:
        return str(value).replace("|", "\\|").replace("\n", " ")

    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(cell(c) for c in row) + " |")
    return "\n".join(lines)


def select_key_factors(ranked: Sequence[Sequence[Any]], count: int = KEY_FACTOR_COUNT) -> List[tuple]:
    """Top factors by impact, returned in the fixed parameter entry order.

    Each item is (factor label, parameter field name, swing).
    """
    top = list(ranked[: max(count, 3)])
    order = {name: PROJECT_FIELD_ORDER.index(FACTOR_FIELDS[name]) for name, _ in SENSITIVITY_FACTORS}
    items = [(name, FACTOR_FIELDS[name], swing) for name, swing in top]
    return sorted(items, key=lambda item: order[item[0]])


def _save_break_even_chart(project: Project, r: Dict[str, Any]) -> Path:
    base = float(r["predicted_daily_orders"])
    price = _customer_price(r)
    break_even = float(r["break_even_daily_orders"])
    be_for_scale = break_even if break_even < NEVER_SENTINEL else 0.0
    upper = max(base * 1.6, be_for_scale * 1.3, 10.0)

    steps = 60
    xs = [upper * i / steps for i in range(steps + 1)]
    revenue = []
    cost = []
    for x in xs:
        fin = compute_financials(project, x, price)
        revenue.append(fin["monthly_revenue"])
        cost.append(fin["monthly_total_cost"])

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, color="tab:blue", label="Monthly revenue")
    ax.plot(xs, cost, color="tab:red", label="Monthly total cost")
    if break_even < NEVER_SENTINEL:
        ax.axvline(break_even, color="gray", linestyle="--",
                   label=f"Break-even ({break_even:,.0f} orders/day)")
    scenario_x = [base * s for s in SCENARIO_LEVELS]
    scenario_y = [compute_financials(project, x, price)["monthly_revenue"] for x in scenario_x]
    ax.scatter(scenario_x, scenario_y, color="tab:green", zorder=3,
               label="Scenarios (70%-130% of forecast)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return chart_path


def _build_markdown(project: Project, r: Dict[str, Any]) -> str:
    orders = float(r["predicted_daily_orders"])
    price = _customer_price(r)
    break_even = float(r["break_even_daily_orders"])
    parts: List[str] = []
    add = parts.append

    add(f"# Store Feasibility Report: {project.name}\n")
    add("Generated by the Satellite Store Business Planning and Forecasting System. "
        "Monetary values are per month unless stated otherwise.\n")

    add("## 1. Store Profile\n")
    add(_md_table(["Item", "Value"], [
        ["City", project.city],
        ["Area (region)", project.area],
        ["Business circle type", project.business_circle_type],
        ["Longitude", f"{project.longitude:.6f}"],
        ["Latitude", f"{project.latitude:.6f}"],
        ["Category composition", ", ".join(f"{k} {float(v):.0%}" for k, v in project.categories.items())],
    ]) + "\n")

    add("## 2. Key Performance Indicators\n")
    add(_md_table(["Indicator", "Value"], [
        ["Average daily orders", f"{orders:,.1f}"],
        ["Customer unit price (after subsidy)", f"{price:,.2f}"],
        ["Monthly revenue", _money(r["monthly_revenue"])],
        ["Gross profit margin", f"{float(r['gross_profit_margin']):.1%}"],
        ["Monthly net profit", _money(r["net_profit"])],
        ["Payback period", format_payback(float(r["payback_period_months"]))],
        ["Break-even daily orders", format_break_even(break_even)],
    ]) + "\n")

    add("## 3. Cost Structure\n")
    cost_rows: List[List[Any]] = []
    for label, amount in r["fixed_cost_breakdown"].items():
        cost_rows.append([label, COST_CLASSIFICATION.get(label, "fixed"), _money(amount), "-"])
    for label, per_order in r["variable_cost_breakdown"].items():
        cost_rows.append([
            label,
            COST_CLASSIFICATION.get(label, "variable"),
            _money(per_order * orders * DAYS_PER_MONTH),
            _money(per_order),
        ])
    cost_rows.append(["Total monthly cost", "-", _money(r["monthly_total_cost"]), "-"])
    add(_md_table(["Cost item", "Classification", "Monthly amount", "Per order"], cost_rows) + "\n")
    add(f"Applied volume tiers: {', '.join(r.get('applied_tiers', [])) or 'none'}.\n")

    add("## 4. Break-even Analysis\n")
    safety = (orders - break_even) / orders if orders > 0 and break_even < NEVER_SENTINEL else None
    add(_md_table(["Metric", "Value"], [
        ["Predicted daily orders", f"{orders:,.1f}"],
        ["Break-even daily orders", format_break_even(break_even)],
        ["Safety margin above break-even", f"{safety:.1%}" if safety is not None else "n/a"],
        ["Contribution per order", _money(r["contribution_per_order"])],
        ["Fixed monthly costs", _money(r["monthly_fixed_costs"])],
        ["Variable cost per order", _money(r["variable_cost_per_order"])],
    ]) + "\n")
    scenario_rows = []
    for level in SCENARIO_LEVELS:
        fin = compute_financials(project, orders * level, price)
        scenario_rows.append([
            f"{level:.0%}",
            f"{orders * level:,.1f}",
            _money(fin["monthly_revenue"]),
            _money(fin["monthly_total_cost"]),
            _money(fin["net_profit"]),
        ])
    add("Volume scenarios:\n")
    add(_md_table(["Scenario", "Daily orders", "Monthly revenue", "Monthly total cost", "Monthly net profit"],
                  scenario_rows) + "\n")

    add("## 5. Sensitivity Ranking\n")
    ranked = r["sensitivity_analysis"]
    add("Net profit swing when each factor moves +/-10% (ranked by impact):\n")
    add(_md_table(["Rank", "Factor", "Net profit swing"],
                  [[i, name, _money(swing)] for i, (name, swing) in enumerate(ranked, 1)]) + "\n")

    add("## 6. Key Profitability Factors (parameter entry order)\n")
    key_factors = select_key_factors(ranked)
    add(_md_table(["Entry order", "Parameter", "Factor", "Net profit swing"], [
        [PROJECT_FIELD_ORDER.index(field) + 1, field, name, _money(swing)]
        for name, field, swing in key_factors
    ]) + "\n")

    add("## 7. Category Contribution\n")
    cat_rows = [
        [name, f"{info['share']:.1%}", f"{info['daily_orders']:,.1f}",
         _money(info["unit_contribution"]), _money(info["monthly_contribution"])]
        for name, info in r["category_contribution"].items()
    ]
    add(_md_table(["Category", "Share", "Daily orders", "Unit contribution", "Monthly contribution"],
                  cat_rows) + "\n")

    add("## 8. Operational Suggestions\n")
    for i, text in enumerate(r["suggestions"], 1):
        add(f"{i}. {text}")
    add("")

    add("## 9. Model Assumptions\n")
    add("- Average daily orders follow exposure (daily customers x location factor), in-store "
        "conversion (category match) and order conversion (price elasticity under platform subsidy).")
    add("- Depreciation spreads the initial investment over 36 months.")
    add(f"- A month is modelled as {DAYS_PER_MONTH} trading days.")
    add("- Payback and break-even values of 9999 indicate the target is not reachable under the model.")
    add("")
    return "\n".join(parts)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the Markdown feasibility report and break-even chart; return the report path."""
    results = _complete_results(project, analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))
    _save_break_even_chart(project, results)
    markdown = _build_markdown(project, results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
