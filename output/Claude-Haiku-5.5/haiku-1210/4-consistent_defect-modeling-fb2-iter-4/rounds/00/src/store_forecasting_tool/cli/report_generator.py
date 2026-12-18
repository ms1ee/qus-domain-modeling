"""Feasibility report generation: Markdown report (text and tables only) plus break-even chart."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    SENSITIVITY_FIELDS,
    UNREACHABLE,
    perform_sensitivity_analysis,
)
from ..core.project_models import ENTRY_ORDER, Project  # noqa: E402

# <task root>/src/store_forecasting_tool/cli/report_generator.py -> parents[3] is the task root
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
KEY_FACTOR_COUNT = 5


def _safe_file_stem(name: str) -> str:
    return name.replace("/", "_").replace("\\", "_")


def _money(value: float) -> str:
    return f"{float(value):,.2f}"


def _pct(value: float) -> str:
    return f"{float(value):.2%}"


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _payback_text(months: float) -> str:
    if months < 0:
        return "Not paid back under current assumptions"
    return f"{months:.1f} months"


def _breakeven_text(value: float, unit: str) -> str:
    if value < 0:
        return "Not reachable"
    return f"{value:,.2f} {unit}"


def _save_break_even_chart(project: Project, analysis: Dict[str, Any]) -> Path:
    """Draw monthly profit versus daily orders for three contribution scenarios."""
    unit_contribution = float(analysis["unit_contribution"])
    fixed = float(analysis["monthly_fixed_costs"])
    orders = float(analysis["predicted_daily_orders"])
    net = float(analysis["net_profit"])
    base_break_even = float(analysis["break_even_daily_orders"])

    max_x = max(orders * 2.0, base_break_even * 2.0 if base_break_even > 0 else 0.0, 100.0)
    xs = [max_x * i / 100.0 for i in range(101)]

    fig, ax = plt.subplots(figsize=(8, 5))
    scenarios = ((0.9, "Unit contribution -10%"), (1.0, "Base case"), (1.1, "Unit contribution +10%"))
    for factor, label in scenarios:
        uc = unit_contribution * factor
        ys = [x * DAYS_PER_MONTH * uc - fixed for x in xs]
        line, = ax.plot(xs, ys, label=label)
        if uc > 0:
            be = fixed / (DAYS_PER_MONTH * uc)
            ax.scatter([be], [0.0], color=line.get_color(), zorder=5)
            ax.annotate(f"BE {be:.1f}", (be, 0.0), textcoords="offset points", xytext=(5, 8), fontsize=8)

    ax.scatter([orders], [net], color="black", zorder=6, label="Predicted operating point")
    ax.axhline(0.0, color="gray", linestyle="--", linewidth=1)
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{_safe_file_stem(project.name)}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return chart_path


def _overview_section(project: Project) -> List[str]:
    category_text = ", ".join(f"{name} {ratio:.1%}" for name, ratio in project.categories.items())
    rows = [
        ["Name", project.name],
        ["City", project.city],
        ["Region", project.area],
        ["Business district type", project.business_circle_type],
        ["Longitude", f"{project.longitude:.6f}"],
        ["Latitude", f"{project.latitude:.6f}"],
        ["Category composition", category_text],
        ["Average item price (CNY)", _money(project.avg_item_price)],
        ["Daily exposed customers", f"{project.daily_customers:,.0f}"],
        ["Baseline conversion rate", _pct(project.conversion_rate)],
        ["Ingredient cost ratio", _pct(project.ingredient_cost_ratio)],
        ["Packaging cost ratio", _pct(project.packaging_cost_ratio)],
        ["Monthly rent (CNY)", _money(project.monthly_rent)],
        ["Monthly labor cost (CNY)", _money(project.monthly_labor_cost)],
        ["Monthly marketing cost (CNY)", _money(project.monthly_marketing_cost)],
        ["Commission rate", _pct(project.commission_rate)],
        ["Platform fee rate", _pct(project.platform_fee_rate)],
        ["Initial investment (CNY)", _money(project.initial_investment)],
        ["Platform subsidy rate", _pct(project.subsidy_rate)],
        ["Price elasticity coefficient", f"{project.price_elasticity:.2f}"],
        ["Category influence factor", f"{project.category_influence_factor:.2f}"],
    ]
    return ["## 1. Store Overview", "", _md_table(["Item", "Value"], rows), ""]


def _kpi_section(a: Dict[str, Any]) -> List[str]:
    rows = [
        ["Average daily order volume", f"{a['predicted_daily_orders']:,.1f}", "orders/day"],
        ["Customer unit price (after subsidy)", _money(a["customer_unit_price"]), "CNY"],
        ["Average item price (menu)", _money(a["avg_item_price"]), "CNY"],
        ["Gross profit margin", _pct(a["gross_profit_margin"]), "%"],
        ["Monthly revenue", _money(a["monthly_revenue"]), "CNY"],
        ["Monthly net profit", _money(a["net_profit"]), "CNY"],
        ["Payback period", _payback_text(a["payback_period_months"]), "months"],
    ]
    return ["## 2. Key Performance Indicators", "", _md_table(["KPI", "Value", "Unit"], rows), ""]


def _cost_section(a: Dict[str, Any]) -> List[str]:
    revenue = float(a["monthly_revenue"]) or 0.0

    def share(value: float) -> str:
        return _pct(value / revenue) if revenue else "n/a"

    structure = a["cost_structure"]
    rows = []
    for key, value in structure["variable"].items():
        rows.append([f"Variable - {key.replace('_', ' ')}", _money(value), share(value)])
    for key, value in structure["fixed"].items():
        rows.append([f"Fixed - {key}", _money(value), share(value)])
    rows.append(["Total fixed costs", _money(a["monthly_fixed_costs"]), share(a["monthly_fixed_costs"])])
    body = _md_table(["Cost item", "Monthly amount (CNY)", "Share of revenue"], rows)
    tiers = a.get("applied_tiers", [])
    tier_text = "\n".join(f"- {t}" for t in tiers) if tiers else "- No tiered discount applies at the forecast volume."
    return ["## 3. Cost Structure Analysis", "", body, "", "Applied tiered cost rules:", "", tier_text, ""]


def _category_section(a: Dict[str, Any]) -> List[str]:
    rows = []
    for name, info in a["category_contribution"].items():
        rows.append([name, f"{info['proportion']:.1%}", _money(info["unit_contribution"]),
                     _pct(info["contribution_margin_ratio"])])
    return ["## 4. Category Contribution Margin", "",
            _md_table(["Category", "Proportion", "Unit contribution (CNY)", "Contribution margin"], rows), ""]


def _break_even_section(a: Dict[str, Any]) -> List[str]:
    orders = float(a["predicted_daily_orders"])
    be_orders = float(a["break_even_daily_orders"])
    if be_orders >= 0 and orders > 0:
        safety = f"{(orders - be_orders) / orders:.2%}"
    else:
        safety = "n/a"
    rows = [
        ["Current forecast daily orders", f"{orders:,.2f}"],
        ["Break-even daily orders", _breakeven_text(be_orders, "orders/day")],
        ["Break-even monthly revenue (CNY)", _breakeven_text(float(a["break_even_monthly_revenue"]), "CNY")],
        ["Monthly fixed costs (CNY)", _money(a["monthly_fixed_costs"])],
        ["Unit contribution (CNY)", _money(a["unit_contribution"])],
        ["Contribution margin ratio", _pct(a["contribution_margin_ratio"])],
        ["Safety margin of order volume", safety],
    ]
    return ["## 5. Break-even Analysis", "", _md_table(["Metric", "Value"], rows), ""]


def _sensitivity_section(a: Dict[str, Any]) -> List[str]:
    ranking = [(name, float(value)) for name, value in a["sensitivity_analysis"]]
    rows = [[i + 1, name, _money(value)] for i, (name, value) in enumerate(ranking)]
    return ["## 6. Sensitivity Ranking", "",
            "Impact = absolute change of monthly net profit (CNY) when a parameter moves by +/-10%.", "",
            _md_table(["Rank", "Parameter", "Impact on monthly net profit (CNY)"], rows), ""]


def _key_factor_section(a: Dict[str, Any]) -> List[str]:
    ranking = [(name, float(value)) for name, value in a["sensitivity_analysis"]]
    top = ranking[:max(KEY_FACTOR_COUNT, 3)]
    order_index = {name: i for i, name in enumerate(SENSITIVITY_FIELDS)}
    top_sorted = sorted(top, key=lambda item: order_index.get(item[0], len(order_index)))
    rank_of = {name: i + 1 for i, (name, _) in enumerate(ranking)}
    rows = [[name, _money(value), rank_of[name]] for name, value in top_sorted]
    return ["## 7. Key Profitability Factors (in parameter entry order)", "",
            _md_table(["Parameter", "Impact (CNY)", "Sensitivity rank"], rows), ""]


def _fluctuation_section(a: Dict[str, Any]) -> List[str]:
    curves = a.get("fluctuation_curves", {}).get("curves", {})
    rows = []
    for period in ("weekday", "weekend", "holiday"):
        for day, value in curves.get(period, {}).items():
            rows.append([period, day, f"{float(value):,.2f}"])
    if not rows:
        return []
    return ["## 8. Order Volume Fluctuation", "",
            "Expected daily orders by time period (STL-style decomposition).", "",
            _md_table(["Period type", "Day", "Expected orders/day"], rows), ""]


def _benchmark_section(a: Dict[str, Any]) -> List[str]:
    rows = []
    for row in a.get("benchmark_comparison", []):
        actual = row["actual"]
        bench = row["benchmark"]
        rows.append([row["metric"], _pct(actual), _pct(bench), row["assessment"]])
    if not rows:
        return []
    return ["## 9. Industry Benchmark Comparison", "",
            _md_table(["Metric", "Actual", "Benchmark", "Assessment"], rows), ""]


def _suggestion_section(a: Dict[str, Any]) -> List[str]:
    suggestions = a.get("suggestions", [])
    lines = ["## 10. Improvement Suggestions", ""]
    lines += [f"{i}. {text}" for i, text in enumerate(suggestions, start=1)]
    lines.append("")
    return lines


def _build_markdown(project: Project, a: Dict[str, Any]) -> str:
    lines: List[str] = [
        f"# Store Feasibility Analysis Report: {project.name}",
        "",
        f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
    ]
    for section in (
        _overview_section(project),
        _kpi_section(a),
        _cost_section(a),
        _category_section(a),
        _break_even_section(a),
        _sensitivity_section(a),
        _key_factor_section(a),
        _fluctuation_section(a),
        _benchmark_section(a),
        _suggestion_section(a),
    ):
        lines.extend(section)
    return "\n".join(lines) + "\n"


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report (Markdown) and the break-even chart (PNG).

    Args:
        project: the analyzed project.
        analysis_results: the analyze_costs_and_profits dict, optionally already
            merged with the perform_sensitivity_analysis keys.

    Returns:
        The path (string) of the written .md file.
    """
    analysis: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in analysis or "suggestions" not in analysis:
        analysis.update(perform_sensitivity_analysis(project, analysis))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    _save_break_even_chart(project, analysis)

    markdown = _build_markdown(project, analysis)
    report_path = EVALUATION_DIR / f"{_safe_file_stem(project.name)}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
