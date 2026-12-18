"""Feasibility report (Markdown) and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    OPERATING_DAYS_PER_MONTH,
    PAYBACK_BENCHMARK_MONTHS,
    perform_sensitivity_analysis,
)

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _fmt_months(value: float) -> str:
    if not math.isfinite(value):
        return "Never (no positive cash flow)"
    return f"{value:.1f} months"


def _fmt_orders(value: float) -> str:
    if not math.isfinite(value):
        return "Not reachable (non-positive unit contribution)"
    return f"{value:.1f} orders/day"


def _table(headers: list[str], rows: list[tuple[Any, ...]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _draw_break_even_chart(project: Any, results: dict[str, Any], path: Path) -> None:
    days = OPERATING_DAYS_PER_MONTH
    price = float(results["avg_item_price"])
    subsidy = float(results["delivery_subsidy_per_order"])
    variable_per_order = float(results["variable_cost_per_order"])
    fixed_cost = float(results["monthly_fixed_cost"])
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    upper = max(orders * 2.0, 10.0)
    if math.isfinite(break_even):
        upper = max(upper, break_even * 1.3)
    steps = 100
    xs = [upper * i / steps for i in range(steps + 1)]
    revenue = [x * days * (price + subsidy) for x in xs]
    cost = [fixed_cost + x * days * variable_per_order for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, cost, label="Monthly total cost", color="tab:red")
    if math.isfinite(break_even):
        be_revenue = break_even * days * (price + subsidy)
        ax.axvline(break_even, linestyle="--", color="gray",
                   label=f"Break-even {break_even:.1f} orders/day")
        ax.scatter([break_even], [be_revenue], color="black", zorder=5)
    ax.axvline(orders, linestyle=":", color="green",
               label=f"Predicted {orders:.1f} orders/day")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis - {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _build_markdown(project: Any, results: dict[str, Any], chart_name: str) -> str:
    lines: list[str] = [
        f"# Feasibility Analysis Report - {project.name}",
        "",
        f"_Generated at {datetime.now():%Y-%m-%d %H:%M:%S}_",
        "",
        "## 1. Store Profile",
        "",
    ]
    lines += _table(
        ["Item", "Value"],
        [
            ("City", project.city),
            ("Region", project.area),
            ("Business district type", project.business_circle_type),
            ("Coordinates (lat, lon)", f"{project.latitude:.5f}, {project.longitude:.5f}"),
            ("Category mix", ", ".join(f"{k}: {v * 100:.1f}%" for k, v in project.categories.items())),
            ("Daily passing customers", f"{project.daily_customers:,.0f}"),
        ],
    )

    lines += ["", "## 2. Key Performance Indicators", ""]
    lines += _table(
        ["Indicator", "Value"],
        [
            ("Average daily orders", f"{results['predicted_daily_orders']:.1f}"),
            ("Customer unit price", f"{results['avg_item_price']:.2f}"),
            ("Gross profit margin", f"{results['gross_profit_margin'] * 100:.1f}%"),
            ("Monthly net profit", f"{results['net_profit']:,.2f}"),
            ("Payback period", _fmt_months(results["payback_period_months"])),
            ("Monthly revenue", f"{results['monthly_revenue']:,.2f}"),
        ],
    )

    lines += ["", "## 3. Cost Structure", ""]
    fixed = results["cost_structure"]["fixed"]
    variable = results["cost_structure"]["variable"]
    lines += _table(
        ["Cost item", "Type", "Monthly amount"],
        [
            ("Rent", "Fixed", f"{fixed['monthly_rent']:,.2f}"),
            ("Labor", "Fixed", f"{fixed['monthly_labor_cost']:,.2f}"),
            ("Marketing", "Fixed", f"{fixed['monthly_marketing_cost']:,.2f}"),
            ("Equipment depreciation", "Fixed", f"{fixed['equipment_depreciation']:,.2f}"),
            ("Ingredients", "Variable", f"{variable['ingredients']:,.2f}"),
            ("Packaging", "Variable", f"{variable['packaging']:,.2f}"),
            ("Commission", "Variable", f"{variable['commission']:,.2f}"),
            ("Platform fee", "Variable", f"{variable['platform_fee']:,.2f}"),
        ],
    )
    lines += [
        "",
        f"Ingredient discount applied: {results['ingredient_discount_rate'] * 100:.1f}%. "
        f"Delivery subsidy income: {results['delivery_subsidy_per_order']:.2f} per order.",
    ]

    lines += ["", "## 4. Break-even Analysis", ""]
    lines += _table(
        ["Indicator", "Value"],
        [
            ("Unit contribution per order", f"{results['unit_contribution']:.2f}"),
            ("Contribution margin ratio", f"{results['contribution_margin_ratio'] * 100:.1f}%"),
            ("Break-even orders", _fmt_orders(results["break_even_daily_orders"])),
            ("Break-even monthly revenue", (
                f"{results['break_even_monthly_revenue']:,.2f}"
                if math.isfinite(results["break_even_monthly_revenue"]) else "N/A"
            )),
        ],
    )
    lines += ["", f"![Break-even chart]({chart_name})"]

    lines += ["", "## 5. Sensitivity Ranking", ""]
    ranking = results.get("sensitivity_analysis", [])
    lines += _table(
        ["Rank", "Factor", "Net profit change for +10%"],
        [(idx + 1, name, f"{score:+.2f}%") for idx, (name, score) in enumerate(ranking)],
    )

    lines += ["", "## 6. Suggestions", ""]
    for suggestion in results.get("suggestions", []):
        lines.append(f"- {suggestion}")

    feasible = (
        results["net_profit"] > 0
        and math.isfinite(results["payback_period_months"])
        and results["payback_period_months"] <= PAYBACK_BENCHMARK_MONTHS
    )
    lines += ["", "## 7. Conclusion", ""]
    if feasible:
        lines.append(
            "The project is **feasible** under current assumptions: monthly net profit is "
            f"positive and payback is within {PAYBACK_BENCHMARK_MONTHS:.0f} months."
        )
    else:
        lines.append(
            "The project is **not yet recommended** under current assumptions: review the "
            "suggestions above before committing investment."
        )
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Any, analysis_results: dict[str, Any]) -> str:
    """Write the feasibility report (Markdown) and break-even chart.

    ``analysis_results`` is the dictionary from ``analyze_costs_and_profits``,
    optionally already merged with the sensitivity keys. The break-even chart is
    written to EVALUATION_DIR / f"{project.name}_break_even_chart.png".
    Returns the path of the written .md file as a string.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _draw_break_even_chart(project, results, chart_path)

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    content = _build_markdown(project, results, chart_path.name)
    md_path.write_text(content, encoding="utf-8")
    return str(md_path)
