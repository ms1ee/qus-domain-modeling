"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    FACTOR_LABELS,
    NEVER_PAYBACK_MONTHS,
    SENSITIVITY_FACTORS,
    analyze_costs_and_profits,
    build_break_even_curve,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402


EVALUATION_DIR: Path = Path(__file__).resolve().parents[3] / "evaluation"
DAYS_PER_MONTH: int = 30
PAYBACK_HORIZON_MONTHS: float = 36.0

REQUIRED_RESULT_KEYS: tuple[str, ...] = (
    "predicted_daily_orders",
    "predicted_monthly_orders",
    "avg_item_price",
    "monthly_revenue",
    "gross_profit_margin",
    "net_profit",
    "net_profit_margin",
    "payback_period_months",
    "payback_within_horizon",
    "break_even_daily_orders",
    "safety_margin",
    "unit_contribution",
    "fixed_costs",
    "cost_breakdown",
)


def _md_table(headers: list[str], rows: list[list[object]]) -> list[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _money(value: float) -> str:
    return f"{float(value):,.2f}"


def _unit_price(results: dict) -> float:
    if "customer_unit_price" in results:
        return float(results["customer_unit_price"])
    return float(results["avg_item_price"])


def _complete_results(project: Project, analysis_results: dict) -> dict:
    """Fill in any missing analysis fields by re-running the analysis."""
    results = dict(analysis_results)
    if all(key in results for key in REQUIRED_RESULT_KEYS):
        return results

    daily = results.get("predicted_daily_orders")
    if daily is None:
        daily = predict_daily_orders(project)["predicted_daily_orders"]
    if "customer_unit_price" in results:
        price = float(results["customer_unit_price"])
    elif results.get("avg_item_price") is not None:
        price = float(results["avg_item_price"])
    else:
        price = float(project.avg_item_price)

    full = analyze_costs_and_profits(
        project,
        {"predicted_daily_orders": float(daily), "effective_unit_price": price},
    )
    return {**full, **results}


def save_break_even_chart(project: Project, results: dict) -> Path:
    """Draw revenue vs total cost across order volumes and save it as PNG."""
    curve = build_break_even_curve(project, results)
    xs = curve["daily_orders"]
    price = _unit_price(results)
    daily = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, curve["revenue"], label="Revenue", color="tab:blue")
    ax.plot(xs, curve["total_cost"], label="Total cost (incl. fixed costs)", color="tab:red")

    if break_even <= xs[-1]:
        be_revenue = break_even * DAYS_PER_MONTH * price
        ax.scatter([break_even], [be_revenue], color="black", zorder=5, label="Break-even point")
        ax.axvline(break_even, linestyle="--", color="gray")
    ax.axvline(daily, linestyle=":", color="green", label="Predicted daily orders")

    ax.set_title(f"Break-even analysis: {project.name} (daily figures, monthly money)")
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Monthly amount")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _sensitivity_map(results: dict) -> dict[str, float]:
    return {str(name): float(value) for name, value in results["sensitivity_analysis"]}


def _build_markdown(project: Project, results: dict) -> str:
    lines: list[str] = []
    payback = float(results["payback_period_months"])
    within = bool(results.get("payback_within_horizon", payback < NEVER_PAYBACK_MONTHS))
    payback_text = f"{payback:.1f}" if within else "Not paid back (no positive net profit)"
    breakdown = results["cost_breakdown"]
    revenue = float(results["monthly_revenue"])

    lines += [f"# Feasibility Analysis Report: {project.name}", ""]

    lines += ["## 1. Project Overview", ""]
    lines += _md_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Longitude / Latitude", f"{project.longitude:.4f} / {project.latitude:.4f}"],
            ["Initial investment", _money(project.initial_investment)],
            ["Daily passing customers", f"{project.daily_customers:,.0f}"],
            ["In-store conversion rate", f"{project.conversion_rate:.1%}"],
            ["List average item price", _money(project.avg_item_price)],
        ],
    )
    lines.append("")

    lines += ["## 2. Category Composition", ""]
    lines += _md_table(
        ["Category", "Share of sales"],
        [[name, f"{ratio:.1%}"] for name, ratio in project.categories.items()],
    )
    lines.append("")

    lines += ["## 3. Key Performance Indicators", ""]
    lines += _md_table(
        ["Indicator", "Value"],
        [
            ["Average daily orders", f"{results['predicted_daily_orders']:,.1f}"],
            ["Average monthly orders", f"{results['predicted_monthly_orders']:,.0f}"],
            ["Customer unit price (after subsidy)", _money(_unit_price(results))],
            ["Monthly revenue", _money(revenue)],
            ["Gross profit margin", f"{results['gross_profit_margin']:.1%}"],
            ["Monthly net profit", _money(results["net_profit"])],
            ["Net profit margin", f"{results['net_profit_margin']:.1%}"],
            ["Payback period (months)", payback_text],
        ],
    )
    lines.append("")

    lines += ["## 4. Cost Structure", ""]
    cost_rows: list[list[object]] = []
    labels = [
        ("ingredient", "Ingredients", "Variable"),
        ("packaging", "Packaging", "Variable"),
        ("commission", "Commission", "Variable"),
        ("platform_fee", "Platform fee", "Variable"),
        ("rent", "Rent", "Fixed"),
        ("labor", "Core personnel salaries", "Fixed"),
        ("marketing", "Promotional expenses", "Fixed"),
        ("depreciation", "Equipment depreciation", "Fixed"),
    ]
    for key, label, kind in labels:
        amount = float(breakdown.get(key, 0.0))
        share = amount / revenue if revenue > 0 else 0.0
        cost_rows.append([label, kind, _money(amount), f"{share:.1%}"])
    lines += _md_table(["Cost item", "Type", "Monthly amount", "Share of revenue"], cost_rows)
    lines += [
        "",
        f"Ingredient bulk discount applied: {float(results.get('ingredient_discount', 0.0)):.0%}. "
        f"Platform fee rate applied: {float(results.get('platform_fee_rate_applied', 0.0)):.2%}.",
        "",
    ]

    lines += ["## 5. Break-even Analysis", ""]
    lines += _md_table(
        ["Metric", "Value"],
        [
            ["Break-even daily orders", f"{float(results['break_even_daily_orders']):,.1f}"],
            ["Predicted daily orders", f"{float(results['predicted_daily_orders']):,.1f}"],
            ["Safety margin", f"{float(results['safety_margin']):.1%}"],
            ["Unit contribution per order", _money(results["unit_contribution"])],
            ["Monthly fixed costs", _money(results["fixed_costs"])],
        ],
    )
    lines.append("")

    curve = build_break_even_curve(project, results)
    count = len(curve["daily_orders"]) - 1
    sample_indices = sorted({0, count // 4, count // 2, (3 * count) // 4, count})
    scenario_rows = []
    for index in sample_indices:
        orders = curve["daily_orders"][index]
        rev = curve["revenue"][index]
        cost = curve["total_cost"][index]
        scenario_rows.append([f"{orders:,.1f}", _money(rev), _money(cost), _money(rev - cost)])
    lines += ["Order volume scenarios (monthly amounts):", ""]
    lines += _md_table(
        ["Daily orders", "Monthly revenue", "Monthly total cost", "Monthly profit"],
        scenario_rows,
    )
    lines.append("")

    lines += ["## 6. Sensitivity Analysis: Key Profitability Factors (10% change impact)", ""]
    impacts = _sensitivity_map(results)
    ranking = [name for name, _ in sorted(impacts.items(), key=lambda item: item[1], reverse=True)]
    factor_rows = []
    for factor in SENSITIVITY_FACTORS:
        if factor not in impacts:
            continue
        factor_rows.append(
            [
                FACTOR_LABELS.get(factor, factor),
                _money(impacts[factor]),
                ranking.index(factor) + 1,
            ]
        )
    lines += _md_table(
        ["Factor (listed in input order)", "Sensitivity impact on monthly net profit", "Sensitivity rank"],
        factor_rows,
    )
    lines.append("")

    lines += ["## 7. Operational Improvement Suggestions", ""]
    for number, suggestion in enumerate(results.get("suggestions", []), start=1):
        lines.append(f"{number}. {suggestion}")
    lines.append("")

    feasible = float(results["net_profit"]) > 0 and within and payback <= PAYBACK_HORIZON_MONTHS
    lines += ["## 8. Conclusion", ""]
    if feasible:
        lines.append(
            f"The store is financially feasible under current assumptions: monthly net profit is "
            f"{_money(results['net_profit'])} and the payback period is {payback:.1f} months "
            f"(within a {PAYBACK_HORIZON_MONTHS:.0f}-month horizon)."
        )
    else:
        lines.append(
            "The store is not yet financially feasible under current assumptions. Address the "
            "suggestions above and re-run the analysis before committing capital."
        )
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Generate the Markdown feasibility report and the break-even chart.

    The report contains text and tables only; break-even results are given
    as numbers. The chart PNG is written to
    ``EVALUATION_DIR / f"{project.name}_break_even_chart.png"``.

    Returns:
        The path of the written .md file, as a string.
    """
    results = _complete_results(project, analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    save_break_even_chart(project, results)
    markdown = _build_markdown(project, results)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    path.write_text(markdown, encoding="utf-8")
    return str(path)
