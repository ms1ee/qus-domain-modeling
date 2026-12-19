"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    BREAK_EVEN_CAP_ORDERS,
    DAYS_PER_MONTH,
    describe_payback,
)
from ..core.benchmarks import evaluate_benchmarks, format_metric  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _safe_stem(name: str) -> str:
    stem = re.sub(r'[\\/:*?"<>|]+', "_", str(name).strip())
    return stem or "project"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _md_table(headers: list[str], rows: list[list[object]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _draw_break_even_chart(analysis_results: dict, path: Path, title: str) -> None:
    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    contribution = float(analysis_results["contribution_per_order"])
    fixed = float(analysis_results["monthly_fixed_costs"])
    break_even = float(analysis_results["break_even_daily_orders"])
    variable_per_order = price - contribution

    x_max = max(orders * 2.0, 10.0)
    if break_even < BREAK_EVEN_CAP_ORDERS:
        x_max = max(x_max, break_even * 1.5)
    xs = [x_max * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    total_cost = [fixed + x * DAYS_PER_MONTH * variable_per_order for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, total_cost, label="Monthly total cost", color="tab:orange")

    scenarios = [0.5, 0.75, 1.0, 1.25, 1.5]
    scenario_orders = [orders * s for s in scenarios]
    ax.scatter(
        scenario_orders,
        [o * DAYS_PER_MONTH * price for o in scenario_orders],
        color="tab:green",
        zorder=5,
        label="Order volume scenarios (50%-150%)",
    )
    if 0 < break_even < x_max:
        ax.axvline(break_even, linestyle="--", color="red", label=f"Break-even: {break_even:.1f} orders/day")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {title}")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart; return the report path."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    stem = _safe_stem(project.name)
    chart_path = EVALUATION_DIR / f"{stem}_break_even_chart.png"
    report_path = EVALUATION_DIR / f"{stem}_feasibility_report.md"

    _draw_break_even_chart(analysis_results, chart_path, project.name)

    r = analysis_results
    be = float(r["break_even_daily_orders"])
    be_text = f"{be:.1f}" if be < BREAK_EVEN_CAP_ORDERS else "Not reachable"
    sections: list[str] = []

    sections.append(f"# Feasibility Analysis Report: {project.name}")

    sections.append(
        "## 1. Store Profile\n\n"
        + _md_table(
            ["Item", "Value"],
            [
                ["City", project.city],
                ["Region / area", project.area],
                ["Business district type", project.business_circle_type],
                ["Longitude / latitude", f"{project.longitude:.5f} / {project.latitude:.5f}"],
                ["Average item price", _money(project.avg_item_price)],
                ["Daily passing customers", f"{project.daily_customers:,.0f}"],
                ["Initial investment", _money(project.initial_investment)],
            ],
        )
    )

    category_rows = [[name, f"{share:.1%}"] for name, share in project.categories.items()]
    sections.append(
        "## 2. Category Composition\n\n"
        + (_md_table(["Category", "Share"], category_rows) if category_rows else "No category data provided.")
    )

    sections.append(
        "## 3. Key Performance Indicators\n\n"
        + _md_table(
            ["Indicator", "Value"],
            [
                ["Average daily orders", f"{r['predicted_daily_orders']:.1f}"],
                ["Customer unit price", _money(r["avg_item_price"])],
                ["Monthly revenue", _money(r["monthly_revenue"])],
                ["Gross profit margin", f"{r['gross_profit_margin']:.1%}"],
                ["Net profit (monthly)", _money(r["net_profit"])],
                ["Net profit margin", f"{r['net_profit_margin']:.1%}"],
                ["Payback period", describe_payback(r["payback_period_months"])],
                ["Break-even daily orders", be_text],
                ["Margin of safety", f"{r['margin_of_safety']:.1%}"],
            ],
        )
    )

    fixed_rows = [[k.replace("_", " ").capitalize(), _money(v)] for k, v in r["fixed_cost_breakdown"].items()]
    variable_rows = [[k.replace("_", " ").capitalize(), _money(v)] for k, v in r["variable_cost_breakdown"].items()]
    sections.append(
        "## 4. Cost Structure\n\n"
        "### Fixed costs (monthly)\n\n"
        + _md_table(["Item", "Amount"], fixed_rows + [["Total", _money(r["monthly_fixed_costs"])]])
        + "\n\n### Variable costs (monthly)\n\n"
        + _md_table(["Item", "Amount"], variable_rows + [["Total", _money(r["monthly_variable_costs"])]])
    )

    contrib_rows = [
        [name, f"{info['order_share']:.1%}", _money(info["unit_contribution"]), _money(info["monthly_contribution"])]
        for name, info in r.get("category_unit_contributions", {}).items()
    ]
    sections.append(
        "## 5. Contribution Margin by Category\n\n"
        + (
            _md_table(["Category", "Order share", "Unit contribution", "Monthly contribution"], contrib_rows)
            if contrib_rows
            else "No category data provided."
        )
        + f"\n\nContribution per order (blended): {_money(r['contribution_per_order'])}"
    )

    tiers = r.get("tiers_applied", [])
    sections.append(
        "## 6. Break-even Analysis\n\n"
        f"![Break-even chart]({chart_path.name})\n\n"
        f"Break-even volume: **{be_text}** orders per day. The chart shows monthly revenue and "
        "total cost against order volume, with the 50%-150% scenarios marked.\n\n"
        + ("Tiered cost structure applied:\n\n" + "\n".join(f"- {t}" for t in tiers) if tiers else "No cost tiers applied at the current volume.")
    )

    sensitivity = r.get("sensitivity_analysis")
    if sensitivity:
        sens_rows = [[i, name, _money(value)] for i, (name, value) in enumerate(sensitivity, start=1)]
        top = sensitivity[:3]
        sections.append(
            "## 7. Sensitivity Ranking\n\n"
            "Swing in monthly net profit when each factor moves by +/-10%:\n\n"
            + _md_table(["Rank", "Factor", "Net profit swing"], sens_rows)
            + "\n\n**Key factors affecting profitability:**\n\n"
            + "\n".join(f"- {name} (swing {_money(value)})" for name, value in top)
        )

    benchmark_rows = []
    for item in evaluate_benchmarks(r.get("benchmark_metrics", {})):
        status = "Adverse" if item["adverse"] else ("Within range" if item["status"] == "within" else "Favourable")
        benchmark_rows.append(
            [
                item["label"],
                format_metric(item["metric"], item["value"]),
                f"{format_metric(item['metric'], item['low'])} - {format_metric(item['metric'], item['high'])}",
                status,
            ]
        )
    if benchmark_rows:
        sections.append(
            "## 8. Benchmark Comparison\n\n"
            + _md_table(["Metric", "Value", "Benchmark range", "Assessment"], benchmark_rows)
        )

    suggestions = r.get("suggestions")
    if suggestions:
        sections.append(
            "## 9. Operational Recommendations\n\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(suggestions, start=1))
        )

    sections.append(
        "## 10. Assumptions\n\n"
        "- Net profit and cost figures are monthly; a month is 30 days.\n"
        "- Depreciation is the initial investment spread over 36 months.\n"
        "- Platform subsidies lower the customer unit price and lift volume through the price elasticity coefficient.\n"
        "- Weekly and holiday curves come from an STL-style decomposition of a simulated demand history."
    )

    report_path.write_text("\n\n".join(sections) + "\n", encoding="utf-8")
    return str(report_path)
