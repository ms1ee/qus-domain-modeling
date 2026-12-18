"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..core.constants import (  # noqa: E402
    DAYS_PER_MONTH,
    GROSS_MARGIN_BENCHMARK,
    PAYBACK_BENCHMARK_MONTHS,
)
from ..core.project_models import Project  # noqa: E402

# <task root>/evaluation  (src/store_forecasting_tool/cli/ -> parents[3] is the root)
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _finite(value: Any) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def _money(value: Any) -> str:
    return f"{value:,.2f}" if _finite(value) else "N/A"


def _payback_text(value: Any) -> str:
    if not _finite(value):
        return "Never (no payback under current assumptions)"
    return f"{value:.1f} months"


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(lines)


def _draw_break_even_chart(project: Project, results: Dict[str, Any]) -> Path:
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    orders = float(results["predicted_daily_orders"])
    price = float(results["avg_item_price"])
    fixed = float(results["monthly_fixed_costs"])
    var_per_order = float(results["variable_cost_per_order"])
    break_even = float(results["break_even_daily_orders"])

    upper_candidates = [orders * 2.0, 10.0]
    if _finite(break_even):
        upper_candidates.append(break_even * 1.5)
    upper = max(upper_candidates)
    xs = [upper * i / 100.0 for i in range(101)]
    revenue = [x * price * DAYS_PER_MONTH for x in xs]
    cost = [fixed + x * var_per_order * DAYS_PER_MONTH for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, cost, label="Monthly total cost", color="tab:red")
    if _finite(break_even):
        ax.axvline(break_even, linestyle="--", color="green",
                   label=f"Break-even: {break_even:.1f} orders/day")
        ax.scatter([break_even], [break_even * price * DAYS_PER_MONTH], color="green", zorder=5)
    ax.axvline(orders, linestyle=":", color="gray",
               label=f"Predicted volume: {orders:.1f} orders/day")
    for scenario in results.get("scenarios", []):
        ax.scatter([scenario["daily_orders"]],
                   [scenario["daily_orders"] * price * DAYS_PER_MONTH],
                   color="purple", s=18, zorder=4)
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis - {project.name}")
    ax.legend(loc="upper left")
    ax.grid(alpha=0.3)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return path


def _build_markdown(project: Project, results: Dict[str, Any], chart_name: str) -> str:
    out: List[str] = []
    out.append(f"# Store Feasibility Analysis Report: {project.name}\n")

    out.append("## 1. Project Overview\n")
    out.append(_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Area / region", project.area],
            ["Business district type", project.business_circle_type],
            ["Coordinates (lon, lat)", f"{project.longitude}, {project.latitude}"],
            ["Average item price (list)", _money(project.avg_item_price)],
            ["Daily customer traffic", _money(project.daily_customers)],
            ["Initial investment", _money(project.initial_investment)],
            ["Platform subsidy rate", f"{project.subsidy_rate:.1%}"],
            ["Price elasticity", f"{project.price_elasticity:.2f}"],
            ["Category influence factor", f"{project.category_influence:.2f}"],
        ],
    ))
    out.append("\n### Category structure\n")
    out.append(_table(["Category", "Ratio"],
                      [[name, f"{ratio:.1%}"] for name, ratio in project.categories.items()]))

    out.append("\n## 2. Key Performance Indicators\n")
    out.append(_table(
        ["Indicator", "Value"],
        [
            ["Average daily orders", f"{results['predicted_daily_orders']:.1f}"],
            ["Customer unit price", _money(results["avg_item_price"])],
            ["Gross profit margin", f"{results['gross_profit_margin']:.1%}"],
            ["Monthly revenue", _money(results["monthly_revenue"])],
            ["Monthly net profit", _money(results["net_profit"])],
            ["Payback period", _payback_text(results["payback_period_months"])],
        ],
    ))
    if results.get("period_volumes"):
        pv = results["period_volumes"]
        out.append("\n### Order volume fluctuation (average daily orders)\n")
        out.append(_table(["Period", "Orders/day"],
                          [["Weekday", f"{pv.get('weekday', 0):.1f}"],
                           ["Weekend", f"{pv.get('weekend', 0):.1f}"],
                           ["Holiday", f"{pv.get('holiday', 0):.1f}"]]))
    if results.get("weekly_factors"):
        out.append("\n" + _table(["Day", "Seasonal factor"],
                                 [[d, f"{f:.3f}"] for d, f in results["weekly_factors"].items()]))

    out.append("\n## 3. Cost Structure\n")
    out.append("### Fixed costs (monthly)\n")
    fixed_rows = [[k.replace("_", " ").capitalize(), _money(v)]
                  for k, v in results.get("fixed_costs", {}).items()]
    fixed_rows.append(["**Total fixed costs**", _money(results["monthly_fixed_costs"])])
    out.append(_table(["Cost item", "Amount"], fixed_rows))
    out.append("\n### Variable costs (per order)\n")
    unit = results.get("unit_variable_costs", {})
    var_rows = [[k.replace("_", " ").capitalize(), _money(v)] for k, v in unit.items()]
    var_rows.append(["**Total variable cost per order**", _money(results["variable_cost_per_order"])])
    var_rows.append(["**Contribution per order**", _money(results["contribution_per_order"])])
    var_rows.append(["**Contribution margin**", f"{results['contribution_margin_ratio']:.1%}"])
    out.append(_table(["Cost item", "Amount"], var_rows))

    out.append("\n## 4. Break-even and Volume Scenarios\n")
    out.append(f"- Break-even volume: **{_fmt_be(results['break_even_daily_orders'])} orders/day**\n")
    out.append(_table(
        ["Volume scenario", "Daily orders", "Monthly net profit"],
        [[f"{s['volume_factor']:.0%} of predicted", f"{s['daily_orders']:.1f}",
          _money(s["monthly_net_profit"])] for s in results.get("scenarios", [])],
    ))
    out.append(f"\n![Break-even chart]({chart_name})\n")

    out.append("\n## 5. Sensitivity Ranking\n")
    out.append("Change in monthly net profit (% of base) caused by a +10% change in each factor, "
               "ranked by absolute impact.\n")
    out.append(_table(
        ["Rank", "Factor", "Net profit impact (%)"],
        [[i + 1, name, f"{value:+.2f}"]
         for i, (name, value) in enumerate(results.get("sensitivity_analysis", []))],
    ))

    out.append("\n## 6. Suggestions\n")
    for tip in results.get("suggestions", []):
        out.append(f"- {tip}")

    out.append("\n## 7. Feasibility Conclusion\n")
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    if net > 0 and payback <= PAYBACK_BENCHMARK_MONTHS:
        verdict = "**Feasible.** The store is profitable and pays back within the benchmark period."
    elif net > 0:
        verdict = ("**Feasible with caution.** The store is profitable, but the payback period "
                   "exceeds the benchmark.")
    else:
        verdict = "**Not feasible under current assumptions.** Monthly net profit is negative."
    out.append(verdict + "\n")
    out.append(f"Gross profit margin benchmark: {GROSS_MARGIN_BENCHMARK:.0%}; "
               f"payback benchmark: {PAYBACK_BENCHMARK_MONTHS} months.\n")
    return "\n".join(out)


def _fmt_be(value: Any) -> str:
    return f"{value:.1f}" if _finite(value) else "not reachable"


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report (.md) and break-even chart (.png); return the .md path."""
    results = dict(analysis_results)
    if "suggestions" not in results or "sensitivity_analysis" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    chart_path = _draw_break_even_chart(project, results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(_build_markdown(project, results, chart_path.name), encoding="utf-8")
    return str(md_path)
