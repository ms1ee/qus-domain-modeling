"""Generates Markdown feasibility reports with break-even, cost and volume charts."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..config import BENCHMARKS, DAYS_PER_MONTH, EVALUATION_DIR, NEVER_PAYS_BACK  # noqa: E402

__all__ = ["EVALUATION_DIR", "generate_md_report"]

COST_ITEMS = (
    ("Ingredients", "ingredient_cost", "variable"),
    ("Packaging", "packaging_cost", "variable"),
    ("Commission", "commission_cost", "variable"),
    ("Platform fee", "platform_fee_cost", "variable"),
    ("Rent", "rent", "fixed"),
    ("Core labour", "labor_cost", "fixed"),
    ("Marketing", "marketing_cost", "fixed"),
    ("Depreciation", "depreciation", "fixed"),
)


def _money(value: float) -> str:
    return f"{float(value):,.2f}"


def _pct(value: float) -> str:
    return f"{float(value) * 100:.1f}%"


def _payback_text(value: float) -> str:
    if float(value) >= NEVER_PAYS_BACK:
        return "Never pays back under current assumptions"
    return f"{float(value):.1f} months"


def _break_even_text(value: float) -> str:
    if float(value) >= NEVER_PAYS_BACK:
        return "Not reachable (contribution margin <= 0)"
    return f"{float(value):.1f} orders/day"


def _draw_break_even_chart(project, r: dict) -> Path:
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    unit_price = float(r["avg_item_price"])
    fixed = float(r["monthly_fixed_costs"])
    var_ratio = 1.0 - float(r["contribution_margin_ratio"])
    current = float(r["predicted_daily_orders"])
    be = float(r["break_even_daily_orders"])

    upper = max(current * 2.0, 10.0)
    if be < NEVER_PAYS_BACK:
        upper = max(upper, be * 1.5)
    x = np.linspace(0.0, upper, 200)
    revenue = x * unit_price * DAYS_PER_MONTH
    total_cost = fixed + revenue * var_ratio

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(x, revenue, color="tab:blue", label="Monthly revenue")
    ax.plot(x, total_cost, color="tab:orange", label="Total cost")
    ax.plot(x, np.full_like(x, fixed), color="gray", linestyle="--", label="Fixed cost")
    if be < NEVER_PAYS_BACK:
        ax.scatter([be], [be * unit_price * DAYS_PER_MONTH], color="red", zorder=5,
                   label=f"Break-even: {be:.1f} orders/day")
    ax.axvline(current, color="green", linestyle=":", label=f"Forecast: {current:.1f} orders/day")
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Cost-Volume-Profit analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _draw_cost_chart(project, r: dict) -> Path:
    path = EVALUATION_DIR / f"{project.name}_cost_structure.png"
    labels = [item[0] for item in COST_ITEMS]
    values = [float(r.get(item[1], 0.0)) for item in COST_ITEMS]
    colors = ["tab:red" if item[2] == "variable" else "tab:blue" for item in COST_ITEMS]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(labels, values, color=colors)
    ax.invert_yaxis()
    ax.set_xlabel("Monthly amount")
    ax.set_title(f"Monthly cost structure (red = variable, blue = fixed): {project.name}")
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _draw_volume_chart(project, r: dict) -> Path:
    path = EVALUATION_DIR / f"{project.name}_volume_curves.png"
    curves = r["volume_curves"]
    fig, axes = plt.subplots(1, len(curves), figsize=(4 * len(curves), 4), squeeze=False)
    for ax, curve in zip(axes[0], curves):
        labels = curve.get("labels") or [str(i + 1) for i in range(len(curve["values"]))]
        ax.plot(labels, curve["values"], marker="o", color="tab:purple")
        ax.set_title(curve["periodType"].capitalize())
        ax.set_ylabel("Daily orders")
        ax.grid(alpha=0.3)
    fig.suptitle(f"Order volume curves (STL): {project.name}")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _build_markdown(project, r: dict, charts: dict[str, Path]) -> str:
    lines: list[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"_Generated at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}_")
    add("")

    add("## 1. Project Overview")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Coordinates (lon, lat) | {project.longitude:.4f}, {project.latitude:.4f} |")
    add(f"| Initial investment | {_money(project.initial_investment)} |")
    add("")
    add("**Category composition**")
    add("")
    add("| Category | Proportion |")
    add("| --- | --- |")
    for name, ratio in project.categories.items():
        add(f"| {name} | {_pct(ratio)} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value | Unit |")
    add("| --- | --- | --- |")
    add(f"| Average daily orders | {r['predicted_daily_orders']:.1f} | orders/day |")
    add(f"| Customer unit price | {_money(r['avg_item_price'])} | currency |")
    add(f"| Gross profit margin | {_pct(r['gross_profit_margin'])} | % |")
    add(f"| Net profit | {_money(r['net_profit'])} | currency/month |")
    add(f"| Payback period | {_payback_text(r['payback_period_months'])} | months |")
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    add("| Stage | Value |")
    add("| --- | --- |")
    add(f"| Exposure rate | {_pct(r['exposure_rate'])} |")
    add(f"| Category match score | {r['category_match']:.3f} |")
    add(f"| In-store conversion rate | {_pct(r['in_store_conversion_rate'])} |")
    add(f"| Order conversion rate | {_pct(r['order_conversion_rate'])} |")
    add(f"| Platform subsidy rate | {_pct(r['subsidy_rate'])} |")
    add(f"| Subsidy volume uplift (elasticity model) | {r.get('subsidy_uplift', 1.0):.4f} |")
    add("")

    if "volume" in charts:
        add("## 4. Order Volume Curves")
        add("")
        add(f"Decomposition method: STL-style, period = 7 days.")
        add("")
        add(f"![Order volume curves]({charts['volume'].name})")
        add("")
        add("| Period | Values (daily orders) |")
        add("| --- | --- |")
        for curve in r["volume_curves"]:
            pairs = ", ".join(f"{lbl}: {v:.1f}" for lbl, v in zip(curve["labels"], curve["values"]))
            add(f"| {curve['periodType']} | {pairs} |")
        add("")

    add("## 5. Cost Structure")
    add("")
    add("| Cost item | Type | Monthly amount |")
    add("| --- | --- | --- |")
    for label, key, kind in COST_ITEMS:
        add(f"| {label} | {kind} | {_money(r.get(key, 0.0))} |")
    add(f"| **Total variable costs** | variable | {_money(r['monthly_variable_costs'])} |")
    add(f"| **Total fixed costs** | fixed | {_money(r['monthly_fixed_costs'])} |")
    add("")
    add(f"Monthly revenue: {_money(r['monthly_revenue'])}; monthly gross profit: "
        f"{_money(r['monthly_gross_profit'])}; net margin: {_pct(r['net_profit_margin'])}.")
    add("")
    add(f"![Cost structure]({charts['cost'].name})")
    add("")

    if r.get("category_unit_contribution"):
        add("**Unit contribution by category**")
        add("")
        add("| Category | Unit contribution |")
        add("| --- | --- |")
        for name, value in r["category_unit_contribution"].items():
            add(f"| {name} | {_money(value)} |")
        add("")

    add("## 6. Break-even (Cost-Volume-Profit) Analysis")
    add("")
    add("| Metric | Value |")
    add("| --- | --- |")
    add(f"| Break-even daily orders | {_break_even_text(r['break_even_daily_orders'])} |")
    add(f"| Break-even monthly revenue | {_money(r['break_even_monthly_revenue'])} |")
    add(f"| Forecast daily orders | {r['predicted_daily_orders']:.1f} |")
    add(f"| Safety margin | {_pct(r['safety_margin'])} |")
    add(f"| Contribution margin ratio | {_pct(r['contribution_margin_ratio'])} |")
    add(f"| Unit contribution | {_money(r['unit_contribution'])} |")
    add("")
    add(f"![Break-even chart]({charts['break_even'].name})")
    add("")

    sensitivity = r.get("sensitivity_analysis", [])
    add("## 7. Sensitivity Ranking")
    add("")
    add("Impact = average change in monthly net profit for a +/-10% change in the factor.")
    add("")
    add("| Rank | Factor | Impact on monthly net profit |")
    add("| --- | --- | --- |")
    for rank, (name, impact) in enumerate(sensitivity, start=1):
        add(f"| {rank} | {name} | {_money(impact)} |")
    add("")
    if sensitivity:
        add("**Top key factors affecting profitability:**")
        add("")
        for rank, (name, impact) in enumerate(sensitivity[:3], start=1):
            add(f"{rank}. {name} (impact {_money(impact)})")
        add("")

    add("## 8. Benchmark Comparison")
    add("")
    benchmark_rows = [
        ("Gross profit margin", r["gross_profit_margin"], BENCHMARKS["gross_profit_margin"], "higher"),
        ("Net profit margin", r["net_profit_margin"], BENCHMARKS["net_profit_margin"], "higher"),
        ("Payback period (months)", min(r["payback_period_months"], NEVER_PAYS_BACK),
         BENCHMARKS["payback_period_months"], "lower"),
        ("Rent / revenue", r["rent_ratio"], BENCHMARKS["rent_ratio"], "lower"),
        ("Labour / revenue", r["labor_ratio"], BENCHMARKS["labor_ratio"], "lower"),
        ("In-store conversion rate", r["in_store_conversion_rate"], BENCHMARKS["conversion_rate"], "higher"),
    ]
    add("| Metric | Value | Benchmark | Assessment |")
    add("| --- | --- | --- | --- |")
    for label, value, target, direction in benchmark_rows:
        if direction == "higher":
            verdict = "meets" if value >= target else "below"
        else:
            verdict = "meets" if value <= target else "above"
        shown = _payback_text(value) if label.startswith("Payback") and value >= NEVER_PAYS_BACK else f"{value:.3f}"
        add(f"| {label} | {shown} | {target:.3f} | {verdict} benchmark |")
    add("")

    add("## 9. Improvement Suggestions")
    add("")
    for index, suggestion in enumerate(r.get("suggestions", []), start=1):
        add(f"{index}. {suggestion}")
    add("")

    add("## 10. Charts")
    add("")
    add(f"- Break-even chart: `{charts['break_even'].name}`")
    add(f"- Cost structure chart: `{charts['cost'].name}`")
    if "volume" in charts:
        add(f"- Volume curves chart: `{charts['volume'].name}`")
    add("")
    return "\n".join(lines)


def generate_md_report(project, analysis_results) -> str:
    """Write the feasibility report (Markdown) and its charts; return the Markdown file path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    charts: dict[str, Path] = {
        "break_even": _draw_break_even_chart(project, results),
        "cost": _draw_cost_chart(project, results),
    }
    if results.get("volume_curves"):
        charts["volume"] = _draw_volume_chart(project, results)

    markdown = _build_markdown(project, results, charts)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
