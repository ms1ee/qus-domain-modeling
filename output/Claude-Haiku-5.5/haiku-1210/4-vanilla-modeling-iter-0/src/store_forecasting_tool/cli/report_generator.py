"""Markdown feasibility report generation with break-even, demand and sensitivity charts."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project, safe_filename  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
PAYBACK_BENCHMARK_MONTHS = 36.0


def _finite(value: object) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(float(value))


def _fmt_payback(months: object) -> str:
    if not _finite(months):
        return "Not reached (the store does not pay back)"
    return f"{float(months):.1f} months"


def _fmt_money(value: object) -> str:
    return f"{float(value):,.2f}"


def _break_even_chart(project: Project, res: dict, path: Path) -> None:
    price = float(res["avg_item_price"])
    unit_var = float(res["unit_variable_cost"])
    fixed = float(res["monthly_fixed_cost"])
    daily = float(res["predicted_daily_orders"])
    be_daily = float(res["break_even_daily_orders"])

    candidates = [2.0 * daily, 10.0]
    if _finite(be_daily):
        candidates.append(1.5 * be_daily)
    x_max = max(candidates)
    xs = [x_max * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + x * DAYS_PER_MONTH * unit_var for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Revenue", color="tab:blue")
    ax.plot(xs, cost, label="Total cost (fixed + variable)", color="tab:orange")
    ax.axhline(fixed, linestyle=":", color="gray", label="Fixed cost")
    ax.axvline(daily, linestyle="--", color="green", label=f"Forecast ({daily:.1f} orders/day)")
    if _finite(be_daily):
        ax.scatter([be_daily], [be_daily * DAYS_PER_MONTH * price], color="red", zorder=5,
                   label=f"Break-even ({be_daily:.1f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Cost-Volume-Profit analysis: {project.name}")
    ax.legend(loc="upper left")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


DAYS_PER_MONTH = 30


def _demand_chart(curves: dict, path: Path) -> None:
    labels = list(curves.keys())
    values = [float(curves[k]) for k in labels]
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.bar(labels, values, color=["tab:blue", "tab:green", "tab:red"][: len(labels)])
    ax.set_ylabel("Average daily orders")
    ax.set_title("Order volume fluctuation by period (STL)")
    ax.grid(True, axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _sensitivity_chart(sensitivity: list, path: Path) -> None:
    pairs = [(str(name), float(value)) for name, value in sensitivity]
    labels = [p[0] for p in pairs][::-1]
    values = [p[1] * 100.0 for p in pairs][::-1]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(labels, values, color="tab:purple")
    ax.set_xlabel("Impact on net profit (%) for a 10% factor change")
    ax.set_title("Sensitivity ranking")
    ax.grid(True, axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report as Markdown and return the report file path."""
    res = dict(analysis_results)
    if "sensitivity_analysis" not in res or "suggestions" not in res:
        res.update(perform_sensitivity_analysis(project, res))
    sensitivity = [(str(n), float(v)) for n, v in res["sensitivity_analysis"]]
    suggestions = list(res["suggestions"])

    prediction = predict_daily_orders(project)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    base = safe_filename(project.name)

    be_chart = EVALUATION_DIR / f"{base}_break_even_chart.png"
    demand_chart = EVALUATION_DIR / f"{base}_demand_curves.png"
    sens_chart = EVALUATION_DIR / f"{base}_sensitivity.png"
    _break_even_chart(project, res, be_chart)
    _demand_chart(prediction["demand_curves"], demand_chart)
    if sensitivity:
        _sensitivity_chart(sensitivity, sens_chart)

    predicted = float(res["predicted_daily_orders"])
    be_daily = float(res["break_even_daily_orders"])
    if _finite(be_daily) and predicted > 0:
        safety = (predicted - be_daily) / predicted
        safety_text = f"{safety:.1%}"
    else:
        safety_text = "n/a"
    be_text = f"{be_daily:.1f} orders/day" if _finite(be_daily) else "Not reachable (contribution per order <= 0)"

    lines: list[str] = []
    lines.append(f"# Feasibility Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {datetime.now().isoformat(timespec='seconds')}")
    lines.append("")
    lines.append("## 1. Project Overview")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| City | {project.city} |")
    lines.append(f"| Region / area | {project.area} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Coordinates (lat, lon) | {project.latitude}, {project.longitude} |")
    lines.append(f"| Initial investment | {_fmt_money(project.initial_investment)} |")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average daily order volume | {predicted:.1f} orders/day |")
    lines.append(f"| Customer unit price | {float(res['avg_item_price']):.2f} |")
    lines.append(f"| Gross profit margin | {float(res['gross_profit_margin']) * 100:.1f}% |")
    lines.append(f"| Net profit (monthly) | {_fmt_money(res['net_profit'])} |")
    lines.append(f"| Payback period | {_fmt_payback(res['payback_period_months'])} |")
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    lines.append("| Stage | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Exposure prediction (count) | {prediction['exposure_count']} |")
    lines.append(f"| Location factor | {prediction['location_factor']:.2f} |")
    lines.append(f"| Category match score | {prediction['category_match_score']:.3f} |")
    lines.append(f"| In-store conversion rate | {prediction['in_store_conversion_rate']:.3f} |")
    lines.append(f"| Price elasticity | {prediction['price_sensitivity']:.2f} |")
    lines.append(f"| Platform subsidy rate | {prediction['subsidy_rate']:.2%} |")
    lines.append(f"| Order conversion rate | {prediction['order_conversion_rate']:.3f} |")
    lines.append("")
    lines.append("Daily demand curves by period type (" + prediction["decomposition_method"] + "):")
    lines.append("")
    lines.append("| Period | Average daily orders |")
    lines.append("| --- | --- |")
    for period, value in prediction["demand_curves"].items():
        lines.append(f"| {period} | {float(value):.1f} |")
    lines.append("")
    lines.append(f"![Demand curves]({demand_chart.name})")
    lines.append("")

    lines.append("## 4. Break-even (Cost-Volume-Profit) Analysis")
    lines.append("")
    lines.append(f"![Break-even chart]({be_chart.name})")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Break-even daily orders | {be_text} |")
    lines.append(f"| Safety margin | {safety_text} |")
    lines.append(f"| Monthly fixed cost | {_fmt_money(res['monthly_fixed_cost'])} |")
    lines.append(f"| Contribution per order | {_fmt_money(res['contribution_per_order'])} |")
    lines.append(f"| Contribution margin ratio | {float(res['contribution_margin_ratio']) * 100:.1f}% |")
    lines.append("")
    lines.append("### Sensitivity ranking (by degree of impact on net profit)")
    lines.append("")
    if sensitivity:
        lines.append("| Rank | Factor | Impact degree |")
        lines.append("| --- | --- | --- |")
        for rank, (name, value) in enumerate(sensitivity, start=1):
            lines.append(f"| {rank} | {name} | {value * 100:.2f}% |")
        lines.append("")
        lines.append(f"![Sensitivity ranking]({sens_chart.name})")
        lines.append("")
        lines.append("### Key factors affecting profitability")
        lines.append("")
        for rank, (name, value) in enumerate(sensitivity[:3], start=1):
            lines.append(f"{rank}. **{name}**: a 10% change moves net profit by {value * 100:.2f}%.")
        lines.append("")
    else:
        lines.append("No sensitivity data available.")
        lines.append("")

    lines.append("## 5. Improvement Suggestions")
    lines.append("")
    for index, text in enumerate(suggestions, start=1):
        lines.append(f"{index}. {text}")
    lines.append("")

    lines.append("## 6. Charts")
    lines.append("")
    lines.append(f"- Break-even chart: `{be_chart.name}`")
    lines.append(f"- Demand curves: `{demand_chart.name}`")
    if sensitivity:
        lines.append(f"- Sensitivity ranking: `{sens_chart.name}`")
    lines.append("")

    report_path = EVALUATION_DIR / f"{base}_feasibility_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
