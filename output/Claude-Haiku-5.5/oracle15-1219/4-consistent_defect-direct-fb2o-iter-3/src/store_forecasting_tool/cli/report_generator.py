"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    compute_unit_economics,
    format_payback,
    monthly_net_profit,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.constants import (  # noqa: E402
    DAY_PATTERN,
    PARAMETER_ENTRY_ORDER,
)
from ..core.project_models import Project  # noqa: E402
from ..core.validation import validate_project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
KEY_FACTOR_COUNT = 5


def _table(headers: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _fmt_orders(value: float) -> str:
    return "Not reachable" if not math.isfinite(value) else f"{value:.2f}"


def _fmt_money(value: float) -> str:
    return f"{value:,.2f}"


def _save_break_even_chart(project: Project, results: dict) -> Path:
    """Plot monthly net profit against average daily orders and mark key points."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"

    predicted = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    finite_be = math.isfinite(break_even)

    upper = max(predicted * 2, break_even * 1.5 if finite_be else 0.0, 10.0)
    xs = [upper * i / 100 for i in range(101)]
    ys = [monthly_net_profit(project, x) for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, ys, color="steelblue", label="Monthly net profit")
    ax.axhline(0, color="gray", linestyle="--", label="Profit = 0")
    ax.axvline(predicted, color="green", linestyle=":", label=f"Predicted orders ({predicted:.1f}/day)")
    if finite_be:
        ax.axvline(break_even, color="red", linestyle="-.", label=f"Break-even ({break_even:.1f}/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a feasibility analysis report in Markdown and return its path.

    The Markdown contains text and tables only; the break-even chart is saved
    as a separate PNG file in EVALUATION_DIR.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)
    econ = compute_unit_economics(project, results["predicted_daily_orders"])
    errors, warnings = validate_project(project)
    chart_path = _save_break_even_chart(project, results)
    curves = prediction["period_order_curves"]

    sections: list[str] = []
    sections.append(f"# Feasibility Analysis Report: {project.name}")

    sections.append("## 1. Store Profile")
    sections.append(_table(
        ["Item", "Value"],
        [
            ["Project name", project.name],
            ["City", project.city],
            ["Area (region)", project.area],
            ["Business district type", project.business_circle_type],
            ["Longitude", f"{project.longitude:.4f}"],
            ["Latitude", f"{project.latitude:.4f}"],
        ],
    ))

    sections.append("## 2. Input Parameters")
    param_rows = []
    for name in PARAMETER_ENTRY_ORDER:
        value = getattr(project, name)
        if name == "categories":
            value = "; ".join(f"{k}: {v:.1%}" for k, v in value.items())
        param_rows.append([name, value])
    sections.append(_table(["Parameter", "Value"], param_rows))

    sections.append("## 3. Order Volume Forecast")
    sections.append(_table(
        ["Stage", "Value"],
        [
            ["Exposure (daily traffic after location factor)", f"{prediction['exposure']:.1f}"],
            ["Location factor", f"{prediction['location_factor']:.3f}"],
            ["Category match factor", f"{prediction['category_match_factor']:.3f}"],
            ["In-store conversion rate", f"{prediction['in_store_conversion_rate']:.2%}"],
            ["In-store visitors per day", f"{prediction['in_store_visitors']:.2f}"],
            ["Order conversion rate", f"{prediction['order_conversion_rate']:.2%}"],
            ["Predicted average daily orders", f"{results['predicted_daily_orders']:.2f}"],
            ["Effective customer unit price (after subsidy)", _fmt_money(results["avg_item_price"])],
        ],
    ))

    sections.append("## 4. Period Order Fluctuation")
    sections.append(_table(
        ["Period type", "Average daily orders"],
        [
            ["Weekday", f"{curves['weekday_avg']:.2f}"],
            ["Weekend", f"{curves['weekend_avg']:.2f}"],
            ["Holiday", f"{curves['holiday_avg']:.2f}"],
        ],
    ))
    sections.append(_table(
        ["Day of week", "Relative factor"],
        [[day, f"{DAY_PATTERN[i] / (sum(DAY_PATTERN) / len(DAY_PATTERN)):.3f}"]
         for i, day in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])],
    ))

    sections.append("## 5. Key Performance Indicators")
    sections.append(_table(
        ["KPI", "Value"],
        [
            ["Average daily orders", f"{results['predicted_daily_orders']:.2f}"],
            ["Customer unit price", _fmt_money(results["avg_item_price"])],
            ["Gross profit margin", f"{results['gross_profit_margin']:.2%}"],
            ["Net profit (monthly)", _fmt_money(results["net_profit"])],
            ["Cash net profit (monthly, excl. depreciation)", _fmt_money(results["cash_net_profit"])],
            ["Payback period", format_payback(results["payback_period_months"])],
        ],
    ))

    sections.append("## 6. Cost Structure")
    cost_rows = []
    for name, value in results.get("variable_cost_breakdown", econ["variable_costs"]).items():
        cost_rows.append([f"Variable: {name}", "Variable", _fmt_money(value)])
    for name, value in results.get("fixed_cost_breakdown", econ["fixed_costs"]).items():
        cost_rows.append([f"Fixed: {name}", "Fixed", _fmt_money(value)])
    cost_rows.append(["Platform delivery rebate (income)", "Income", _fmt_money(econ["platform_delivery_rebate"])])
    sections.append(_table(["Cost item", "Type", "Monthly amount"], cost_rows))

    sections.append("## 7. Category Contribution")
    contribution = results.get("category_contribution", {})
    sections.append(_table(
        ["Category", "Share", "Unit contribution per order", "Monthly contribution"],
        [
            [name, f"{info['share']:.1%}", _fmt_money(info["unit_contribution"]),
             _fmt_money(info["monthly_contribution"])]
            for name, info in contribution.items()
        ],
    ))

    sections.append("## 8. Break-even Analysis")
    sections.append(_table(
        ["Metric", "Value"],
        [
            ["Break-even average daily orders", _fmt_orders(results["break_even_daily_orders"])],
            ["Break-even monthly revenue", _fmt_money(results["break_even_monthly_revenue"])
             if math.isfinite(results["break_even_monthly_revenue"]) else "Not reachable"],
            ["Predicted average daily orders", f"{results['predicted_daily_orders']:.2f}"],
            ["Margin of safety", f"{results['margin_of_safety']:.2%}"],
            ["Contribution per order", _fmt_money(results["contribution_per_order"])],
            ["Monthly fixed costs", _fmt_money(results["monthly_fixed_costs"])],
        ],
    ))

    sections.append("## 9. Sensitivity Ranking")
    ranking = [(str(name), float(value)) for name, value in results["sensitivity_analysis"]]
    sections.append(_table(
        ["Rank", "Factor", "Net profit swing (+/-10%)"],
        [[i + 1, name, _fmt_money(value)] for i, (name, value) in enumerate(ranking)],
    ))

    sections.append("## 10. Key Factors Affecting Profitability")
    order_index = {name: i for i, name in enumerate(PARAMETER_ENTRY_ORDER)}
    key_factors = sorted(
        ranking[:KEY_FACTOR_COUNT],
        key=lambda item: order_index.get(item[0], len(order_index)),
    )
    sections.append(_table(
        ["Parameter (entry order)", "Current value", "Profit swing"],
        [[name, getattr(project, name), _fmt_money(value)] for name, value in key_factors],
    ))

    sections.append("## 11. Improvement Suggestions")
    sections.append("\n".join(f"{i + 1}. {text}" for i, text in enumerate(results["suggestions"])))

    sections.append("## 12. Validation Notes")
    notes = [[f"Error", text] for text in errors] + [["Warning", text] for text in warnings]
    if not notes:
        notes = [["OK", "All parameters passed range, consistency and benchmark checks."]]
    sections.append(_table(["Type", "Message"], notes))

    sections.append(f"_Break-even chart saved to: {chart_path.name}_")

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text("\n\n".join(sections) + "\n", encoding="utf-8")
    return str(report_path)
