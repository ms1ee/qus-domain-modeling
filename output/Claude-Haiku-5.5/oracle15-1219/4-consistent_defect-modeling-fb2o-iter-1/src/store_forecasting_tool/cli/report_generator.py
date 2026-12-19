"""Markdown feasibility report and break-even chart generation.

The Markdown report contains only headings, plain text paragraphs and tables.
It contains no list markers and no image or chart references. Break-even
results are given as plain numbers. The break-even chart is written as a
separate PNG file in EVALUATION_DIR; the Markdown report is written first so
that a chart problem can never prevent the report from being produced.
"""
from __future__ import annotations

import math
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import (  # noqa: E402
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    predict_with_parameters,
)
from ..core.project_models import CONSTRUCTOR_FIELDS, Project  # noqa: E402
from ..core.validation import compare_with_benchmarks  # noqa: E402

# parents[0]=cli, [1]=store_forecasting_tool, [2]=src, [3]=task root
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

_REPORT_KEYS = (
    "predicted_daily_orders",
    "avg_item_price",
    "gross_profit_margin",
    "net_profit",
    "payback_period_months",
    "monthly_revenue",
    "monthly_variable_cost",
    "monthly_fixed_cost",
    "unit_variable_cost",
    "unit_contribution",
    "contribution_margin_rate",
    "break_even_order_volume",
    "break_even_revenue",
    "break_even_scenarios",
    "fixed_costs",
    "variable_costs",
    "applied_tiers",
    "category_contributions",
    "subsidy_rate",
    "price_elasticity_coefficient",
    "category_influence",
    "volume_curves",
)


def _safe(name: str) -> str:
    return name.replace("/", "_").replace("\\", "_")


def _num(value: float, digits: int = 2) -> str:
    """Plain numeric text (no thousands separators) so values can be read as numbers."""
    if value is None:
        return "N/A"
    if math.isinf(value):
        return "not reachable"
    return f"{value:.{digits}f}"


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _payback(value: float) -> str:
    if math.isinf(value):
        return "never (no positive net profit)"
    return f"{value:.2f}"


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    lines = [
        "| " + " | ".join(str(h) for h in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _complete_results(project: Project, analysis_results: Dict[str, object]) -> Dict[str, object]:
    """Fill in any missing report fields by recomputing the analysis.

    Values supplied by the caller take precedence over recomputed values.
    """
    results = dict(analysis_results)
    if any(key not in results for key in _REPORT_KEYS):
        prediction = predict_with_parameters(
            project,
            subsidy_rate=float(results.get("subsidy_rate", DEFAULT_SUBSIDY_RATE)),
            price_elasticity=float(
                results.get("price_elasticity_coefficient", DEFAULT_PRICE_ELASTICITY)
            ),
            category_influence=float(
                results.get("category_influence", DEFAULT_CATEGORY_INFLUENCE)
            ),
        )
        full = analyze_costs_and_profits(project, prediction)
        full.update(results)
        results = full
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))
    return results


def write_break_even_chart(project: Project, results: Dict[str, object]) -> Path:
    """Draw revenue and cost lines against daily order volume and save as PNG."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{_safe(project.name)}_break_even_chart.png"
    scenarios = results["break_even_scenarios"]
    volumes = [float(s["order_volume"]) for s in scenarios]
    revenues = [float(s["total_revenue"]) for s in scenarios]
    costs = [float(s["total_cost"]) for s in scenarios]

    fig, ax = plt.subplots(figsize=(8, 5))
    try:
        ax.plot(volumes, revenues, marker="o", label="Total revenue (monthly)")
        ax.plot(volumes, costs, marker="s", label="Total cost (monthly)")
        bep = float(results["break_even_order_volume"])
        if not math.isinf(bep):
            ax.axvline(bep, linestyle="--", color="gray",
                       label=f"Break-even point ({bep:.2f} orders/day)")
        ax.set_xlabel("Average daily orders")
        ax.set_ylabel("Monthly amount (CNY)")
        ax.set_title(f"Break-even analysis: {project.name}")
        ax.legend()
        ax.grid(True, alpha=0.3)
        fig.tight_layout()
        fig.savefig(path, dpi=120)
    finally:
        plt.close(fig)
    return path


def _build_markdown(project: Project, results: Dict[str, object]) -> str:
    out: List[str] = []
    add = out.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}")
    add("")

    add("## 1. Store Profile")
    add("")
    add(_md_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Longitude", f"{project.longitude:.6f}"],
            ["Latitude", f"{project.latitude:.6f}"],
            ["Initial investment (CNY)", _num(project.initial_investment)],
        ],
    ))
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add(_md_table(
        ["KPI", "Value", "Unit"],
        [
            ["Average daily orders", _num(float(results["predicted_daily_orders"]), 2), "orders/day"],
            ["Customer unit price (after subsidy)", _num(float(results["avg_item_price"])), "CNY"],
            ["Gross profit margin", _pct(float(results["gross_profit_margin"])), "%"],
            ["Net profit", _num(float(results["net_profit"])), "CNY/month"],
            ["Payback period", _payback(float(results["payback_period_months"])), "months"],
            ["Monthly revenue", _num(float(results["monthly_revenue"])), "CNY/month"],
            ["Break-even order volume", _num(float(results["break_even_order_volume"]), 2), "orders/day"],
            ["Break-even revenue", _num(float(results["break_even_revenue"])), "CNY/month"],
        ],
    ))
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    add(_md_table(
        ["Step", "Value"],
        [
            ["Daily customer flow", _num(project.daily_customers, 0)],
            ["Exposure rate (location factor)", _pct(float(results.get("exposure_rate", 0.0)))],
            ["Exposed customers", _num(float(results.get("exposed_customers", 0.0)), 2)],
            ["In-store conversion rate (category match)", _pct(float(results.get("in_store_conversion_rate", 0.0)))],
            ["In-store visitors", _num(float(results.get("in_store_visitors", 0.0)), 2)],
            ["Order conversion rate (price sensitivity)", _pct(float(results.get("order_conversion_rate", 0.0)))],
            ["Average daily orders", _num(float(results["predicted_daily_orders"]), 2)],
        ],
    ))
    add("")
    add(f"Platform subsidy rate: {_pct(float(results['subsidy_rate']))}. "
        f"Price elasticity coefficient: {float(results['price_elasticity_coefficient']):.2f}. "
        f"Category influence factor: {float(results['category_influence']):.2f}.")
    add("")
    curves = results.get("volume_curves", {}) or {}
    if curves:
        add("### Volume fluctuation curves (STL decomposition)")
        add("")
        rows = []
        for key in ("weekday", "weekend", "holiday"):
            c = curves.get(key)
            if not c:
                continue
            rows.append([
                key,
                _num(float(c["trendComponent"]), 2),
                _num(float(c["seasonalComponent"]), 2),
                _num(float(c["residualComponent"]), 2),
                _num(float(c["expectedOrders"]), 2),
            ])
        add(_md_table(["Period type", "Trend", "Seasonal", "Residual", "Expected orders"], rows))
        add("")

    add("## 4. Cost Structure")
    add("")
    fixed = results["fixed_costs"]
    variable = results["variable_costs"]
    add("### Fixed costs (monthly)")
    add("")
    add(_md_table(
        ["Cost item", "Amount (CNY/month)"],
        [
            ["Rent", _num(float(fixed["rent"]))],
            ["Core personnel labor", _num(float(fixed["labor"]))],
            ["Promotion / marketing", _num(float(fixed["marketing"]))],
            ["Equipment depreciation", _num(float(fixed["depreciation"]))],
            ["Total fixed costs", _num(float(results["monthly_fixed_cost"]))],
        ],
    ))
    add("")
    add("### Variable costs (monthly)")
    add("")
    add(_md_table(
        ["Cost item", "Amount (CNY/month)"],
        [
            ["Ingredients", _num(float(variable["ingredients"]))],
            ["Packaging", _num(float(variable["packaging"]))],
            ["Commission", _num(float(variable["commission"]))],
            ["Platform fee", _num(float(variable["platform_fee"]))],
            ["Total variable costs", _num(float(results["monthly_variable_cost"]))],
        ],
    ))
    add("")
    tiers = results["applied_tiers"]
    add(f"Applied tiered cost discounts: bulk ingredient purchase "
        f"{_pct(float(tiers['bulk_purchase_discount']))}; delivery subsidy "
        f"{_pct(float(tiers['delivery_subsidy_discount']))}.")
    add("")

    add("## 5. Contribution Margin Analysis")
    add("")
    add(_md_table(
        ["Metric", "Value"],
        [
            ["Customer unit price (CNY)", _num(float(results["avg_item_price"]))],
            ["Unit variable cost (CNY)", _num(float(results["unit_variable_cost"]))],
            ["Unit contribution (CNY)", _num(float(results["unit_contribution"]))],
            ["Contribution margin rate", _pct(float(results["contribution_margin_rate"]))],
        ],
    ))
    add("")
    cat_rows = [
        [c["category"], _pct(float(c["revenue_share"])),
         _num(float(c["monthly_revenue"])), _num(float(c["monthly_contribution"]))]
        for c in results.get("category_contributions", [])
    ]
    if cat_rows:
        add("### By category (monthly allocation)")
        add("")
        add(_md_table(["Category", "Share", "Revenue (CNY)", "Contribution (CNY)"], cat_rows))
        add("")

    add("## 6. Break-even Analysis")
    add("")
    add("Break-even results are given as numbers. Each scenario shows the order volume, the monthly revenue and cost, and the monthly profit.")
    add("")
    add(_md_table(
        ["Scenario (volume vs forecast)", "Average daily orders", "Total revenue (CNY/month)",
         "Total cost (CNY/month)", "Profit (CNY/month)"],
        [
            [f"{float(s['volume_ratio']):.0%}", _num(float(s["order_volume"]), 2),
             _num(float(s["total_revenue"])), _num(float(s["total_cost"])), _num(float(s["profit"]))]
            for s in results["break_even_scenarios"]
        ],
    ))
    add("")
    bep_orders = float(results["break_even_order_volume"])
    bep_revenue = float(results["break_even_revenue"])
    add(_md_table(
        ["Break-even result", "Value (2 decimals)", "Exact value", "Unit"],
        [
            ["Break-even order volume", _num(bep_orders, 2), repr(bep_orders), "orders/day"],
            ["Break-even revenue", _num(bep_revenue, 2), repr(bep_revenue), "CNY/month"],
        ],
    ))
    add("")

    sensitivity = results.get("sensitivity_analysis", []) or []
    add("## 7. Sensitivity Ranking")
    add("")
    total_swing = sum(float(s) for _, s in sensitivity) or 1.0
    add("Parameters are ranked by the net profit swing caused by a plus or minus 10% change.")
    add("")
    add(_md_table(
        ["Rank", "Parameter", "Net profit swing (CNY/month)", "Share of total swing"],
        [
            [i + 1, name, _num(float(swing)), _pct(float(swing) / total_swing)]
            for i, (name, swing) in enumerate(sensitivity)
        ],
    ))
    add("")

    add("## 8. Key Factors Affecting Profitability")
    add("")
    add("The key factors are listed in the order in which the parameters are entered.")
    add("")
    top = list(sensitivity[:5])
    if len(top) < 3:
        top = list(sensitivity)
    top_sorted = sorted(top, key=lambda item: CONSTRUCTOR_FIELDS.index(item[0]))
    add(_md_table(
        ["Entry order", "Parameter", "Net profit swing (CNY/month)"],
        [
            [CONSTRUCTOR_FIELDS.index(name) + 1, name, _num(float(swing))]
            for name, swing in top_sorted
        ],
    ))
    add("")

    add("## 9. Benchmark Comparison")
    add("")
    add(_md_table(
        ["Metric", "Value", "Benchmark", "Range", "Status"],
        [
            [r["metric"], _pct(float(r["value"])), _pct(float(r["benchmark"])),
             f"{_pct(float(r['low']))} - {_pct(float(r['high']))}", r["status"]]
            for r in compare_with_benchmarks(project)
        ],
    ))
    add("")

    add("## 10. Improvement Suggestions")
    add("")
    add(_md_table(
        ["No.", "Suggestion"],
        [[i, text] for i, text in enumerate(results.get("suggestions", []), start=1)],
    ))
    add("")
    return "\n".join(out)


def generate_md_report(project: Project, analysis_results: Dict[str, object]) -> str:
    """Write the feasibility report in Markdown (text and tables only) and the break-even chart.

    The Markdown report is written first. The break-even chart is written
    afterwards; a failure there is reported as a warning and does not prevent
    the report from being produced. Returns the path of the written .md file.
    """
    results = _complete_results(project, analysis_results)
    markdown = _build_markdown(project, results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{_safe(project.name)}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    try:
        write_break_even_chart(project, results)
    except Exception as exc:  # chart is auxiliary; never block the report
        print(f"Warning: break-even chart could not be written: {exc}", file=sys.stderr)
    return str(md_path)
