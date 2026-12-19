"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    build_cost_model,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

_INF = float("inf")


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _months(value: float) -> str:
    if value == _INF:
        return "Never (no payback)"
    return f"{value:.1f} months"


def _draw_break_even_chart(project: Project, model: dict, orders: float, price: float, path: Path) -> None:
    fixed = model["monthly_fixed_costs"]
    var_per_order = model["variable_cost_per_order"]
    be = model["break_even_daily_orders"]
    be_finite = be != _INF

    max_x = max(orders * 2.0, (be * 1.5) if be_finite else 0.0, 10.0)
    x = np.linspace(0.0, max_x, 200)
    revenue = x * price * DAYS_PER_MONTH
    cost = fixed + var_per_order * x * DAYS_PER_MONTH

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(x, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(x, cost, label="Monthly total cost", color="tab:orange")
    if be_finite:
        ax.axvline(be, linestyle="--", color="gray", linewidth=1)
        ax.scatter([be], [be * price * DAYS_PER_MONTH], color="red", zorder=5,
                   label=f"Break-even ({be:.1f} orders/day)")
    ax.axvline(orders, linestyle=":", color="green", linewidth=1.5,
               label=f"Forecast ({orders:.1f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _draw_fluctuation_chart(project: Project, prediction: dict, path: Path) -> None:
    fluct = prediction["fluctuation"]
    days = fluct["curve_days"]
    curve = fluct["curve"]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.bar(days, curve, color="tab:blue", alpha=0.8)
    ax.axhline(prediction["predicted_daily_orders"], color="green", linestyle="--",
               label="Average daily orders")
    ax.set_xlabel("Day of horizon (day 0 = Monday)")
    ax.set_ylabel("Predicted orders")
    ax.set_title(f"Order fluctuation curve: {project.name}")
    ax.grid(alpha=0.3, axis="y")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def _build_markdown(project: Project, prediction: dict, results: dict, model: dict,
                    be_chart_name: str, flu_chart_name: str) -> str:
    out: list[str] = []
    add = out.append
    orders = model["predicted_daily_orders"]
    price = model["avg_item_price"]
    be = model["break_even_daily_orders"]
    fluct = prediction["fluctuation"]

    add(f"# Feasibility Report: {project.name}")
    add("")
    add("## 1. Store Overview")
    add("")
    cat_text = ", ".join(f"{k} ({v:.0%})" for k, v in project.categories.items()) or "N/A"
    out.extend(_table(["Item", "Value"], [
        ["City", project.city or "N/A"],
        ["Region", project.area or "N/A"],
        ["Business district type", project.business_circle_type or "N/A"],
        ["Coordinates (lat, lon)", f"{project.latitude:.5f}, {project.longitude:.5f}"],
        ["Category composition", cat_text],
    ]))
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    out.extend(_table(["KPI", "Value"], [
        ["Average daily orders", f"{orders:.1f}"],
        ["Customer unit price (after subsidy)", _money(price)],
        ["Gross profit margin", f"{model['gross_profit_margin']:.1%}"],
        ["Net profit (monthly)", _money(model["net_profit"])],
        ["Payback period", _months(model["payback_period_months"])],
    ]))
    add("")

    add("## 3. Order Volume Forecast Chain")
    add("")
    out.extend(_table(["Stage", "Value"], [
        ["Exposure (daily customers x location factor)", f"{prediction['exposure']:.1f}"],
        ["Location factor", f"{prediction['location_factor']:.2f}"],
        ["Category match factor", f"{prediction['category_match_factor']:.3f}"],
        ["Category influence factor", f"{prediction['category_influence']:.2f}"],
        ["In-store conversion rate", f"{prediction['in_store_conversion_rate']:.1%}"],
        ["Platform subsidy rate", f"{prediction['platform_subsidy_rate']:.1%}"],
        ["Price elasticity coefficient", f"{prediction['price_elasticity']:.2f}"],
        ["Subsidy demand uplift", f"{prediction['subsidy_uplift']:.3f}"],
        ["Price factor", f"{prediction['price_factor']:.3f}"],
        ["Order conversion rate", f"{prediction['order_conversion_rate']:.1%}"],
        ["Predicted daily orders", f"{prediction['predicted_daily_orders']:.1f}"],
    ]))
    add("")

    add("## 4. Order Fluctuation by Period")
    add("")
    out.extend(_table(["Period", "Average daily orders"], [
        ["Weekday (Mon-Fri)", f"{fluct['weekday']:.1f}"],
        ["Weekend (Sat-Sun)", f"{fluct['weekend']:.1f}"],
        ["Holiday", f"{fluct['holiday']:.1f}"],
    ]))
    add("")
    add(f"![Order fluctuation curve]({flu_chart_name})")
    add("")

    add("## 5. Cost Structure")
    add("")
    breakdown = model["monthly_cost_breakdown"]
    rows = [[k.replace("_", " ").capitalize(), _money(v)] for k, v in breakdown.items()]
    rows.append(["Total monthly variable costs", _money(model["monthly_variable_costs"])])
    rows.append(["Total monthly fixed costs", _money(model["monthly_fixed_costs"])])
    rows.append(["Monthly revenue", _money(model["monthly_revenue"])])
    out.extend(_table(["Cost item (monthly)", "Amount"], rows))
    add("")
    out.extend(_table(["Unit metric", "Value"], [
        ["Variable cost per order", _money(model["variable_cost_per_order"])],
        ["Contribution per order", _money(model["contribution_per_order"])],
        ["Contribution margin ratio", f"{model['contribution_margin_ratio']:.1%}"],
    ]))
    add("")
    add("### Category contribution")
    add("")
    cat_rows = [
        [name, f"{info['share']:.1%}", _money(info["unit_contribution"]),
         _money(info["monthly_contribution"])]
        for name, info in model["category_contribution"].items()
    ]
    out.extend(_table(["Category", "Share", "Unit contribution", "Monthly contribution"], cat_rows))
    add("")

    add("## 6. Break-even Analysis")
    add("")
    if be != _INF and orders > 0:
        safety = (orders - be) / orders
        safety_text = f"{safety:.1%}"
        be_text = f"{be:.1f}"
    else:
        safety_text = "N/A"
        be_text = "Not reachable (non-positive contribution)" if be == _INF else f"{be:.1f}"
    out.extend(_table(["Metric", "Value"], [
        ["Break-even daily orders", be_text],
        ["Forecast daily orders", f"{orders:.1f}"],
        ["Safety margin", safety_text],
    ]))
    add("")
    add(f"![Break-even chart]({be_chart_name})")
    add("")
    add("### Sensitivity ranking (net profit swing for +/-10% change)")
    add("")
    sens = results.get("sensitivity_analysis", [])
    out.extend(_table(["Rank", "Factor", "Net profit swing"], [
        [str(i + 1), name, _money(value)] for i, (name, value) in enumerate(sens)
    ]))
    add("")
    add("### Key factors affecting profitability")
    add("")
    for i, (name, _) in enumerate(sens[:3], start=1):
        add(f"{i}. {name}")
    add("")

    add("## 7. Suggestions")
    add("")
    for i, text in enumerate(results.get("suggestions", []), start=1):
        add(f"{i}. {text}")
    add("")
    return "\n".join(out)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Generate the Markdown feasibility report and charts.

    Returns the path (str) of the written .md file.
    """
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)
    orders = float(results["predicted_daily_orders"])
    price = float(results["avg_item_price"])
    model = build_cost_model(project, orders, price)

    be_chart_name = f"{project.name}_break_even_chart.png"
    flu_chart_name = f"{project.name}_fluctuation_chart.png"
    _draw_break_even_chart(project, model, orders, price, EVALUATION_DIR / be_chart_name)
    _draw_fluctuation_chart(project, prediction, EVALUATION_DIR / flu_chart_name)

    markdown = _build_markdown(project, prediction, results, model, be_chart_name, flu_chart_name)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
