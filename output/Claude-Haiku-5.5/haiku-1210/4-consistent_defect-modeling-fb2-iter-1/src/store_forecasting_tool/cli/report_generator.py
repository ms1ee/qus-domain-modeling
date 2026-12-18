"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    analyze_costs_and_profits,
    benchmark_values,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.benchmarks import BENCHMARKS, compare_with_benchmark  # noqa: E402
from ..core.project_models import ENTRY_ORDER, Project, consistency_warnings  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

REQUIRED_KEYS = (
    "predicted_daily_orders",
    "avg_item_price",
    "gross_profit_margin",
    "net_profit",
    "payback_period_months",
    "monthly_revenue",
    "cost_breakdown",
    "unit_contribution",
    "contribution_margin_rate",
    "category_contributions",
    "breakeven_daily_orders",
    "breakeven_daily_revenue",
    "breakeven_scenarios",
    "daily_fixed_cost",
    "effective_rates",
    "rent_to_revenue",
    "labor_to_revenue",
    "fluctuation_curves",
)

PERCENT_METRICS = {"gross_profit_margin"}


def format_number(value: Any, digits: int = 2, unreachable: str = "N/A") -> str:
    """Format a number with a fixed number of decimals (no grouping separators)."""
    if value is None:
        return unreachable
    number = float(value)
    if math.isinf(number) or math.isnan(number):
        return unreachable
    return f"{number:.{digits}f}"


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell).replace("|", "\\|") for cell in row) + " |")
    return "\n".join(lines)


def _complete_results(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Ensure all report keys exist, recomputing from the project when necessary."""
    results: Dict[str, Any] = dict(analysis_results or {})
    if not all(key in results for key in REQUIRED_KEYS):
        fresh = analyze_costs_and_profits(project, predict_daily_orders(project))
        fresh.update(results)
        results = fresh
    if "suggestions" not in results or "sensitivity_analysis" not in results:
        results.update(perform_sensitivity_analysis(project, results))
    return results


def _save_break_even_chart(project: Project, results: Dict[str, Any]) -> Path:
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    scenarios = results["breakeven_scenarios"]
    volumes = [s["order_volume"] for s in scenarios]
    costs = [s["total_cost"] for s in scenarios]
    revenues = [s["total_revenue"] for s in scenarios]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(volumes, costs, marker="o", label="Total cost")
    ax.plot(volumes, revenues, marker="s", label="Total revenue")
    breakeven = results["breakeven_daily_orders"]
    if math.isfinite(breakeven):
        ax.axvline(breakeven, linestyle="--", color="gray", label=f"Break-even ({breakeven:.2f} orders/day)")
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Daily amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return path


def _raw_value_text(value: Any) -> str:
    if isinstance(value, float):
        return repr(value)
    return str(value)


def _raw_values_section(results: Dict[str, Any]) -> List[str]:
    """Appendix with every scalar analysis value at full precision, as a table."""
    rows = []
    for key in sorted(results):
        value = results[key]
        if isinstance(value, (int, float, str, bool)):
            rows.append([key, _raw_value_text(value)])
    lines = ["## 14. Appendix: Full-Precision Analysis Values", ""]
    lines.append(_md_table(["Key", "Value"], rows))
    lines.append("")
    lines.append("## 15. Appendix: Break-even Scenarios (Full Precision)")
    lines.append("")
    scenario_rows = [
        [
            _raw_value_text(s["order_volume"]),
            _raw_value_text(s["total_cost"]),
            _raw_value_text(s["total_revenue"]),
        ]
        for s in results["breakeven_scenarios"]
    ]
    lines.append(_md_table(["Daily orders", "Total cost", "Total revenue"], scenario_rows))
    lines.append("")
    return lines


def _build_markdown(project: Project, results: Dict[str, Any]) -> str:
    lines: List[str] = []
    add = lines.append
    payback = results["payback_period_months"]

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}")
    add("")

    add("## 1. Store Overview")
    add("")
    add(_md_table(
        ["Item", "Value"],
        [
            ["Store name", project.name],
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Longitude", format_number(project.longitude, 2)],
            ["Latitude", format_number(project.latitude, 2)],
        ],
    ))
    add("")

    add("## 2. Order Volume Forecast Assumptions")
    add("")
    add(_md_table(
        ["Parameter", "Value"],
        [
            ["Platform subsidy rate", f"{format_number(project.subsidy_rate * 100, 2)} %"],
            ["Price elasticity coefficient", format_number(project.price_elasticity, 2)],
            ["Category influence factor", format_number(project.category_influence, 2)],
            ["Exposed customers (location-adjusted)", format_number(results["exposure_count"], 2)],
            ["Location factor", format_number(results["location_factor"], 2)],
            ["Category match score", format_number(results["category_match"], 2)],
            ["In-store conversion rate", f"{format_number(results['in_store_conversion_rate'] * 100, 2)} %"],
            ["Order conversion rate", f"{format_number(results['order_conversion_rate'] * 100, 2)} %"],
            ["Customer unit price (after subsidy)", format_number(results["avg_item_price"], 2)],
        ],
    ))
    add("")

    add("## 3. Category Composition Analysis")
    add("")
    category_rows = []
    for name, ratio in project.categories.items():
        category_rows.append([
            name,
            f"{format_number(ratio * 100, 2)} %",
            format_number(results["category_contributions"].get(name, 0.0), 2),
        ])
    if not category_rows:
        category_rows.append(["(none)", "-", "-"])
    add(_md_table(["Category", "Proportion", "Unit contribution (CNY/order)"], category_rows))
    add("")

    add("## 4. Key Performance Indicators")
    add("")
    add(_md_table(
        ["KPI", "Value", "Unit"],
        [
            ["Average daily order volume", format_number(results["predicted_daily_orders"], 2), "orders/day"],
            ["Customer unit price", format_number(results["avg_item_price"], 2), "CNY"],
            ["Gross profit margin", format_number(results["gross_profit_margin"], 2), "%"],
            ["Net profit", format_number(results["net_profit"], 2), "CNY/month"],
            ["Payback period", format_number(payback, 2, unreachable="never"), "months"],
            ["Monthly revenue", format_number(results["monthly_revenue"], 2), "CNY/month"],
        ],
    ))
    add("")

    add("## 5. Demand Fluctuation Curves")
    add("")
    curve_rows = []
    for period, curve in results["fluctuation_curves"].items():
        curve_rows.append([
            period,
            format_number(curve["volume_factor"], 2),
            format_number(curve["daily_orders"], 2),
        ])
    if not curve_rows:
        curve_rows.append(["(none)", "-", "-"])
    add(_md_table(["Period", "Volume factor", "Daily orders"], curve_rows))
    add("")

    add("## 6. Cost Structure Analysis")
    add("")
    breakdown = results["cost_breakdown"]
    cost_types = [
        ("ingredient", "Ingredients", "Variable"),
        ("packaging", "Packaging", "Variable"),
        ("commission", "Delivery commission", "Variable"),
        ("platform_fee", "Platform fee", "Variable"),
        ("rent", "Rent", "Fixed"),
        ("labor", "Core personnel salaries", "Fixed"),
        ("marketing", "Promotional expenses", "Fixed"),
        ("depreciation", "Equipment depreciation", "Fixed"),
    ]
    cost_rows = [[label, kind, format_number(breakdown[key], 2)] for key, label, kind in cost_types]
    cost_rows.append(["Total variable costs", "Variable", format_number(results["monthly_variable_costs"], 2)])
    cost_rows.append(["Total fixed costs", "Fixed", format_number(results["monthly_fixed_costs"], 2)])
    add(_md_table(["Cost item", "Type", "Monthly amount (CNY)"], cost_rows))
    add("")
    if results["applied_tiers"]:
        add("Applied tiered cost rules:")
        add("")
        for tier in results["applied_tiers"]:
            add(f"- {tier}")
        add("")

    add("## 7. Contribution Margin Analysis")
    add("")
    add(_md_table(
        ["Metric", "Value"],
        [
            ["Unit contribution", f"{format_number(results['unit_contribution'], 2)} CNY/order"],
            ["Contribution margin rate", f"{format_number(results['contribution_margin_rate'], 2)} %"],
            ["Unit variable cost", f"{format_number(results['unit_variable_cost'], 2)} CNY/order"],
        ],
    ))
    add("")

    add("## 8. Break-even Analysis")
    add("")
    add(_md_table(
        ["Metric", "Value", "Unit"],
        [
            ["Break-even daily orders", format_number(results["breakeven_daily_orders"], 2, "not reachable"), "orders/day"],
            ["Break-even daily revenue", format_number(results["breakeven_daily_revenue"], 2, "not reachable"), "CNY/day"],
            ["Daily fixed cost", format_number(results["daily_fixed_cost"], 2), "CNY/day"],
        ],
    ))
    add("")
    scenario_rows = []
    for scenario in results["breakeven_scenarios"]:
        profit = scenario["total_revenue"] - scenario["total_cost"]
        scenario_rows.append([
            format_number(scenario["order_volume"], 2),
            format_number(scenario["total_cost"], 2),
            format_number(scenario["total_revenue"], 2),
            format_number(profit, 2),
        ])
    add(_md_table(["Daily orders", "Total cost (CNY/day)", "Total revenue (CNY/day)", "Daily profit (CNY/day)"], scenario_rows))
    add("")

    add("## 9. Sensitivity Analysis (Ranking by Impact)")
    add("")
    ranking = results["sensitivity_analysis"]
    add(_md_table(
        ["Rank", "Factor", "Impact on monthly net profit (CNY, +10% change)"],
        [[i + 1, name, format_number(impact, 2)] for i, (name, impact) in enumerate(ranking)],
    ))
    add("")

    add("## 10. Key Factors Affecting Profitability (Entry Order)")
    add("")
    add("The following parameters are listed in the order in which they are entered. "
        "Each shows its sensitivity rank (by impact) and its impact on monthly net profit.")
    add("")
    rank_lookup = {name: (i + 1, impact) for i, (name, impact) in enumerate(ranking)}
    for index, name in enumerate(ENTRY_ORDER, start=1):
        rank, impact = rank_lookup.get(name, (None, None))
        rank_text = str(rank) if rank is not None else "-"
        impact_text = format_number(impact, 2) if impact is not None else "-"
        add(f"{index}. {name} - sensitivity rank {rank_text}, impact {impact_text} CNY/month")
    add("")

    add("## 11. Benchmark Comparison")
    add("")
    values = benchmark_values(project, results)
    bench_rows = []
    for metric in (
        "ingredient_cost_ratio",
        "packaging_cost_ratio",
        "commission_rate",
        "platform_fee_rate",
        "conversion_rate",
        "rent_to_revenue",
        "labor_to_revenue",
        "gross_profit_margin",
        "payback_period_months",
    ):
        check = compare_with_benchmark(metric, values[metric])
        if metric in PERCENT_METRICS:
            shown = f"{format_number(values[metric], 2)} %"
            bench_text = f"{format_number(check['benchmark'], 2)} %"
        elif metric == "payback_period_months":
            shown = f"{format_number(values[metric], 2, unreachable='never')} months"
            bench_text = f"{format_number(check['benchmark'], 2)} months"
        else:
            shown = f"{format_number(values[metric] * 100, 2)} %" if math.isfinite(values[metric]) else "N/A"
            bench_text = f"{format_number(check['benchmark'] * 100, 2)} %"
        relation = "<=" if check["direction"] == "max" else ">="
        status = "Meets" if check["meets"] else "Does not meet"
        bench_rows.append([BENCHMARKS[metric]["label"], shown, f"{relation} {bench_text}", status])
    add(_md_table(["Metric", "Value", "Benchmark", "Status"], bench_rows))
    add("")

    add("## 12. Improvement Suggestions")
    add("")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        add(f"{index}. {suggestion}")
    add("")

    add("## 13. Data Consistency Warnings")
    add("")
    warnings = consistency_warnings(project)
    if warnings:
        for warning in warnings:
            add(f"- {warning}")
    else:
        add("No warnings.")
    add("")

    lines.extend(_raw_values_section(results))
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report (Markdown, tables and text only) and the break-even chart.

    Returns the path of the written .md file.
    """
    results = _complete_results(project, analysis_results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    _save_break_even_chart(project, results)
    markdown = _build_markdown(project, results)
    path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    path.write_text(markdown, encoding="utf-8")
    return str(path)
