"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
KEY_FACTOR_COUNT = 5
MIN_KEY_FACTORS = 3


def _is_finite(value: Any) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def _money(value: Any) -> str:
    return f"{value:,.2f}" if _is_finite(value) else "N/A"


def _pct(value: Any) -> str:
    return f"{value * 100:.2f}%" if _is_finite(value) else "N/A"


def _months(value: Any) -> str:
    return f"{value:.1f} months" if _is_finite(value) else "Not paid back"


def _table(headers: List[str], rows: List[List[Any]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _write_break_even_chart(project: Any, results: Dict[str, Any]) -> Path:
    scenarios = results.get("break_even_scenarios", []) or []
    fig, ax = plt.subplots(figsize=(8, 5))
    if scenarios:
        xs = [s[0] for s in scenarios]
        ys = [s[1] for s in scenarios]
        ax.plot(xs, ys, marker="o", color="#1f77b4", label="Monthly net profit")
    ax.axhline(0.0, color="grey", linestyle="--", linewidth=1)

    break_even = results.get("break_even_daily_orders")
    if _is_finite(break_even):
        ax.axvline(break_even, color="red", linestyle=":",
                   label=f"Break-even: {break_even:.1f} orders/day")
    current = results.get("predicted_daily_orders")
    if _is_finite(current):
        ax.axvline(current, color="green", linestyle="-.",
                   label=f"Forecast: {current:.1f} orders/day")

    ax.set_title(f"{project.name} - break-even analysis")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit (CNY)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def generate_md_report(project, analysis_results) -> str:
    """Write a Markdown feasibility report (text and tables only) and return its path.

    The break-even chart is written separately to EVALUATION_DIR as a PNG file.
    """
    results: Dict[str, Any] = dict(analysis_results or {})
    if "break_even_scenarios" not in results or "gross_profit_margin" not in results:
        full = analyze_costs_and_profits(project, results)
        results = {**full, **results}
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    sensitivity = [(str(name), float(value)) for name, value in results["sensitivity_analysis"]]
    ranking = sorted(sensitivity, key=lambda item: item[1], reverse=True)
    key_count = max(MIN_KEY_FACTORS, min(KEY_FACTOR_COUNT, len(ranking)))
    key_names = {name for name, _ in ranking[:key_count]}
    key_factors = [(name, value) for name, value in sensitivity if name in key_names]

    _write_break_even_chart(project, results)

    daily = results.get("predicted_daily_orders", 0.0)
    break_even = results.get("break_even_daily_orders", float("inf"))
    if _is_finite(break_even) and _is_finite(daily) and daily > 0:
        safety = f"{(daily - break_even) / daily:.1%}"
    else:
        safety = "N/A"

    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {__import__('datetime').datetime.now().isoformat(timespec='seconds')}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines.extend(_table(["Item", "Value"], [
        ["Store name", project.name],
        ["City", project.city],
        ["Region", project.area],
        ["Business district type", project.business_circle_type],
        ["Longitude", f"{project.longitude:.6f}"],
        ["Latitude", f"{project.latitude:.6f}"],
    ]))
    lines.append("")

    lines.append("## 2. Category Structure")
    lines.append("")
    lines.extend(_table(["Category", "Proportion"],
                        [[name, f"{ratio:.1%}"] for name, ratio in project.categories.items()]))
    lines.append("")

    lines.append("## 3. Key Performance Indicators")
    lines.append("")
    lines.extend(_table(["KPI", "Value"], [
        ["Average daily orders", f"{daily:,.1f}"],
        ["Customer unit price (CNY)", _money(results.get("avg_item_price"))],
        ["Gross profit margin", _pct(results.get("gross_profit_margin"))],
        ["Net profit (CNY per month)", _money(results.get("net_profit"))],
        ["Payback period", _months(results.get("payback_period_months"))],
    ]))
    lines.append("")

    lines.append("## 4. Cost Structure (CNY per month)")
    lines.append("")
    lines.append("### Fixed costs")
    lines.append("")
    lines.extend(_table(["Item", "Monthly amount"], [
        ["Rent", _money(results.get("rent_monthly", 0.0))],
        ["Core personnel salaries", _money(results.get("labor_monthly", 0.0))],
        ["Marketing and promotion", _money(results.get("marketing_monthly", 0.0))],
        ["Equipment depreciation", _money(results.get("depreciation_monthly", 0.0))],
        ["**Total fixed costs**", _money(results.get("fixed_costs_monthly", 0.0))],
    ]))
    lines.append("")
    lines.append("### Variable costs")
    lines.append("")
    lines.extend(_table(["Item", "Monthly amount"], [
        ["Ingredients", _money(results.get("ingredient_cost_monthly", 0.0))],
        ["Packaging", _money(results.get("packaging_cost_monthly", 0.0))],
        ["Platform commission", _money(results.get("commission_monthly", 0.0))],
        ["Platform fees", _money(results.get("platform_fee_monthly", 0.0))],
        ["**Total variable costs**", _money(results.get("variable_costs_monthly", 0.0))],
    ]))
    lines.append("")

    lines.append("## 5. Break-even Analysis")
    lines.append("")
    lines.extend(_table(["Metric", "Value"], [
        ["Contribution per order (CNY)", _money(results.get("contribution_per_order"))],
        ["Contribution margin ratio", _pct(results.get("contribution_margin_ratio"))],
        ["Break-even orders per month", _number_text(results.get("break_even_monthly_orders"))],
        ["Break-even orders per day", _number_text(break_even)],
        ["Forecast orders per day", f"{daily:,.1f}"],
        ["Safety margin", safety],
    ]))
    lines.append("")
    lines.append("### Profit under different order volume scenarios")
    lines.append("")
    lines.extend(_table(["Daily orders", "Monthly net profit (CNY)"],
                        [[f"{volume:,.1f}", _money(profit)]
                         for volume, profit in results.get("break_even_scenarios", [])]))
    lines.append("")

    lines.append("## 6. Sensitivity Ranking (by impact on monthly net profit)")
    lines.append("")
    lines.extend(_table(["Rank", "Parameter", "Impact (CNY per month, +/-10% swing)"],
                        [[i + 1, name, _money(value)] for i, (name, value) in enumerate(ranking)]))
    lines.append("")

    lines.append("## 7. Key Factors Affecting Profitability (in parameter entry order)")
    lines.append("")
    lines.extend(_table(["#", "Parameter", "Impact (CNY per month, +/-10% swing)"],
                        [[i + 1, name, _money(value)] for i, (name, value) in enumerate(key_factors)]))
    lines.append("")

    lines.append("## 8. Improvement Suggestions")
    lines.append("")
    for i, suggestion in enumerate(results.get("suggestions", []), start=1):
        lines.append(f"{i}. {suggestion}")
    lines.append("")

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return str(md_path)


def _number_text(value: Any) -> str:
    return f"{value:,.1f}" if _is_finite(value) else "Not reachable"
