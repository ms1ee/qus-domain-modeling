"""Markdown feasibility report and break-even chart generation.

The Markdown output contains only headings, plain text paragraphs and tables
(no lists, no images, no charts).
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

from ..core.project_models import Project, validate_project
from ..analysis.prediction_engine import predict_daily_orders
from ..analysis.cost_analyzer import (
    DAYS_PER_MONTH,
    SENSITIVITY_FACTORS,
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
TOP_FACTOR_COUNT = 5

REQUIRED_ANALYSIS_KEYS: Tuple[str, ...] = (
    "predicted_daily_orders",
    "avg_item_price",
    "gross_profit_margin",
    "net_profit",
    "payback_period_months",
    "net_profit_margin",
    "contribution_per_order",
    "monthly_fixed_costs",
    "break_even_monthly_orders",
    "break_even_daily_orders",
    "safety_margin",
    "fixed_cost_breakdown",
    "unit_cost_breakdown",
    "category_contribution",
)

DETAIL_KEYS: Tuple[Tuple[str, str], ...] = (
    ("predicted_daily_orders", "Predicted daily orders"),
    ("monthly_orders", "Monthly orders"),
    ("avg_item_price", "Customer unit price"),
    ("original_avg_item_price", "Original average item price"),
    ("monthly_revenue", "Monthly revenue"),
    ("gross_profit", "Gross profit (monthly)"),
    ("gross_profit_margin", "Gross profit margin"),
    ("net_profit", "Net profit (monthly)"),
    ("net_profit_margin", "Net profit margin"),
    ("payback_period_months", "Payback period (months)"),
    ("monthly_variable_costs", "Monthly variable costs"),
    ("monthly_fixed_costs", "Monthly fixed costs"),
    ("contribution_per_order", "Contribution per order"),
    ("break_even_monthly_orders", "Break-even monthly orders"),
    ("break_even_daily_orders", "Break-even daily orders"),
    ("safety_margin", "Safety margin"),
    ("ingredient_discount", "Ingredient discount"),
    ("delivery_rebate", "Delivery rebate"),
)


def _finite(value: float) -> bool:
    return math.isfinite(float(value))


def _num(value: float, unreachable: str = "Not reachable") -> str:
    """Plain two-decimal number (no thousands separators); text if not finite."""
    if not _finite(value):
        return unreachable
    return f"{float(value):.2f}"


def _pct(value: float) -> str:
    return f"{float(value) * 100:.2f}%"


def _raw(value: float) -> str:
    return repr(float(value))


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(c).replace("\n", " ") for c in row) + " |")
    return lines


def _entry_order_index() -> Dict[str, int]:
    return {name: idx for idx, name in enumerate(SENSITIVITY_FACTORS)}


def _draw_break_even_chart(results: dict, path: Path, title: str) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    contribution = float(results["contribution_per_order"])
    fixed = float(results["monthly_fixed_costs"])
    daily = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    upper = max(daily * 2.0, 10.0)
    if _finite(break_even):
        upper = max(upper, break_even * 2.0)
    xs = [upper * i / 100.0 for i in range(101)]

    fig, ax = plt.subplots(figsize=(8, 5))
    scenarios = (
        ("Unit contribution -10%", 0.9, "tab:red"),
        ("Base case", 1.0, "tab:blue"),
        ("Unit contribution +10%", 1.1, "tab:green"),
    )
    for label, factor, color in scenarios:
        unit = contribution * factor
        ys = [x * DAYS_PER_MONTH * unit - fixed for x in xs]
        ax.plot(xs, ys, label=label, color=color)
        if unit > 0:
            be = fixed / (unit * DAYS_PER_MONTH)
            ax.plot([be], [0.0], marker="o", color=color)
            ax.annotate(
                f"BE {be:.1f}",
                (be, 0.0),
                textcoords="offset points",
                xytext=(5, 8),
                fontsize=8,
                color=color,
            )

    ax.axhline(0.0, color="grey", linewidth=0.8)
    ax.axvline(daily, color="black", linestyle="--", label=f"Predicted orders {daily:.1f}")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit")
    ax.set_title(f"Break-even analysis: {title}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _top_factors_entry_order(ranking: Sequence[Tuple[str, float]]) -> List[Tuple[str, float]]:
    top = sorted(ranking, key=lambda item: abs(item[1]), reverse=True)[:TOP_FACTOR_COUNT]
    order = _entry_order_index()
    return sorted(top, key=lambda item: order.get(item[0], len(order)))


def _feasibility_verdict(results: dict) -> str:
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    if net > 0 and _finite(payback) and payback <= 24.0:
        return "Feasible: the store is profitable and pays back within 24 months."
    if net > 0:
        return "Conditionally feasible: the store is profitable but the payback period is long or unknown."
    return "Not feasible under the current assumptions: monthly net profit is not positive."


def _build_markdown(project: Project, results: dict) -> str:
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("## 1. Basic Information")
    add("")
    lines.extend(
        _table(
            ["Item", "Value"],
            [
                ["City", project.city],
                ["Region", project.area],
                ["Business district type", project.business_circle_type],
                ["Longitude", f"{project.longitude:.6f}"],
                ["Latitude", f"{project.latitude:.6f}"],
            ],
        )
    )
    add("")
    add("### Category composition")
    add("")
    lines.extend(
        _table(
            ["Category", "Share"],
            [[cat, _pct(ratio)] for cat, ratio in project.categories.items()],
        )
    )
    add("")

    errors, warnings = validate_project(project)
    add("### Input validation")
    add("")
    if not errors and not warnings:
        add("All inputs passed range and consistency checks.")
        add("")
    else:
        rows = [["Error", msg] for msg in errors] + [["Warning", msg] for msg in warnings]
        lines.extend(_table(["Type", "Message"], rows))
        add("")

    add("## 2. Key Performance Indicators")
    add("")
    payback = float(results["payback_period_months"])
    if _finite(payback):
        payback_text = f"{payback:.2f} months"
    else:
        payback_text = "Never pays back"
    lines.extend(
        _table(
            ["Indicator", "Value"],
            [
                ["Average daily order volume", _num(results["predicted_daily_orders"])],
                ["Customer unit price", _num(results["avg_item_price"])],
                ["Gross profit margin", _pct(results["gross_profit_margin"])],
                ["Net profit (monthly)", _num(results["net_profit"])],
                ["Net profit margin", _pct(results["net_profit_margin"])],
                ["Payback period", payback_text],
            ],
        )
    )
    add("")
    add(f"Feasibility conclusion: {_feasibility_verdict(results)}")
    add("")

    add("## 3. Break-even Analysis")
    add("")
    lines.extend(
        _table(
            ["Metric", "Value"],
            [
                ["Contribution per order", _num(results["contribution_per_order"])],
                ["Monthly fixed costs", _num(results["monthly_fixed_costs"])],
                ["Break-even monthly orders", _num(results["break_even_monthly_orders"])],
                ["Break-even daily orders", _num(results["break_even_daily_orders"])],
                ["Predicted daily orders", _num(results["predicted_daily_orders"])],
                ["Safety margin", _pct(results["safety_margin"])],
            ],
        )
    )
    add("")

    ranking = list(results.get("sensitivity_analysis", []))
    impact_rank = {
        name: rank
        for rank, (name, _) in enumerate(
            sorted(ranking, key=lambda item: abs(item[1]), reverse=True), start=1
        )
    }
    impact_map = {name: float(value) for name, value in ranking}
    order = _entry_order_index()
    ordered_rows = sorted(ranking, key=lambda item: order.get(item[0], len(order)))

    add("## 4. Sensitivity Analysis")
    add("")
    add("Impact is the relative change in monthly net profit caused by a +10% change in each factor.")
    add("Rows are listed in the fixed parameter entry order; the Rank column gives the degree of impact.")
    add("")
    rows = []
    for factor, _impact in ordered_rows:
        impact = impact_map[factor]
        direction = "increase" if impact >= 0 else "decrease"
        rows.append(
            [
                str(impact_rank.get(factor, "-")),
                factor,
                f"{impact * 100:+.2f}%",
                _raw(impact),
                direction,
            ]
        )
    lines.extend(
        _table(["Rank", "Factor", "Impact on net profit", "Raw impact", "Direction"], rows)
    )
    add("")

    add("## 5. Key Factors Affecting Profitability")
    add("")
    add("The most influential factors by degree of impact, listed in the order the parameters are entered:")
    add("")
    key_rows = [
        [factor, f"{float(impact) * 100:+.2f}%"]
        for factor, impact in _top_factors_entry_order(ranking)
    ]
    lines.extend(_table(["Factor", "Net profit change for +10%"], key_rows))
    add("")

    add("## 6. Cost Structure")
    add("")
    fixed_rows = [
        [name.replace("_", " ").capitalize(), _num(value)]
        for name, value in results["fixed_cost_breakdown"].items()
    ]
    fixed_rows.append(["Total fixed costs", _num(results["monthly_fixed_costs"])])
    lines.extend(_table(["Fixed cost item (monthly)", "Amount"], fixed_rows))
    add("")
    unit_rows = [
        [name.replace("_", " ").capitalize(), _num(value)]
        for name, value in results["unit_cost_breakdown"].items()
    ]
    lines.extend(_table(["Variable cost item (per order)", "Amount"], unit_rows))
    add("")
    cat_rows = [
        [cat, _num(value)] for cat, value in results.get("category_contribution", {}).items()
    ]
    if cat_rows:
        add("### Contribution by category (per order)")
        add("")
        lines.extend(_table(["Category", "Contribution"], cat_rows))
        add("")

    add("## 7. Detailed Figures")
    add("")
    detail_rows = []
    for key, label in DETAIL_KEYS:
        if key in results:
            detail_rows.append([label, _raw(results[key])])
    lines.extend(_table(["Figure", "Full-precision value"], detail_rows))
    add("")

    add("## 8. Optimization Suggestions")
    add("")
    suggestion_rows = [
        [str(idx), text] for idx, text in enumerate(results.get("suggestions", []), start=1)
    ]
    lines.extend(_table(["No.", "Suggestion"], suggestion_rows))
    add("")

    return "\n".join(lines)


def _complete_results(project: Project, analysis_results: dict) -> dict:
    """Return a full results dict: caller-supplied values are kept, missing ones are recomputed."""
    results = dict(analysis_results)
    if any(key not in results for key in REQUIRED_ANALYSIS_KEYS):
        prediction = predict_daily_orders(project)
        computed = analyze_costs_and_profits(project, prediction)
        for key, value in computed.items():
            results.setdefault(key, value)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        extra = perform_sensitivity_analysis(project, results)
        for key, value in extra.items():
            results.setdefault(key, value)
    return results


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown, text and tables only) and the break-even chart.

    Returns the path of the written .md file as a string.
    """
    results = _complete_results(project, analysis_results)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _draw_break_even_chart(results, chart_path, project.name)

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    content = _build_markdown(project, results)
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write(content)
    return str(md_path)
