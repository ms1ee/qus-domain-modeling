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
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402

# <task root>/src/store_forecasting_tool/cli/report_generator.py -> parents[3] is the task root
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
KEY_FACTOR_COUNT = 5

REQUIRED_ANALYSIS_KEYS = (
    "predicted_daily_orders",
    "customer_unit_price",
    "avg_item_price",
    "gross_profit_margin",
    "net_profit",
    "payback_period_months",
    "monthly_revenue",
    "monthly_fixed_costs",
    "unit_contribution",
    "contribution_margin_ratio",
    "break_even_daily_orders",
    "break_even_monthly_revenue",
    "cost_structure",
    "category_contribution",
    "applied_tiers",
    "fluctuation_curves",
    "benchmark_comparison",
)


def _safe_file_stem(name: str) -> str:
    return name.replace("/", "_").replace("\\", "_")


def _money(value: float) -> str:
    return f"{float(value):.2f}"


def _pct(value: float) -> str:
    return f"{float(value) * 100:.2f}%"


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _payback_value(months: float) -> str:
    if months < 0:
        return f"{months:.2f} (not paid back under current assumptions)"
    return f"{months:.2f}"


def _breakeven_value(value: float, unit: str) -> str:
    if value < 0:
        return f"{value:.2f} {unit} (not reachable)"
    return f"{value:.2f} {unit}"


def _complete_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Return a full analysis dict: provided values win, missing values are recomputed."""
    analysis: Dict[str, Any] = dict(analysis_results)
    if any(key not in analysis for key in REQUIRED_ANALYSIS_KEYS):
        prediction = predict_daily_orders(project)
        fresh = analyze_costs_and_profits(project, prediction)
        fresh.update(analysis)
        analysis = fresh
    if "sensitivity_analysis" not in analysis or "suggestions" not in analysis:
        analysis.update(perform_sensitivity_analysis(project, analysis))
    return analysis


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


def _summary_section(project: Project, a: Dict[str, Any]) -> List[str]:
    payback = float(a["payback_period_months"])
    payback_text = (
        "the payback period is not reached under current assumptions"
        if payback < 0 else f"the payback period is {payback:.2f} months"
    )
    lines = [
        "## Summary",
        "",
        (f"This feasibility analysis for {project.name} covers the average daily order volume "
         f"({float(a['predicted_daily_orders']):.2f} orders/day), the customer unit price "
         f"({float(a['customer_unit_price']):.2f} CNY), the gross profit margin "
         f"({float(a['gross_profit_margin']) * 100:.2f}%), the net profit "
         f"({float(a['net_profit']):.2f} CNY per month), and {payback_text}."),
        "",
        ("The report also presents the break-even analysis, the sensitivity ranking, the key profitability "
         "factors listed in the fixed parameter entry order, and improvement suggestions. "
         "It is provided in Markdown format with text and tables only."),
        "",
    ]
    return lines


def _overview_section(project: Project) -> List[str]:
    category_text = ", ".join(f"{name} {ratio:.1%}" for name, ratio in project.categories.items())
    rows = [
        ["Name", project.name],
        ["City", project.city],
        ["Region", project.area],
        ["Business District Type", project.business_circle_type],
        ["Longitude", f"{project.longitude:.6f}"],
        ["Latitude", f"{project.latitude:.6f}"],
        ["Category Composition", category_text],
        ["Average Item Price (CNY)", _money(project.avg_item_price)],
        ["Daily Exposed Customers", f"{project.daily_customers:.2f}"],
        ["Baseline Conversion Rate", _pct(project.conversion_rate)],
        ["Ingredient Cost Ratio", _pct(project.ingredient_cost_ratio)],
        ["Packaging Cost Ratio", _pct(project.packaging_cost_ratio)],
        ["Monthly Rent (CNY)", _money(project.monthly_rent)],
        ["Monthly Labor Cost (CNY)", _money(project.monthly_labor_cost)],
        ["Monthly Marketing Cost (CNY)", _money(project.monthly_marketing_cost)],
        ["Commission Rate", _pct(project.commission_rate)],
        ["Platform Fee Rate", _pct(project.platform_fee_rate)],
        ["Initial Investment (CNY)", _money(project.initial_investment)],
        ["Platform Subsidy Rate", _pct(project.subsidy_rate)],
        ["Price Elasticity Coefficient", f"{project.price_elasticity:.2f}"],
        ["Category Influence Factor", f"{project.category_influence_factor:.2f}"],
    ]
    return ["## 1. Store Overview", "", _md_table(["Item", "Value"], rows), ""]


def _kpi_section(a: Dict[str, Any]) -> List[str]:
    rows = [
        ["Average Daily Order Volume", f"{float(a['predicted_daily_orders']):.2f}", "orders/day"],
        ["Customer Unit Price (after subsidy)", _money(a["customer_unit_price"]), "CNY"],
        ["Average Item Price (menu)", _money(a["avg_item_price"]), "CNY"],
        ["Gross Profit Margin", _pct(a["gross_profit_margin"]), "%"],
        ["Monthly Revenue", _money(a["monthly_revenue"]), "CNY"],
        ["Net Profit (monthly)", _money(a["net_profit"]), "CNY"],
        ["Payback Period", _payback_value(float(a["payback_period_months"])), "months"],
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
    rows.append(["Total Fixed Costs", _money(a["monthly_fixed_costs"]), share(a["monthly_fixed_costs"])])
    body = _md_table(["Cost Item", "Monthly Amount (CNY)", "Share of Revenue"], rows)
    tiers = a.get("applied_tiers", [])
    tier_text = "\n".join(f"- {t}" for t in tiers) if tiers else "- No tiered discount applies at the forecast volume."
    return ["## 3. Cost Structure Analysis", "", body, "", "Applied tiered cost rules:", "", tier_text, ""]


def _category_section(a: Dict[str, Any]) -> List[str]:
    rows = []
    for name, info in a["category_contribution"].items():
        rows.append([name, f"{info['proportion']:.2%}", _money(info["unit_contribution"]),
                     _pct(info["contribution_margin_ratio"])])
    return ["## 4. Category Contribution Margin", "",
            _md_table(["Category", "Proportion", "Unit Contribution (CNY)", "Contribution Margin"], rows), ""]


def _break_even_section(a: Dict[str, Any]) -> List[str]:
    orders = float(a["predicted_daily_orders"])
    be_orders = float(a["break_even_daily_orders"])
    if be_orders >= 0 and orders > 0:
        safety = _pct((orders - be_orders) / orders)
    else:
        safety = "n/a"
    rows = [
        ["Current Forecast Daily Orders", f"{orders:.2f}"],
        ["Break-even Daily Orders", _breakeven_value(be_orders, "orders/day")],
        ["Break-even Monthly Revenue (CNY)", _breakeven_value(float(a["break_even_monthly_revenue"]), "CNY")],
        ["Monthly Fixed Costs (CNY)", _money(a["monthly_fixed_costs"])],
        ["Unit Contribution (CNY)", _money(a["unit_contribution"])],
        ["Contribution Margin Ratio", _pct(a["contribution_margin_ratio"])],
        ["Safety Margin of Order Volume", safety],
    ]
    return ["## 5. Break-even Analysis", "",
            "The break-even analysis gives the break-even numbers below as plain values.", "",
            _md_table(["Metric", "Value"], rows), ""]


def _sensitivity_section(a: Dict[str, Any]) -> List[str]:
    ranking = [(name, float(value)) for name, value in a["sensitivity_analysis"]]
    rows = [[i + 1, name, _money(value)] for i, (name, value) in enumerate(ranking)]
    return ["## 6. Sensitivity Analysis Ranking", "",
            "Impact = absolute change of monthly net profit (CNY) when a parameter moves by +/-10%.", "",
            _md_table(["Rank", "Parameter", "Impact on Monthly Net Profit (CNY)"], rows), ""]


def _key_factor_section(a: Dict[str, Any]) -> List[str]:
    ranking = [(name, float(value)) for name, value in a["sensitivity_analysis"]]
    top = ranking[:max(KEY_FACTOR_COUNT, 3)]
    order_index = {name: i for i, name in enumerate(SENSITIVITY_FIELDS)}
    top_sorted = sorted(top, key=lambda item: order_index.get(item[0], len(order_index)))
    rank_of = {name: i + 1 for i, (name, _) in enumerate(ranking)}
    rows = [[name, _money(value), rank_of[name]] for name, value in top_sorted]
    return ["## 7. Key Profitability Factors (in parameter entry order)", "",
            "The key profitability factors below are listed in the fixed order in which the parameters are entered.", "",
            _md_table(["Parameter", "Impact (CNY)", "Sensitivity Rank"], rows), ""]


def _fluctuation_section(a: Dict[str, Any]) -> List[str]:
    curves = a.get("fluctuation_curves", {}).get("curves", {})
    rows = []
    for period in ("weekday", "weekend", "holiday"):
        for day, value in curves.get(period, {}).items():
            rows.append([period, day, f"{float(value):.2f}"])
    if not rows:
        return []
    return ["## 8. Order Volume Fluctuation", "",
            "Expected daily orders by time period (STL-style decomposition).", "",
            _md_table(["Period Type", "Day", "Expected Orders/Day"], rows), ""]


def _benchmark_section(a: Dict[str, Any]) -> List[str]:
    rows = []
    for row in a.get("benchmark_comparison", []):
        rows.append([row["metric"], _pct(row["actual"]), _pct(row["benchmark"]), row["assessment"]])
    if not rows:
        return []
    return ["## 9. Industry Benchmark Comparison", "",
            _md_table(["Metric", "Actual", "Benchmark", "Assessment"], rows), ""]


def _suggestion_section(a: Dict[str, Any]) -> List[str]:
    suggestions = a.get("suggestions", [])
    lines = ["## 10. Improvement Suggestions", "",
             "The following improvement suggestions are derived from the data-driven analysis.", ""]
    lines += [f"{i}. {text}" for i, text in enumerate(suggestions, start=1)]
    lines.append("")
    return lines


def _pct(value: float) -> str:
    return f"{float(value) * 100:.2f}%"


def _build_markdown(project: Project, a: Dict[str, Any]) -> str:
    lines: List[str] = [
        f"# Store Feasibility Analysis Report: {project.name}",
        "",
        f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
    ]
    for section in (
        _summary_section(project, a),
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
            merged with the perform_sensitivity_analysis keys. Missing keys are
            recomputed from the project.

    Returns:
        The path (string) of the written .md file.
    """
    analysis = _complete_analysis(project, analysis_results)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    _save_break_even_chart(project, analysis)

    markdown = _build_markdown(project, analysis)
    report_path = EVALUATION_DIR / f"{_safe_file_stem(project.name)}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
