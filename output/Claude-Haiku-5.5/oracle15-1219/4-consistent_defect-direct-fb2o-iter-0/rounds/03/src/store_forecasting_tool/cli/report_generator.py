"""Feasibility report (Markdown) and break-even chart generation."""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    SENSITIVITY_FACTORS,
    SENSITIVITY_STEP,
    analyze_costs_and_profits,
    monthly_net_profit_at,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
KEY_FACTOR_COUNT = 5


def _complete_results(project: Project, analysis_results: dict) -> dict:
    results = dict(analysis_results)
    if "break_even_daily_orders" not in results or "monthly_fixed_costs" not in results:
        fresh = analyze_costs_and_profits(project, predict_daily_orders(project))
        for key, value in fresh.items():
            results.setdefault(key, value)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))
    return results


def _fmt_money(value: float) -> str:
    return f"{value:,.2f}"


def _fmt_number(value: float) -> str:
    """Numeric rendering with two decimals; infinity is shown as the numeric marker 'inf'."""
    return f"{value:.2f}" if math.isfinite(value) else "inf"


def _fmt_months(value: float) -> str:
    return f"{value:.2f}" if math.isfinite(value) else "inf"


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def save_break_even_chart(project: Project, analysis_results: dict, prediction: dict | None = None) -> Path:
    """Draw monthly net profit against daily order volume with break-even and scenarios."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    pred = prediction or predict_daily_orders(project)
    base = float(analysis_results["predicted_daily_orders"])
    break_even = float(analysis_results["break_even_daily_orders"])

    upper = max(base * 1.6, 10.0)
    if math.isfinite(break_even):
        upper = max(upper, break_even * 1.5)
    steps = 100
    xs = [upper * i / steps for i in range(steps + 1)]
    ys = [monthly_net_profit_at(project, x) for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    try:
        ax.plot(xs, ys, color="steelblue", label="Monthly net profit")
        ax.axhline(0, color="grey", linestyle="--", linewidth=1)
        if math.isfinite(break_even):
            ax.axvline(break_even, color="red", linestyle=":", label=f"Break-even ({break_even:.1f} orders/day)")

        scenarios = (
            ("Low", float(pred["orders_low"]), "orange"),
            ("Base", base, "green"),
            ("High", float(pred["orders_high"]), "purple"),
        )
        for label, value, color in scenarios:
            ax.scatter(
                [value],
                [monthly_net_profit_at(project, value)],
                color=color,
                zorder=3,
                label=f"{label} scenario ({value:.1f} orders/day)",
            )

        ax.set_xlabel("Average daily orders")
        ax.set_ylabel("Monthly net profit")
        ax.set_title(f"Break-even analysis: {project.name}")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)

        path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
        fig.tight_layout()
        fig.savefig(path, dpi=120)
    finally:
        plt.close(fig)
    return path


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a Markdown feasibility report (text and tables only) and return its path."""
    results = _complete_results(project, analysis_results)
    prediction = predict_daily_orders(project)
    try:
        save_break_even_chart(project, results, prediction)
    except Exception:  # the chart is auxiliary; the report must still be produced
        pass

    base_orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    ranking = [(str(name), float(value)) for name, value in results["sensitivity_analysis"]]
    curves = results.get("fluctuation_curves", prediction["fluctuation_curves"])

    top_names = {name for name, _ in ranking[:KEY_FACTOR_COUNT]}
    swing_by_name = dict(ranking)
    key_factors = [
        (name, swing_by_name[name]) for name in SENSITIVITY_FACTORS if name in top_names
    ]

    if math.isfinite(break_even) and base_orders > 0:
        safety = (base_orders - break_even) / base_orders
        safety_text = f"{safety:.2%}"
    else:
        safety_text = "N/A"

    lines: list[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(
        f"This report evaluates the feasibility of the satellite store '{project.name}' "
        "based on order volume forecasting, cost structure and profit analysis."
    )
    lines.append("")

    lines.append("## 1. Project Information")
    lines.append("")
    lines += _table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Longitude / Latitude", f"{project.longitude:.4f} / {project.latitude:.4f}"],
            ["List item price", _fmt_money(project.avg_item_price)],
            ["Platform subsidy rate", f"{project.platform_subsidy_rate:.2%}"],
            ["Price elasticity coefficient", f"{project.price_elasticity:.2f}"],
            ["Category influence factor", f"{project.category_influence_factor:.2f}"],
        ],
    )
    lines.append("")
    lines.append("### Category composition")
    lines.append("")
    lines += _table(
        ["Category", "Share"],
        [[name, f"{ratio:.2%}"] for name, ratio in project.categories.items()],
    )
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines += _table(
        ["Indicator", "Value"],
        [
            ["Average daily orders", f"{base_orders:.2f}"],
            ["Daily orders range (low - high)", f"{results['orders_low']:.2f} - {results['orders_high']:.2f}"],
            ["Customer unit price", _fmt_money(results["avg_item_price"])],
            ["Gross profit margin", f"{results['gross_profit_margin']:.2%}"],
            ["Monthly revenue", _fmt_money(results["monthly_revenue"])],
            ["Monthly net profit", _fmt_money(results["net_profit"])],
            ["Payback period (months)", _fmt_months(results["payback_period_months"])],
        ],
    )
    lines.append("")

    lines.append("## 3. Cost Structure")
    lines.append("")
    fixed = results["fixed_costs"]
    variable = results["variable_costs"]
    cost_rows = [[f"Fixed: {k}", _fmt_money(v)] for k, v in fixed.items()]
    cost_rows += [[f"Variable: {k}", _fmt_money(v)] for k, v in variable.items()]
    cost_rows.append(["Delivery subsidy income", _fmt_money(results.get("delivery_subsidy_income", 0.0))])
    lines += _table(["Cost item", "Monthly amount"], cost_rows)
    lines.append("")
    lines.append(
        f"Ingredient bulk-purchase tier multiplier applied: "
        f"{results.get('ingredient_tier_multiplier', 1.0):.2f}."
    )
    lines.append("")

    lines.append("## 4. Break-even Analysis")
    lines.append("")
    lines.append(
        f"The break-even average daily order volume is {_fmt_number(break_even)} orders per day, "
        f"compared with a predicted {base_orders:.2f} orders per day."
    )
    lines.append("")
    lines += _table(
        ["Metric", "Value"],
        [
            ["Break-even average daily orders", _fmt_number(break_even)],
            ["Predicted average daily orders", f"{base_orders:.2f}"],
            ["Safety margin above break-even", safety_text],
            ["Monthly fixed costs", _fmt_money(results["monthly_fixed_costs"])],
            ["Contribution per order", _fmt_money(results["contribution_per_order"])],
        ],
    )
    lines.append("")

    lines.append("## 5. Sensitivity Ranking")
    lines.append("")
    lines.append(
        f"Each factor was varied by ±{SENSITIVITY_STEP:.0%}; the impact is the swing in monthly net profit."
    )
    lines.append("")
    lines += _table(
        ["Rank", "Factor", "Net profit swing"],
        [[str(rank), name, _fmt_money(value)] for rank, (name, value) in enumerate(ranking, start=1)],
    )
    lines.append("")
    lines.append("### Key profitability factors (in parameter entry order)")
    lines.append("")
    lines += _table(
        ["Factor", "Net profit swing"],
        [[name, _fmt_money(value)] for name, value in key_factors],
    )
    lines.append("")

    lines.append("## 6. Order Fluctuation by Period")
    lines.append("")
    lines += _table(
        ["Period", "Expected daily orders"],
        [
            ["Weekday", f"{float(curves.get('weekday', base_orders)):.2f}"],
            ["Weekend", f"{float(curves.get('weekend', base_orders)):.2f}"],
            ["Holiday", f"{float(curves.get('holiday', base_orders)):.2f}"],
        ],
    )
    lines.append("")

    lines.append("## 7. Improvement Suggestions")
    lines.append("")
    lines += _table(
        ["No.", "Suggestion"],
        [[str(index), suggestion] for index, suggestion in enumerate(results["suggestions"], start=1)],
    )
    lines.append("")

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
