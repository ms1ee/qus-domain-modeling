"""Feasibility report generation: Markdown report (text and tables only) and break-even chart."""
from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    PARAMETER_ORDER,
    TARGET_PAYBACK_MONTHS,
    perform_sensitivity_analysis,
    run_full_analysis,
)

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

VARIABLE_ITEMS = ("ingredient", "packaging", "commission", "platform_fee")
SCENARIO_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _months(value: float) -> str:
    if not math.isfinite(value):
        return "Never (no positive net profit)"
    return f"{value:.1f}"


def _orders(value: float) -> str:
    return "n/a" if not math.isfinite(value) else f"{value:.1f}"


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def _save_break_even_chart(project, results: dict, path: Path) -> Path:
    price = float(results["avg_item_price"])
    vcpo = float(results["variable_cost_per_order"])
    fixed = float(results["monthly_fixed_costs"])
    daily = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    upper = max(daily * 2.0, break_even * 1.5 if math.isfinite(break_even) else 0.0, 10.0)
    steps = 100
    xs = [upper * i / steps for i in range(steps + 1)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + x * DAYS_PER_MONTH * vcpo for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, cost, label="Monthly total cost", color="tab:orange")

    for factor in SCENARIO_FACTORS:
        scenario_orders = daily * factor
        ax.scatter(
            [scenario_orders],
            [scenario_orders * DAYS_PER_MONTH * price],
            color="gray",
            s=18,
            zorder=4,
        )

    if math.isfinite(break_even):
        be_revenue = break_even * DAYS_PER_MONTH * price
        ax.axvline(break_even, linestyle="--", color="red", alpha=0.6)
        ax.scatter([break_even], [be_revenue], color="red", zorder=5,
                   label=f"Break-even ({break_even:.1f} orders/day)")

    ax.scatter([daily], [daily * DAYS_PER_MONTH * price], color="green", zorder=5,
               label=f"Predicted volume ({daily:.1f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _build_markdown(project, results: dict, chart_path: Path) -> str:
    lines: List[str] = []
    add = lines.append
    price = float(results["avg_item_price"])
    revenue = float(results["monthly_revenue"])

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"- Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}")
    add("")

    add("## 1. Store Profile")
    add("")
    profile_rows = [
        ("City", project.city),
        ("Region", project.area),
        ("Business district type", project.business_circle_type),
        ("Longitude", f"{project.longitude:.6f}"),
        ("Latitude", f"{project.latitude:.6f}"),
        ("Average item price (list)", _money(project.avg_item_price)),
        ("Daily passing customers", f"{project.daily_customers:,.0f}"),
        ("In-store conversion rate", _pct(project.conversion_rate)),
        ("Initial investment", _money(project.initial_investment)),
        ("Platform subsidy rate", _pct(project.subsidy_rate)),
        ("Price elasticity coefficient", f"{project.price_elasticity:.2f}"),
        ("Category influence factor", f"{project.category_influence_factor:.2f}"),
    ]
    lines.extend(_table(("Item", "Value"), profile_rows))
    add("")
    add("### Category composition")
    add("")
    lines.extend(_table(("Category", "Proportion"),
                        [(name, _pct(ratio)) for name, ratio in project.categories.items()]))
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    kpi_rows = [
        ("Average daily order volume", f"{results['predicted_daily_orders']:.1f}"),
        ("Customer unit price", _money(price)),
        ("Gross profit margin", _pct(results["gross_profit_margin"])),
        ("Monthly net profit", _money(results["net_profit"])),
        ("Payback period (months)", _months(results["payback_period_months"])),
    ]
    lines.extend(_table(("Indicator", "Value"), kpi_rows))
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    forecast_rows = [
        ("Exposure rate", _pct(results["exposure_rate"])),
        ("Category match factor", f"{results['category_match_factor']:.3f}"),
        ("In-store conversion rate", _pct(results["in_store_conversion_rate"])),
        ("Order conversion rate", _pct(results["order_conversion_rate"])),
    ]
    lines.extend(_table(("Stage", "Value"), forecast_rows))
    add("")
    add("### Time period fluctuation")
    add("")
    factors = results.get("fluctuation_factors", {})
    volumes = results.get("time_period_volumes", {})
    period_rows = [
        (period.capitalize(), f"{factors.get(period, 1.0):.3f}", f"{volumes.get(period, 0.0):.1f}")
        for period in ("weekday", "weekend", "holiday")
    ]
    lines.extend(_table(("Period", "Fluctuation factor", "Average daily orders"), period_rows))
    add("")

    add("## 4. Cost Structure")
    add("")
    breakdown = results["cost_breakdown"]
    cost_rows = []
    for item, amount in breakdown.items():
        cost_type = "Variable" if item in VARIABLE_ITEMS else "Fixed"
        share = amount / revenue if revenue > 0 else 0.0
        cost_rows.append((item.replace("_", " ").capitalize(), cost_type, _money(amount), _pct(share)))
    cost_rows.append(("Total variable costs", "Variable", _money(results["monthly_variable_costs"]),
                      _pct(results["monthly_variable_costs"] / revenue if revenue > 0 else 0.0)))
    cost_rows.append(("Total fixed costs", "Fixed", _money(results["monthly_fixed_costs"]),
                      _pct(results["monthly_fixed_costs"] / revenue if revenue > 0 else 0.0)))
    lines.extend(_table(("Cost item", "Type", "Monthly amount", "Share of revenue"), cost_rows))
    add("")
    add(f"- Ingredient tier discount applied: {_pct(results.get('ingredient_discount', 0.0))}")
    add(f"- Platform fee (delivery subsidy) discount applied: {_pct(results.get('platform_fee_discount', 0.0))}")
    add("")

    add("## 5. Break-even Analysis")
    add("")
    be_rows = [
        ("Unit contribution per order", _money(results["unit_contribution"])),
        ("Variable cost per order", _money(results["variable_cost_per_order"])),
        ("Monthly fixed costs", _money(results["monthly_fixed_costs"])),
        ("Break-even daily orders", _orders(results["break_even_daily_orders"])),
        ("Break-even monthly revenue", "n/a" if not math.isfinite(results["break_even_revenue"])
         else _money(results["break_even_revenue"])),
    ]
    lines.extend(_table(("Metric", "Value"), be_rows))
    add("")
    add("### Order volume scenarios")
    add("")
    fixed = float(results["monthly_fixed_costs"])
    vcpo = float(results["variable_cost_per_order"])
    daily = float(results["predicted_daily_orders"])
    scenario_rows = []
    for factor in SCENARIO_FACTORS:
        orders = daily * factor
        monthly_orders = orders * DAYS_PER_MONTH
        rev = monthly_orders * price
        var = monthly_orders * vcpo
        net = rev - var - fixed
        scenario_rows.append((
            f"{factor * 100:.0f}% of forecast",
            f"{orders:.1f}",
            _money(rev),
            _money(var + fixed),
            _money(net),
        ))
    lines.extend(_table(
        ("Scenario", "Daily orders", "Monthly revenue", "Monthly total cost", "Monthly net profit"),
        scenario_rows,
    ))
    add("")
    add(f"- Break-even chart saved to: {chart_path}")
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    ranking = results.get("sensitivity_analysis", [])
    rank_rows = [(str(i + 1), name, _money(impact)) for i, (name, impact) in enumerate(ranking)]
    lines.extend(_table(("Rank", "Parameter", "Impact on monthly net profit (+/-10% change)"), rank_rows))
    add("")

    add("## 7. Key Profitability Factors")
    add("")
    key_factors = results.get("key_factors", [])
    order_index = {name: i for i, name in enumerate(PARAMETER_ORDER)}
    for name, impact in sorted(key_factors, key=lambda item: order_index.get(item[0], len(order_index))):
        add(f"- {name}: impact {_money(impact)} per month (parameter entry order {order_index.get(name, -1) + 1})")
    add("")

    add("## 8. Improvement Suggestions")
    add("")
    for i, suggestion in enumerate(results.get("suggestions", []), start=1):
        add(f"{i}. {suggestion}")
    add("")

    add("## 9. Conclusion")
    add("")
    if results["net_profit"] > 0 and results["payback_period_months"] <= TARGET_PAYBACK_MONTHS:
        verdict = "The store is feasible: it is profitable and pays back within the target period."
    elif results["net_profit"] > 0:
        verdict = "The store is profitable but the payback period exceeds the target; review investment and costs."
    else:
        verdict = "The store is not feasible under current assumptions: monthly net profit is not positive."
    add(verdict)
    add("")
    return "\n".join(lines)


def generate_md_report(project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and the break-even chart; return the report path."""
    results = run_full_analysis(project)
    results.update(analysis_results or {})
    if "sensitivity_analysis" not in results or "suggestions" not in results or "key_factors" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _save_break_even_chart(project, results, chart_path)

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    content = _build_markdown(project, results, chart_path)
    md_path.write_text(content, encoding="utf-8")
    return str(md_path)
