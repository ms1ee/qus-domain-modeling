"""Feasibility analysis reports (Markdown) and break-even charts."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import DAYS_PER_MONTH, perform_sensitivity_analysis  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _payback_text(months: float) -> str:
    if months < 0:
        return "Not recoverable"
    return f"{months:.1f} months"


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def render_break_even_chart(project: Any, analysis_results: Mapping[str, Any]) -> Path:
    """Draw monthly net profit versus daily orders for each break-even scenario."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"

    predicted = float(analysis_results.get("predicted_daily_orders", 0.0))
    scenarios = list(analysis_results.get("break_even_scenarios", []))

    candidates = [predicted * 2.0, 10.0]
    for scenario in scenarios:
        if scenario["break_even_daily_orders"] > 0:
            candidates.append(scenario["break_even_daily_orders"] * 2.0)
    x_max = max(candidates)
    steps = 100
    xs = [x_max * i / steps for i in range(steps + 1)]

    fig, ax = plt.subplots(figsize=(9, 6))
    for scenario in scenarios:
        contribution = float(scenario["unit_contribution"])
        fixed = float(scenario["monthly_fixed_cost"])
        ys = [contribution * DAYS_PER_MONTH * x - fixed for x in xs]
        line, = ax.plot(xs, ys, label=scenario["scenario"])
        break_even = float(scenario["break_even_daily_orders"])
        if break_even > 0:
            ax.scatter([break_even], [0.0], s=40, color=line.get_color(), zorder=5)
            ax.annotate(
                f"{break_even:.1f}",
                (break_even, 0.0),
                textcoords="offset points",
                xytext=(5, 8),
                fontsize=8,
            )

    ax.axhline(0.0, color="grey", linewidth=0.8)
    if predicted > 0:
        ax.axvline(predicted, color="black", linestyle=":", label=f"Predicted orders ({predicted:.1f}/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _build_markdown(project: Any, results: Mapping[str, Any], chart_name: str) -> str:
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}")
    add("")

    add("## 1. Store Profile")
    add("")
    lines.extend(
        _table(
            ["Item", "Value"],
            [
                ("City", project.city),
                ("Region", project.area),
                ("Business district type", project.business_circle_type),
                ("Coordinates (lon, lat)", f"{project.longitude:.6f}, {project.latitude:.6f}"),
                ("Platform subsidy rate", f"{project.subsidy_rate:.1%}"),
                ("Price elasticity", f"{project.price_elasticity:.2f}"),
            ],
        )
    )
    add("")
    add("Category composition:")
    add("")
    for name, ratio in project.categories.items():
        influence = project.category_influence.get(name, 1.0)
        add(f"- {name}: {ratio:.1%} (influence factor {influence:.2f})")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    payback = float(results["payback_period_months"])
    break_even = float(results["break_even_daily_orders"])
    lines.extend(
        _table(
            ["Indicator", "Value"],
            [
                ("Average daily orders", f"{results['predicted_daily_orders']:.1f} orders/day"),
                ("Customer unit price", f"{_money(results['avg_item_price'])} CNY"),
                ("Gross profit margin", f"{results['gross_profit_margin']:.1%}"),
                ("Monthly net profit", f"{_money(results['net_profit'])} CNY"),
                ("Payback period", _payback_text(payback)),
                (
                    "Break-even daily orders",
                    f"{break_even:.1f} orders/day" if break_even > 0 else "Not reachable",
                ),
                ("Unit contribution", f"{_money(results['unit_contribution'])} CNY"),
                ("Monthly revenue", f"{_money(results['monthly_revenue'])} CNY"),
            ],
        )
    )
    add("")

    add("## 3. Cost Structure")
    add("")
    structure = results.get("cost_structure", {})
    fixed = structure.get("fixed", {})
    variable = structure.get("variable", {})
    rows = [("Fixed", label, _money(value)) for label, value in fixed.items()]
    rows += [("Variable", label, _money(value)) for label, value in variable.items()]
    lines.extend(_table(["Type", "Cost item", "Monthly amount (CNY)"], rows))
    add("")
    add(f"- Ingredient bulk discount applied: {results.get('ingredient_discount_rate', 0.0):.1%}")
    add(f"- Delivery subsidy commission reduction applied: {results.get('delivery_subsidy_rate', 0.0):.1%}")
    add(f"- Rent-to-revenue ratio: {results.get('rent_to_revenue_ratio', 0.0):.1%}")
    add("")
    add("Contribution by category (monthly):")
    add("")
    contributions = results.get("category_contributions", {})
    lines.extend(
        _table(
            ["Category", "Share", "Unit contribution (CNY)", "Monthly contribution (CNY)"],
            [
                (
                    name,
                    f"{info['proportion']:.1%}",
                    _money(info["unit_contribution"]),
                    _money(info["monthly_contribution"]),
                )
                for name, info in contributions.items()
            ],
        )
    )
    add("")

    add("## 4. Break-even Analysis")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")
    lines.extend(
        _table(
            ["Scenario", "Unit price (CNY)", "Unit contribution (CNY)", "Monthly fixed cost (CNY)", "Break-even orders/day"],
            [
                (
                    scen["scenario"],
                    _money(scen["unit_price"]),
                    _money(scen["unit_contribution"]),
                    _money(scen["monthly_fixed_cost"]),
                    f"{scen['break_even_daily_orders']:.1f}" if scen["break_even_daily_orders"] > 0 else "Not reachable",
                )
                for scen in results.get("break_even_scenarios", [])
            ],
        )
    )
    add("")

    add("## 5. Sensitivity Ranking")
    add("")
    lines.extend(
        _table(
            ["Rank", "Factor", "Net profit impact per 10% change (CNY/month)"],
            [
                (rank, name, _money(value))
                for rank, (name, value) in enumerate(results.get("sensitivity_analysis", []), start=1)
            ],
        )
    )
    add("")

    add("## 6. Suggestions")
    add("")
    for suggestion in results.get("suggestions", []):
        add(f"- {suggestion}")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Any, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report (Markdown) and break-even chart; return the report path.

    ``analysis_results`` is the dictionary returned by ``analyze_costs_and_profits``,
    optionally merged with the output of ``perform_sensitivity_analysis``.
    """
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = render_break_even_chart(project, results)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    content = _build_markdown(project, results, chart_path.name)
    report_path.write_text(content, encoding="utf-8")
    return str(report_path)
