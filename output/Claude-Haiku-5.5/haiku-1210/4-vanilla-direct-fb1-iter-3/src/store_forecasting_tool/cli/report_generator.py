"""Markdown feasibility report and chart generation."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import DAYS_PER_MONTH, Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _finite(x: Any) -> bool:
    return isinstance(x, (int, float)) and math.isfinite(x)


def _num(x: Any, digits: int = 1) -> str:
    if not _finite(x):
        return "N/A"
    return f"{x:,.{digits}f}"


def _money(x: Any) -> str:
    return _num(x, 2)


def _pct(x: Any) -> str:
    return f"{x * 100:.2f}%" if _finite(x) else "N/A"


def _months(x: Any) -> str:
    if not _finite(x):
        return "Never pays back"
    return f"{x:.1f} months"


def _draw_break_even_chart(results: dict[str, Any], path: Path) -> None:
    price = float(results["avg_item_price"])
    variable_per_order = price - float(results["contribution_margin_per_order"])
    fixed_daily = float(results["monthly_fixed_costs"]) / DAYS_PER_MONTH
    orders = float(results["predicted_daily_orders"])
    bep = float(results["break_even_daily_orders"])

    x_max = max(2.0 * orders, 1.5 * bep if _finite(bep) else 0.0, 10.0)
    xs = [x_max * i / 100.0 for i in range(101)]
    revenue = [x * price for x in xs]
    total_cost = [fixed_daily + x * variable_per_order for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Revenue", color="tab:green")
    ax.plot(xs, total_cost, label="Total cost", color="tab:red")
    ax.axvline(orders, linestyle="--", color="tab:blue", label=f"Forecast orders ({orders:.1f}/day)")
    if _finite(bep):
        ax.axvline(bep, linestyle=":", color="black", label=f"Break-even ({bep:.1f}/day)")
        ax.scatter([bep], [bep * price], color="black", zorder=5)
    ax.set_title("Cost-Volume-Profit (Break-even) Analysis")
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Daily amount")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _draw_sensitivity_chart(ranking: list[tuple[str, float]], path: Path) -> None:
    labels = [item[0] for item in ranking][::-1]
    values = [item[1] for item in ranking][::-1]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(labels, values, color="tab:purple")
    ax.set_title("Sensitivity of Monthly Net Profit (+/-10% change)")
    ax.set_xlabel("Impact (absolute change in monthly net profit)")
    ax.grid(True, axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _build_markdown(project: Project, res: dict[str, Any], chart_name: str, sens_name: str) -> str:
    lines: list[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("## 1. Project Overview")
    add("")
    add("| Item | Value |")
    add("|---|---|")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Coordinates (lon, lat) | {project.longitude:.4f}, {project.latitude:.4f} |")
    add(f"| Average item price | {_money(project.avg_item_price)} |")
    add(f"| Initial investment | {_money(project.initial_investment)} |")
    add("")
    add("### Category composition")
    add("")
    add("| Category | Ratio |")
    add("|---|---|")
    for cat, ratio in project.categories.items():
        add(f"| {cat} | {_pct(ratio)} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("|---|---|")
    add(f"| Average daily order volume | {_num(res['predicted_daily_orders'])} orders |")
    add(f"| Customer unit price | {_money(res.get('customer_unit_price', project.avg_item_price))} |")
    add(f"| Gross profit margin | {_pct(res['gross_profit_margin'])} |")
    add(f"| Monthly net profit | {_money(res['net_profit'])} |")
    add(f"| Daily net profit | {_money(res['daily_net_profit'])} |")
    add(f"| Payback period | {_months(res['payback_period_months'])} |")
    add("")

    add("## 3. Break-even (Cost-Volume-Profit) Analysis")
    add("")
    add("| Metric | Value |")
    add("|---|---|")
    add(f"| Monthly fixed costs | {_money(res['monthly_fixed_costs'])} |")
    add(f"| Variable cost per order | {_money(res['variable_cost_per_order'])} |")
    add(f"| Contribution margin per order | {_money(res['contribution_margin_per_order'])} |")
    add(f"| Contribution margin ratio | {_pct(res['contribution_margin_ratio'])} |")
    add(f"| Break-even daily orders | {_num(res['break_even_daily_orders'])} |")
    add(f"| Break-even monthly revenue | {_money(res['break_even_monthly_revenue'])} |")
    add(f"| Margin of safety | {_pct(res['margin_of_safety'])} |")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 4. Sensitivity Analysis")
    add("")
    add("| Rank | Factor | Impact on monthly net profit (+/-10%) |")
    add("|---|---|---|")
    ranking = res["sensitivity_analysis"]
    for rank, (factor, impact) in enumerate(ranking, start=1):
        add(f"| {rank} | {factor} | {_money(impact)} |")
    add("")
    add(f"![Sensitivity chart]({sens_name})")
    add("")

    add("## 5. Key Factors Affecting Profitability")
    add("")
    for rank, (factor, impact) in enumerate(ranking[:3], start=1):
        add(f"{rank}. **{factor}** - impact {_money(impact)} on monthly net profit per +/-10% change.")
    add("")

    add("## 6. Optimization Suggestions")
    add("")
    for idx, text in enumerate(res["suggestions"], start=1):
        add(f"{idx}. {text}")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict[str, Any]) -> str:
    """Write the feasibility report and charts to EVALUATION_DIR.

    ``analysis_results`` is the ``analyze_costs_and_profits`` dict, optionally
    already merged with the ``perform_sensitivity_analysis`` keys. Returns the
    path of the written ``.md`` file.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    sens_path = EVALUATION_DIR / f"{project.name}_sensitivity_chart.png"
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    _draw_break_even_chart(results, chart_path)
    _draw_sensitivity_chart(results["sensitivity_analysis"], sens_path)

    markdown = _build_markdown(project, results, chart_path.name, sens_path.name)
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
