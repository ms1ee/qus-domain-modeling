"""Markdown feasibility report generation and break-even chart export."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import PARAMETER_ORDER, perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.settings import (  # noqa: E402
    DAYS_PER_MONTH,
    PAYBACK_NOT_REACHED_MONTHS,
    UNREACHABLE_VOLUME,
)

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
KEY_FACTOR_COUNT = 5
SCENARIO_FACTORS = (0.6, 0.8, 1.0, 1.2)


def _safe_name(name: str) -> str:
    cleaned = "".join("_" if ch in '\\/:*?"<>|' else ch for ch in name).strip()
    return cleaned or "project"


def _fmt_money(value: float) -> str:
    return f"{float(value):,.2f}"


def _fmt_pct(value: float) -> str:
    return f"{float(value) * 100:.2f}%"


def _fmt_num(value: float, digits: int = 2) -> str:
    return f"{float(value):,.{digits}f}"


def _payback_text(months: float) -> str:
    months = float(months)
    if months >= PAYBACK_NOT_REACHED_MONTHS:
        return "Not paid back within the modeled horizon"
    return f"{months:.1f} months"


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def save_break_even_chart(project: Project, results: Dict[str, Any]) -> Path:
    """Draw revenue and cost lines against daily order volume and save the chart as PNG."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{_safe_name(project.name)}_break_even_chart.png"

    price = float(results["avg_item_price"])
    variable_per_order = float(results["variable_cost_per_order"])
    fixed_net = float(results["monthly_fixed_cost"]) - float(results["monthly_subsidy_income"])
    predicted = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    upper = max(predicted * 2.0, 1.0)
    if break_even < UNREACHABLE_VOLUME:
        upper = max(upper, break_even * 1.5)
    volumes = [upper * i / 50 for i in range(51)]
    revenue_line = [v * DAYS_PER_MONTH * price for v in volumes]
    cost_line = [fixed_net + v * DAYS_PER_MONTH * variable_per_order for v in volumes]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(volumes, revenue_line, label="Monthly revenue")
    ax.plot(volumes, cost_line, label="Monthly total cost")

    if break_even < UNREACHABLE_VOLUME:
        ax.scatter([break_even], [break_even * DAYS_PER_MONTH * price], color="red", zorder=5,
                   label=f"Break-even ({break_even:.1f} orders/day)")

    for factor in SCENARIO_FACTORS:
        volume = predicted * factor
        y_value = volume * DAYS_PER_MONTH * price
        ax.scatter([volume], [y_value], marker="s", zorder=5,
                   color="green" if factor >= 1.0 else "orange")
        ax.annotate(f"{int(factor * 100)}% scenario", (volume, y_value),
                    textcoords="offset points", xytext=(5, 5), fontsize=8)

    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _build_markdown(project: Project, results: Dict[str, Any], chart_path: Path) -> str:
    sensitivity = list(results.get("sensitivity_analysis", []))
    suggestions = list(results.get("suggestions", []))
    tier = results.get("cost_tier", {})
    lines: List[str] = []

    lines += [f"# Feasibility Analysis Report: {project.name}", "",
              f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}", ""]

    lines += ["## 1. Store Overview", ""]
    lines += _table(["Item", "Value"], [
        ["City", project.city],
        ["Region / area", project.area],
        ["Business district type", project.business_circle_type],
        ["Longitude", _fmt_num(project.longitude, 6)],
        ["Latitude", _fmt_num(project.latitude, 6)],
    ])
    lines += ["", "### Category composition", ""]
    lines += _table(["Category", "Proportion"],
                    [[name, _fmt_pct(ratio)] for name, ratio in project.categories.items()])
    lines.append("")

    lines += ["## 2. Key Performance Indicators", ""]
    lines += _table(["Indicator", "Value"], [
        ["Average daily order volume", f"{_fmt_num(results['predicted_daily_orders'])} orders"],
        ["Customer unit price (after subsidy)", _fmt_money(results["avg_item_price"])],
        ["Gross profit margin", _fmt_pct(results["gross_profit_margin"])],
        ["Net profit (monthly)", _fmt_money(results["net_profit"])],
        ["Payback period", _payback_text(results["payback_period_months"])],
    ])
    lines.append("")

    lines += ["## 3. Order Volume Forecast", ""]
    lines += _table(["Funnel stage", "Value"], [
        ["Exposure rate (location factor)", _fmt_pct(results.get("exposure_rate", 0.0))],
        ["Exposed customers per day", _fmt_num(results.get("exposed_customers", 0.0))],
        ["Category match score", _fmt_num(results.get("category_match", 0.0), 3)],
        ["In-store conversion rate", _fmt_pct(results["in_store_conversion_rate"])],
        ["Order conversion rate", _fmt_pct(results["order_conversion_rate"])],
        ["Platform subsidy rate", _fmt_pct(results["subsidy_rate"])],
        ["Price elasticity coefficient", _fmt_num(results["price_elasticity"])],
        ["Predicted daily orders", _fmt_num(results["predicted_daily_orders"])],
    ])
    lines.append("")
    curves = results.get("time_period_curves", [])
    if curves:
        lines += ["### Time-period order volume curves (STL decomposition)", ""]
        lines += _table(["Period", "Average daily orders", "Daily order volumes"], [
            [c["periodType"], _fmt_num(c["averageDailyOrders"]),
             ", ".join(_fmt_num(v) for v in c["dailyOrderVolumes"])]
            for c in curves
        ])
        lines.append("")

    lines += ["## 4. Cost Structure", ""]
    lines += ["### Fixed costs (monthly)", ""]
    lines += _table(["Cost item", "Amount"],
                    [[k.replace("_", " ").capitalize(), _fmt_money(v)]
                     for k, v in results["fixed_cost_items"].items()]
                    + [["Total fixed costs", _fmt_money(results["monthly_fixed_cost"])]])
    lines.append("")
    lines += ["### Variable costs (per order)", ""]
    lines += _table(["Cost item", "Amount per order"],
                    [[k.replace("_", " ").capitalize(), _fmt_money(v)]
                     for k, v in results["variable_cost_items_per_order"].items()]
                    + [["Total variable cost", _fmt_money(results["variable_cost_per_order"])]])
    lines.append("")
    lines += ["### Tiered cost structure", ""]
    lines += _table(["Item", "Value"], [
        ["Current tier threshold (monthly orders)", _fmt_num(tier.get("threshold_monthly_orders", 0.0), 0)],
        ["Ingredient discount rate", _fmt_pct(tier.get("ingredient_discount_rate", 0.0))],
        ["Monthly delivery subsidy", _fmt_money(tier.get("monthly_delivery_subsidy", 0.0))],
    ])
    lines.append("")
    lines += ["### Contribution analysis", ""]
    lines += _table(["Metric", "Value"], [
        ["Contribution per order", _fmt_money(results["contribution_per_order"])],
        ["Contribution margin ratio", _fmt_pct(results["contribution_margin_ratio"])],
    ])
    lines.append("")
    lines += ["### Unit contribution by category", ""]
    lines += _table(["Category", "Unit contribution"],
                    [[name, _fmt_money(value)]
                     for name, value in results["category_unit_contribution"].items()])
    lines.append("")

    lines += ["## 5. Break-Even Analysis", ""]
    break_even_daily = float(results["break_even_daily_orders"])
    predicted = float(results["predicted_daily_orders"])
    margin_of_safety = (predicted - break_even_daily) / predicted if predicted > 0 else 0.0
    lines += _table(["Metric", "Value"], [
        ["Break-even daily orders", _fmt_num(break_even_daily)],
        ["Break-even monthly orders", _fmt_num(results["break_even_monthly_orders"])],
        ["Predicted daily orders", _fmt_num(predicted)],
        ["Margin of safety", _fmt_pct(margin_of_safety)],
    ])
    lines += ["", f"Break-even chart saved to: {chart_path}", ""]

    lines += ["## 6. Sensitivity Ranking", ""]
    lines += _table(["Rank", "Parameter", "Impact on monthly net profit"],
                    [[i, name, _fmt_money(value)] for i, (name, value) in enumerate(sensitivity, 1)])
    lines.append("")

    lines += ["## 7. Key Factors Affecting Profitability", ""]
    lines += ["Key factors are listed in the fixed order in which the parameters are entered.", ""]
    top_factors = sensitivity[:KEY_FACTOR_COUNT]
    ordered = sorted(top_factors,
                     key=lambda item: PARAMETER_ORDER.index(item[0]) if item[0] in PARAMETER_ORDER
                     else len(PARAMETER_ORDER))
    lines += _table(["Entry order", "Parameter", "Impact on monthly net profit"],
                    [[PARAMETER_ORDER.index(name) + 1 if name in PARAMETER_ORDER else "-",
                      name, _fmt_money(value)] for name, value in ordered])
    lines.append("")

    lines += ["## 8. Improvement Suggestions", ""]
    for index, suggestion in enumerate(suggestions, 1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")

    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report (Markdown) and break-even chart; return the report path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    chart_path = save_break_even_chart(project, results)
    markdown = _build_markdown(project, results, chart_path)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{_safe_name(project.name)}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
