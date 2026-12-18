"""Markdown feasibility report generation with break-even and sensitivity charts."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _plot_break_even(results: Dict[str, Any], path: Path) -> None:
    price = float(results["customer_unit_price"])
    fixed = float(results["monthly_fixed_costs"])
    unit_var = float(results["unit_variable_cost"])
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    x_max = max(orders * 2.0, break_even * 2.0 if math.isfinite(break_even) else 0.0, 10.0)
    xs = [x_max * i / 100.0 for i in range(101)]
    revenue = [x * DAYS * price for x in xs]
    total_cost = [fixed + x * DAYS * unit_var for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Revenue", color="tab:blue")
    ax.plot(xs, total_cost, label="Total cost", color="tab:orange")
    ax.plot(xs, [fixed] * len(xs), linestyle="--", color="gray", label="Fixed cost")
    if math.isfinite(break_even):
        ax.scatter([break_even], [break_even * DAYS * price], color="red", zorder=5,
                   label=f"Break-even ({break_even:.1f} orders/day)")
    ax.scatter([orders], [orders * DAYS * price], marker="x", s=80, color="green", zorder=5,
               label=f"Forecast ({orders:.1f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title("Cost-Volume-Profit (Break-even) Analysis")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


DAYS = 30


def _plot_sensitivity(sensitivity: List[Any], path: Path) -> None:
    names = [str(item[0]) for item in sensitivity][::-1]
    values = [float(item[1]) for item in sensitivity][::-1]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(names, values, color="tab:purple")
    ax.set_xlabel("Monthly net profit swing for +/-10% change (CNY)")
    ax.set_title("Sensitivity Ranking")
    ax.grid(True, axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_demand(curves: List[Dict[str, Any]], path: Path) -> None:
    labels = [str(c["period_type"]) for c in curves]
    orders = [float(c["daily_orders"]) for c in curves]
    fig, ax = plt.subplots(figsize=(7, 4.5))
    bars = ax.bar(labels, orders, color=["tab:blue", "tab:green", "tab:red"][: len(labels)])
    for bar, value in zip(bars, orders):
        ax.annotate(f"{value:.1f}", (bar.get_x() + bar.get_width() / 2, value),
                    ha="center", va="bottom")
    ax.set_ylabel("Predicted daily orders")
    ax.set_title("Demand Curves by Period (STL-style decomposition)")
    ax.grid(True, axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _fmt_number(value: Any, digits: int = 2) -> str:
    value = float(value)
    if math.isinf(value):
        return "Not reachable"
    return f"{value:,.{digits}f}"


def _fmt_payback(value: Any) -> str:
    value = float(value)
    if math.isinf(value):
        return "Never (no positive net profit)"
    return f"{value:.1f} months"


def _table(headers: List[str], rows: List[List[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return lines


def _build_markdown(project: Any, results: Dict[str, Any], break_chart: str,
                    sens_chart: str, demand_chart: str) -> str:
    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"_Generated at {datetime.now():%Y-%m-%d %H:%M:%S}_")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines += _table(
        ["Item", "Value"],
        [
            ["City", str(project.city)],
            ["Region", str(project.area)],
            ["Business district type", str(project.business_circle_type)],
            ["Longitude / Latitude", f"{project.longitude:.5f} / {project.latitude:.5f}"],
            ["Platform subsidy rate", f"{float(getattr(project, 'subsidy_rate', 0.05)):.1%}"],
            ["Price elasticity", f"{float(getattr(project, 'price_elasticity', 1.5)):.2f}"],
        ],
    )
    lines.append("")
    lines.append("### Category composition")
    lines.append("")
    lines += _table(
        ["Category", "Proportion", "Influence factor"],
        [
            [name, f"{prop:.1%}",
             f"{float(getattr(project, 'category_influence', {}).get(name, 1.0)):.2f}"]
            for name, prop in project.categories.items()
        ],
    )
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    kpi_rows: List[List[str]] = []
    for kpi in results.get("kpis", []):
        name = str(kpi["name"])
        if name == "Payback period":
            text = _fmt_payback(kpi["value"])
        else:
            text = _fmt_number(kpi["value"])
        kpi_rows.append([name, text, str(kpi["unit"])])
    lines += _table(["KPI", "Value", "Unit"], kpi_rows)
    lines.append("")

    lines.append("## 3. Cost Structure")
    lines.append("")
    cost_rows = []
    for key, value in results.get("variable_costs", {}).items():
        cost_rows.append([f"Variable: {key}", _fmt_number(value)])
    for key, value in results.get("fixed_costs", {}).items():
        cost_rows.append([f"Fixed: {key}", _fmt_number(value)])
    cost_rows.append(["Unit variable cost per order", _fmt_number(results["unit_variable_cost"])])
    cost_rows.append(["Unit contribution per order", _fmt_number(results["unit_contribution"])])
    cost_rows.append(["Contribution margin rate", f"{float(results['contribution_margin_rate']):.1f}%"])
    cost_rows.append(["Ingredient tier discount", f"{float(results['ingredient_tier_discount']):.1%}"])
    lines += _table(["Cost item", "Amount (CNY / month unless stated)"], cost_rows)
    lines.append("")

    lines.append("## 4. Break-even (Cost-Volume-Profit) Analysis")
    lines.append("")
    lines.append(f"![Break-even chart]({break_chart})")
    lines.append("")
    scenario_rows = [
        [str(s["scenario_name"]), _fmt_number(s["unit_price"]),
         _fmt_number(s["unit_contribution"]), _fmt_number(s["break_even_daily_orders"], 1)]
        for s in results.get("break_even_scenarios", [])
    ]
    lines += _table(["Scenario", "Unit price", "Unit contribution", "Break-even orders/day"], scenario_rows)
    lines.append("")

    lines.append("## 5. Sensitivity Ranking")
    lines.append("")
    lines.append(f"![Sensitivity chart]({sens_chart})")
    lines.append("")
    sens_rows = [
        [str(i + 1), str(name), _fmt_number(swing)]
        for i, (name, swing) in enumerate(results.get("sensitivity_analysis", []))
    ]
    lines += _table(["Rank", "Factor", "Monthly net profit swing (CNY)"], sens_rows)
    lines.append("")
    top = results.get("sensitivity_analysis", [])[:3]
    lines.append("### Key factors affecting profitability")
    lines.append("")
    for name, swing in top:
        lines.append(f"- **{name}**: swing of {_fmt_number(swing)} CNY per month for a +/-10% change")
    lines.append("")

    lines.append("## 6. Demand Curves")
    lines.append("")
    lines.append(f"![Demand chart]({demand_chart})")
    lines.append("")
    demand_rows = [
        [str(c["period_type"]), f"{float(c['multiplier']):.3f}", _fmt_number(c["daily_orders"], 1)]
        for c in results.get("demand_curves", [])
    ]
    lines += _table(["Period", "Multiplier", "Predicted orders/day"], demand_rows)
    lines.append("")
    lines.append(f"Decomposition method: {results['demand_curves'][0]['decomposition_method']}"
                 if results.get("demand_curves") else "")
    lines.append("")

    lines.append("## 7. Improvement Suggestions")
    lines.append("")
    for i, text in enumerate(results.get("suggestions", []), start=1):
        lines.append(f"{i}. {text}")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Any, analysis_results: dict) -> str:
    """Write a Markdown feasibility report plus charts and return the report path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        from ..analysis.cost_analyzer import perform_sensitivity_analysis

        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    break_chart = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    sens_chart = EVALUATION_DIR / f"{project.name}_sensitivity_chart.png"
    demand_chart = EVALUATION_DIR / f"{project.name}_demand_chart.png"
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    _plot_break_even(results, break_chart)
    _plot_sensitivity(results.get("sensitivity_analysis", []), sens_chart)
    if results.get("demand_curves"):
        _plot_demand(results["demand_curves"], demand_chart)

    markdown = _build_markdown(
        project,
        results,
        break_chart=break_chart.name,
        sens_chart=sens_chart.name,
        demand_chart=demand_chart.name,
    )
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
