"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..config import DAYS_PER_MONTH, EVALUATION_DIR  # noqa: E402
from ..core.benchmarks import BENCHMARKS  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validation import build_benchmark_notes  # noqa: E402


def _is_finite(value: Any) -> bool:
    return isinstance(value, (int, float)) and not math.isinf(value) and not math.isnan(value)


def _money(value: float) -> str:
    if not _is_finite(value):
        return "N/A"
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _payback_text(months: float) -> str:
    return f"{months:.1f} months" if _is_finite(months) else "never pays back"


def _break_even_text(orders: float) -> str:
    return f"{orders:.2f} orders/day" if _is_finite(orders) else "not reachable (unit contribution <= 0)"


def _table(headers: List[str], rows: List[List[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |",
             "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(lines)


def _complete_results(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    if "sensitivity_details" in analysis_results and "suggestions" in analysis_results:
        return dict(analysis_results)
    sensitivity = perform_sensitivity_analysis(project, analysis_results)
    return {**analysis_results, **sensitivity}


def draw_break_even_chart(project: Project, results: Dict[str, Any]) -> Path:
    price = float(results["avg_item_price"])
    fixed = float(results["monthly_fixed_costs"])
    unit_var = float(results["unit_variable_cost"])
    orders = float(results["predicted_daily_orders"])
    be = results["break_even_daily_orders"]

    upper = max(orders * 2.0, 1.0)
    if _is_finite(be):
        upper = max(upper, float(be) * 1.5)
    xs = [upper * i / 99 for i in range(100)]
    revenue = [x * price * DAYS_PER_MONTH for x in xs]
    cost = [fixed + unit_var * x * DAYS_PER_MONTH for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue")
    ax.plot(xs, cost, label="Monthly total cost")
    ax.axvline(orders, linestyle="--", color="gray", label="Predicted daily orders")
    if _is_finite(be):
        ax.scatter([be], [float(be) * price * DAYS_PER_MONTH], color="red", zorder=5, label="Break-even point")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return chart_path


def _build_markdown(project: Project, r: Dict[str, Any], chart_path: Path) -> str:
    sections: List[str] = []
    sections.append(f"# Feasibility Analysis Report: {project.name}")
    sections.append(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    sections.append("## 1. Store Profile\n" + _table(
        ["Item", "Value"],
        [
            ["Store name", project.name],
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Coordinates (latitude, longitude)", f"{project.latitude}, {project.longitude}"],
        ],
    ))

    sections.append("## 2. Key Performance Indicators\n" + _table(
        ["KPI", "Value"],
        [
            ["Average daily order volume", f"{r['predicted_daily_orders']:.2f} orders"],
            ["Customer unit price (after subsidy)", _money(r["avg_item_price"])],
            ["Gross profit margin", _pct(r["gross_profit_margin"])],
            ["Monthly net profit", _money(r["net_profit"])],
            ["Payback period", _payback_text(r["payback_period_months"])],
        ],
    ))

    sections.append("## 3. Order Volume Forecast\n" + _table(
        ["Stage", "Value"],
        [
            ["Exposure rate (location factor)", _pct(r["exposure_rate"])],
            ["Exposed customers per day", f"{r['exposed_customers']:.2f}"],
            ["Category match factor", f"{r['category_match']:.4f}"],
            ["In-store conversion rate", _pct(r["in_store_conversion_rate"])],
            ["Order conversion rate", _pct(r["order_conversion_rate"])],
            ["Platform subsidy rate", _pct(r["subsidy_rate"])],
            ["Price elasticity coefficient", f"{r['price_elasticity']:.2f}"],
            ["Subsidy demand multiplier", f"{r['subsidy_demand_multiplier']:.4f}"],
            ["Category influence factor", f"{r['category_influence_factor']:.2f}"],
        ],
    ))
    curve_rows = []
    for curve in r["volume_curves"]:
        factors = ", ".join(f"{v:.4f}" for v in curve["fluctuation_values"])
        orders = ", ".join(f"{v:.2f}" for v in curve["predicted_orders"])
        curve_rows.append([curve["period_type"], factors, orders])
    sections.append("### Volume fluctuation curves (STL decomposition)\n" + _table(
        ["Period type", "Fluctuation factors", "Predicted orders per day"], curve_rows))

    revenue = r["monthly_revenue"]
    cost_rows = [[i["name"], i["behavior"], i["category"], _money(i["monthly_amount"]),
                  _pct(i["ratio_of_revenue"])] for i in r["cost_structure"]]
    cost_rows.append(["Total monthly cost", "-", "-", _money(r["total_monthly_cost"]),
                      _pct(_safe_div(r["total_monthly_cost"], revenue))])
    sections.append("## 4. Cost Structure (monthly)\n" + _table(
        ["Cost item", "Behavior", "Category", "Monthly amount", "% of revenue"], cost_rows))
    sections.append(
        f"Ingredient bulk-purchase discount applied: {_pct(r['ingredient_discount_rate'])}. "
        f"Delivery subsidy tier applied: {'yes' if r['delivery_subsidy_applied'] else 'no'}."
    )

    sections.append("## 5. Contribution Margin\n" + _table(
        ["Metric", "Value"],
        [
            ["Unit price", _money(r["avg_item_price"])],
            ["Unit variable cost", _money(r["unit_variable_cost"])],
            ["Unit contribution", _money(r["unit_contribution"])],
            ["Contribution margin rate", _pct(r["contribution_margin_rate"])],
        ],
    ))
    cat_rows = [[name, _pct(c["share"]), _money(c["unit_price"]), _money(c["unit_contribution"]),
                 _pct(c["margin_rate"])] for name, c in r["category_contributions"].items()]
    sections.append("### By category\n" + _table(
        ["Category", "Share", "Unit price", "Unit contribution", "Margin rate"], cat_rows))

    safety = 0.0
    if _is_finite(r["break_even_daily_orders"]) and r["predicted_daily_orders"] > 0:
        safety = (r["predicted_daily_orders"] - r["break_even_daily_orders"]) / r["predicted_daily_orders"]
    sections.append("## 6. Break-even Analysis\n" + _table(
        ["Metric", "Value"],
        [
            ["Break-even order volume", _break_even_text(r["break_even_daily_orders"])],
            ["Break-even monthly revenue", _money(r["break_even_monthly_revenue"])],
            ["Monthly fixed costs", _money(r["monthly_fixed_costs"])],
            ["Safety margin vs. forecast", _pct(safety)],
        ],
    ))
    scen_rows = [[f"{s['order_volume']:.2f}", _money(s["revenue"]), _money(s["total_cost"]),
                  _money(s["profit"])] for s in r["break_even_scenarios"]]
    sections.append("### Break-even scenarios\n" + _table(
        ["Daily orders", "Monthly revenue", "Monthly total cost", "Monthly profit"], scen_rows))
    sections.append(f"Break-even chart file: {chart_path}")

    sens_rows = [[d["rank"], d["parameter"], _money(d["impact"]), d["entry_order"]]
                 for d in r["sensitivity_details"]]
    sections.append("## 7. Sensitivity Ranking\n"
                    "Impact = average change in monthly net profit for a ±10% change in the parameter.\n\n"
                    + _table(["Rank", "Parameter", "Impact (monthly net profit)", "Entry order"], sens_rows))

    key_rows = [[d["entry_order"], d["parameter"], _money(d["impact"])] for d in r["key_factors"]]
    sections.append("## 8. Key Factors Affecting Profitability (entry order)\n" + _table(
        ["Entry order", "Parameter", "Impact (monthly net profit)"], key_rows))

    suggestions = "\n".join(f"{i}. {s}" for i, s in enumerate(r["suggestions"], start=1))
    sections.append("## 9. Improvement Suggestions\n" + suggestions)

    bench_lines = "\n".join(f"- {n}" for n in build_benchmark_notes(project))
    sections.append("## 10. Benchmark Comparison\n" + bench_lines)

    return "\n\n".join(sections) + "\n"


def _safe_div(a: float, b: float) -> float:
    return a / b if b else 0.0


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write a Markdown feasibility report and break-even chart; return the report path."""
    results = _complete_results(project, analysis_results)
    chart_path = draw_break_even_chart(project, results)
    markdown = _build_markdown(project, results, chart_path)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
