"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

import math
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    SENSITIVITY_PARAMETERS,
    UNREACHABLE,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project  # noqa: E402
from ..core.validation import BENCHMARKS, benchmark_status, validate_project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
KEY_FACTOR_COUNT = 3


def _safe_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", str(name))


def _is_unreachable(value: float) -> bool:
    return math.isnan(value) or math.isinf(value) or value >= UNREACHABLE


def _num(value: float, digits: int = 2) -> str:
    if value is None:
        return "N/A"
    if _is_unreachable(value):
        return "Not reached"
    return f"{value:,.{digits}f}"


def _pct(value: float) -> str:
    if _is_unreachable(value):
        return "Not reached"
    return f"{value * 100:.2f}%"


def _md_table(headers: List[str], rows: List[List[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        cells = [str(cell).replace("|", "\\|") for cell in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _save_break_even_chart(project: Project, results: Dict[str, Any], path: Path) -> None:
    price = float(results["avg_item_price"])
    variable = float(results["variable_cost_per_order"])
    fixed_daily = float(results["fixed_costs_monthly"]) / DAYS_PER_MONTH
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    break_even_reachable = not _is_unreachable(break_even)

    upper = max(orders * 2.0, 10.0)
    if break_even_reachable:
        upper = max(upper, break_even * 1.5)
    xs = np.linspace(0.0, upper, 200)
    revenue = price * xs
    cost = fixed_daily + variable * xs

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Revenue")
    ax.plot(xs, cost, label="Total cost")
    ax.axvline(orders, color="grey", linestyle="--", label=f"Predicted orders ({orders:.1f}/day)")
    if break_even_reachable:
        ax.scatter([break_even], [price * break_even], color="red", zorder=5,
                   label=f"Break-even ({break_even:.1f}/day)")
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("CNY per day")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility analysis report as Markdown (text and tables only).

    The break-even chart is written separately as a PNG file. Returns the path
    of the written .md file.
    """
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    impacts: List[Tuple[str, float]] = [(str(n), float(v)) for n, v in results["sensitivity_analysis"]]
    # Sensitivity ranking: by degree of impact (descending).
    ranked = sorted(impacts, key=lambda item: item[1], reverse=True)
    # Key factors: top-impact parameters, listed in the fixed parameter entry order.
    top_names = {name for name, _ in ranked[:KEY_FACTOR_COUNT]}
    entry_index = {name: i for i, name in enumerate(SENSITIVITY_PARAMETERS)}
    key_factors = sorted(
        [(name, value) for name, value in impacts if name in top_names],
        key=lambda item: entry_index.get(item[0], len(entry_index)),
    )

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _save_break_even_chart(project, results, chart_path)

    errors, warnings = validate_project(project)
    generated_at = datetime.now().isoformat(timespec="seconds")
    sections: List[str] = []

    sections.append(f"# Feasibility Analysis Report: {project.name}\n\nGenerated at: {generated_at}")

    sections.append(
        "## 1. Store Profile\n\n"
        + _md_table(
            ["Item", "Value"],
            [
                ["Store name", project.name],
                ["City", project.city],
                ["Region / area", project.area],
                ["Business district type", project.business_circle_type],
                ["Longitude", f"{project.longitude}"],
                ["Latitude", f"{project.latitude}"],
                ["Average item price (CNY)", _num(project.avg_item_price)],
                ["Daily customers (exposure base)", _num(project.daily_customers, 0)],
                ["Initial investment (CNY)", _num(project.initial_investment, 0)],
            ],
        )
    )

    category_rows = [[name, _pct(ratio)] for name, ratio in project.categories.items()]
    sections.append("## 2. Category Composition\n\n" + _md_table(["Category", "Proportion"], category_rows))

    forecast_rows = [
        ["Predicted average daily orders", _num(results["predicted_daily_orders"])],
        ["Exposure customers (after location factor)", _num(results.get("exposure_customers", 0.0))],
        ["Location factor", _num(results.get("location_factor", 1.0), 3)],
        ["Category match factor", _num(results.get("category_match_factor", 1.0), 3)],
        ["In-store conversion rate", _pct(results.get("instore_conversion_rate", 0.0))],
        ["Order conversion rate", _pct(results.get("order_conversion_rate", 0.0))],
        ["Platform subsidy rate", _pct(results.get("platform_subsidy_rate", project.platform_subsidy_rate))],
        ["Price elasticity coefficient", _num(results.get("price_elasticity_coefficient", project.price_elasticity_coefficient), 2)],
        ["Customer unit price after subsidy (CNY)", _num(results["customer_unit_price"])],
    ]
    sections.append("## 3. Order Volume Forecast\n\n" + _md_table(["Metric", "Value"], forecast_rows))

    curves = results.get("order_volume_curves", {})
    if curves:
        curve_rows = []
        for period in ("weekday", "weekend", "holiday"):
            curve = curves.get(period)
            if not curve:
                continue
            values = ", ".join(_num(v, 1) for v in curve["fluctuation_values"])
            curve_rows.append([period.capitalize(), _num(curve["average_daily_orders"], 1), values])
        sections.append(
            "## 4. Order Volume Fluctuation by Period (STL)\n\n"
            + _md_table(["Period", "Average daily orders", "Daily values"], curve_rows)
        )

    kpi_rows = [
        ["Average daily orders", _num(results["predicted_daily_orders"]), "orders/day", "-", "-"],
        ["Customer unit price", _num(results["customer_unit_price"]), "CNY", "-", "-"],
        ["Gross profit margin", _pct(results["gross_profit_margin"]), "%", *_bench("gross_profit_margin", results["gross_profit_margin"])],
        ["Net profit", _num(results["net_profit"]), "CNY/month", "-", "-"],
        ["Net profit margin", _pct(results["net_profit_margin"]), "%", *_bench("net_profit_margin", results["net_profit_margin"])],
        ["Payback period", _num(results["payback_period_months"], 1), "months", *_bench("payback_period_months", results["payback_period_months"])],
        ["Contribution margin rate", _pct(results["contribution_margin_rate"]), "%", *_bench("contribution_margin_rate", results["contribution_margin_rate"])],
    ]
    sections.append(
        "## 5. Key Performance Indicators\n\n"
        + _md_table(["KPI", "Value", "Unit", "Industry benchmark", "Benchmark status"], kpi_rows)
    )
    bench_note = "Benchmark ranges: " + "; ".join(
        f"{name} {b.min_value}-{b.max_value} (industry {b.industry_value})" for name, b in BENCHMARKS.items()
    )
    sections.append(bench_note)

    breakdown = results.get("fixed_cost_breakdown", {})
    variable = results.get("variable_cost_breakdown_per_order", {})
    cost_rows = [
        ["Rent (monthly)", _num(breakdown.get("rent", 0.0)), "Fixed"],
        ["Labor (monthly)", _num(breakdown.get("labor", 0.0)), "Fixed"],
        ["Marketing (monthly)", _num(breakdown.get("marketing", 0.0)), "Fixed"],
        ["Equipment depreciation (monthly)", _num(breakdown.get("depreciation", 0.0)), "Fixed"],
        ["Ingredients (per order)", _num(variable.get("ingredient", 0.0)), "Variable"],
        ["Packaging (per order)", _num(variable.get("packaging", 0.0)), "Variable"],
        ["Commission (per order)", _num(variable.get("commission", 0.0)), "Variable"],
        ["Platform fee (per order)", _num(variable.get("platform_fee", 0.0)), "Variable"],
        ["Contribution per order (CNY)", _num(results["contribution_per_order"]), "Unit contribution"],
    ]
    discounts = results.get("tier_discounts", {})
    sections.append(
        "## 6. Cost Structure\n\n"
        + _md_table(["Cost item", "Amount (CNY)", "Behaviour"], cost_rows)
        + f"\n\nTiered discounts applied: ingredient {_pct(discounts.get('ingredient', 0.0))}, "
        f"platform fee {_pct(discounts.get('platform_fee', 0.0))}."
    )

    be_rows = [
        ["Break-even daily orders", _num(results["break_even_daily_orders"]), "orders/day"],
        ["Break-even monthly revenue", _num(results["break_even_revenue_monthly"]), "CNY/month"],
        ["Predicted daily orders", _num(results["predicted_daily_orders"]), "orders/day"],
        ["Monthly revenue (forecast)", _num(results["monthly_revenue"]), "CNY/month"],
        ["Fixed costs (monthly)", _num(results["fixed_costs_monthly"]), "CNY/month"],
    ]
    sections.append("## 7. Break-even Analysis\n\n" + _md_table(["Metric", "Value", "Unit"], be_rows))

    rank_rows = [[i + 1, name, f"{value:.4f}"] for i, (name, value) in enumerate(ranked)]
    sections.append(
        "## 8. Sensitivity Ranking\n\n"
        "Impact degree: relative change in monthly net profit when the parameter rises by 10%.\n\n"
        + _md_table(["Rank", "Parameter", "Impact degree"], rank_rows)
    )

    factor_rows = [[name, f"{value:.4f}"] for name, value in key_factors]
    sections.append(
        f"## 9. Key Profitability Factors\n\nThe {len(key_factors)} most influential factors are listed in parameter entry order.\n\n"
        + _md_table(["Parameter", "Impact degree"], factor_rows)
    )

    suggestion_lines = "\n".join(f"{i + 1}. {text}" for i, text in enumerate(results.get("suggestions", [])))
    sections.append("## 10. Improvement Suggestions\n\n" + suggestion_lines)

    note_lines = [f"- Error: {e}" for e in errors] + [f"- Warning: {w}" for w in warnings]
    if not note_lines:
        note_lines = ["- No validation issues found."]
    sections.append("## 11. Validation Notes\n\n" + "\n".join(note_lines))

    sections.append(f"Break-even chart file: `{chart_path.name}`")

    report_path = EVALUATION_DIR / f"{_safe_name(project.name)}_feasibility_report.md"
    report_path.write_text("\n\n".join(sections) + "\n", encoding="utf-8")
    return str(report_path)


def _bench(metric: str, value: float) -> List[str]:
    benchmark = BENCHMARKS.get(metric)
    if benchmark is None:
        return ["-", "-"]
    if metric == "payback_period_months":
        industry = f"{benchmark.industry_value:.1f} months"
    else:
        industry = _pct(benchmark.industry_value)
    return [industry, benchmark_status(metric, value)]
