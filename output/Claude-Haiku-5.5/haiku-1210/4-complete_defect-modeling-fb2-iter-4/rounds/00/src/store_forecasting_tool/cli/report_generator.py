"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validation import BENCHMARKS  # noqa: E402

# <task root>/src/store_forecasting_tool/cli/report_generator.py -> <task root>/evaluation
EVALUATION_DIR: Path = Path(__file__).resolve().parents[3] / "evaluation"


def _finite(value: Any) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def _money(value: Any) -> str:
    return f"{float(value):,.2f}" if _finite(value) else "N/A"


def _pct(value: Any) -> str:
    return f"{float(value) * 100:.2f}%" if _finite(value) else "N/A"


def _months(value: Any) -> str:
    if not _finite(value):
        return "Never pays back"
    return f"{float(value):.1f} months"


def _table(headers: List[str], rows: List[List[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _safe_file_stem(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", name)


def _draw_break_even_chart(project: Project, analysis: Dict[str, Any], path: Path) -> None:
    """Draw monthly net profit against daily order volume with the break-even point."""
    scenarios = analysis.get("profit_scenarios", [])
    xs = [float(s["daily_orders"]) for s in scenarios]
    ys = [float(s["monthly_net_profit"]) for s in scenarios]

    fig, ax = plt.subplots(figsize=(8, 5))
    if xs:
        ax.plot(xs, ys, marker="o", color="#1f77b4", label="Monthly net profit")
    ax.axhline(0.0, color="gray", linestyle="--", linewidth=1)

    break_even = analysis.get("break_even_orders_per_day", math.inf)
    if _finite(break_even) and float(break_even) > 0:
        ax.axvline(float(break_even), color="red", linestyle=":",
                   label=f"Break-even ({float(break_even):.1f} orders/day)")

    predicted = analysis.get("predicted_daily_orders")
    net = analysis.get("net_profit")
    if _finite(predicted) and _finite(net):
        ax.scatter([float(predicted)], [float(net)], color="green", zorder=5,
                   label=f"Forecast ({float(predicted):.1f} orders/day)")

    ax.set_title(f"Break-even analysis: {project.name}")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit (CNY)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)


def _build_markdown(project: Project, analysis: Dict[str, Any], chart_name: str) -> str:
    lines: List[str] = []
    add = lines.append

    add(f"# Store Feasibility Report: {project.name}")
    add("")
    add("## 1. Store Profile")
    add("")
    add(_table(["Item", "Value"], [
        ["City", project.city],
        ["Region / area", project.area],
        ["Business district type", project.business_circle_type],
        ["Longitude", f"{project.longitude:.6f}"],
        ["Latitude", f"{project.latitude:.6f}"],
        ["Initial investment", _money(project.initial_investment)],
    ]))
    add("")
    add("### Category Composition")
    add("")
    add(_table(["Category", "Proportion"], [
        [name, _pct(share)] for name, share in project.normalized_categories().items()
    ]))
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add(_table(["Indicator", "Value"], [
        ["Average daily order volume", f"{float(analysis['predicted_daily_orders']):.2f} orders"],
        ["Customer unit price (after subsidy)", _money(analysis["avg_item_price"])],
        ["Gross profit margin", _pct(analysis["gross_profit_margin"])
         + f" (benchmark {BENCHMARKS['gross_profit_margin']:.0%})"],
        ["Net profit (monthly)", _money(analysis["net_profit"])],
        ["Payback period", _months(analysis["payback_period_months"])
         + f" (benchmark {BENCHMARKS['payback_months']:.0f} months)"],
    ]))
    add("")

    add("## 3. Cost Structure")
    add("")
    add(_table(["Item", "Value"], [
        ["Monthly revenue", _money(analysis["monthly_revenue"])],
        ["Total fixed cost (monthly, incl. depreciation)", _money(analysis["total_fixed_cost"])],
        ["Total variable cost (monthly)", _money(analysis["total_variable_cost"])],
        ["Monthly depreciation", _money(analysis["depreciation_monthly"])],
        ["Ingredient cost per order", _money(analysis["ingredient_cost_per_order"])],
        ["Packaging cost per order", _money(analysis["packaging_cost_per_order"])],
        ["Commission per order", _money(analysis["commission_per_order"])],
        ["Platform fee per order", _money(analysis["platform_fee_per_order"])],
        ["Ingredient bulk discount applied", _pct(analysis["ingredient_bulk_discount"])],
        ["Platform fee rebate applied", _pct(analysis["platform_fee_rebate"])],
        ["Unit contribution per order", _money(analysis["unit_contribution"])],
    ]))
    add("")
    add("### Category Contribution")
    add("")
    add(_table(["Category", "Share", "Intensity", "Unit contribution", "Contribution margin"], [
        [c["category"], _pct(c["share"]), f"{c['intensity']:.2f}",
         _money(c["unit_contribution"]), _pct(c["contribution_margin"])]
        for c in analysis.get("category_contributions", [])
    ]))
    add("")

    add("## 4. Break-even Analysis")
    add("")
    be_orders = analysis["break_even_orders_per_day"]
    predicted = float(analysis["predicted_daily_orders"])
    if _finite(be_orders):
        safety = 1.0 - float(be_orders) / predicted if predicted > 0 else float("nan")
        safety_text = _pct(safety) if _finite(safety) else "N/A"
        be_text = f"{float(be_orders):.2f} orders/day"
    else:
        safety_text = "N/A"
        be_text = "Not reachable (non-positive unit contribution)"
    add(_table(["Item", "Value"], [
        ["Break-even order volume", be_text],
        ["Break-even revenue (monthly)", _money(analysis["break_even_revenue_monthly"])],
        ["Safety margin of forecast volume", safety_text],
    ]))
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 5. Order Volume Fluctuation")
    add("")
    curve_rows: List[List[Any]] = []
    for period, curve in dict(analysis.get("fluctuation_curves", {})).items():
        for label, value in zip(curve.get("labels", []), curve.get("values", [])):
            curve_rows.append([period, label, f"{float(value):.2f}"])
    add(_table(["Period", "Day", "Orders/day"], curve_rows) if curve_rows
        else "No fluctuation data available.")
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    sensitivity = analysis.get("sensitivity_analysis", [])
    add(_table(["Rank", "Factor", "Impact on monthly net profit (per 10% change)"], [
        [rank, name, f"{float(value):,.2f}"]
        for rank, (name, value) in enumerate(sensitivity, start=1)
    ]) if sensitivity else "No sensitivity data available.")
    add("")

    add("## 7. Suggestions")
    add("")
    for suggestion in analysis.get("suggestions", []):
        add(f"- {suggestion}")
    add("")

    add("## 8. Forecast Assumptions")
    add("")
    params = analysis.get("forecast_parameters", {})
    add(_table(["Parameter", "Value"], [
        ["Platform subsidy rate", _pct(params.get("subsidy_rate", 0.0))],
        ["Price elasticity coefficient", f"{float(params.get('price_elasticity', 0.0)):.2f}"],
        ["Category influence factor", f"{float(params.get('category_influence_factor', 1.0)):.2f}"],
    ]))
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and the break-even chart.

    The sensitivity keys are computed automatically when they are missing from
    ``analysis_results``. Returns the path of the written .md file.
    """
    analysis = dict(analysis_results)
    if "sensitivity_analysis" not in analysis or "suggestions" not in analysis:
        sensitivity = perform_sensitivity_analysis(project, analysis)
        analysis["sensitivity_analysis"] = sensitivity["sensitivity_analysis"]
        analysis["suggestions"] = sensitivity["suggestions"]

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    stem = _safe_file_stem(project.name)
    chart_name = f"{stem}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    report_path = EVALUATION_DIR / f"{stem}_feasibility_report.md"

    _draw_break_even_chart(project, analysis, chart_path)
    markdown = _build_markdown(project, analysis, chart_name)
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
