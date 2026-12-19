"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from pathlib import Path

from ..analysis.cost_analyzer import (
    DAYS_PER_MONTH,
    FACTOR_ORDER,
    PAYBACK_CAP_MONTHS,
    UNREACHABLE_ORDERS,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _draw_break_even_chart(project: Project, results: dict) -> Path:
    """Draw total revenue vs. total cost against daily orders and save as PNG."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    price = float(results.get("avg_item_price", project.avg_item_price))
    fixed = float(results.get("fixed_costs", 0.0))
    var_ratio = float(results.get("variable_cost_ratio", 0.0))
    predicted = float(results.get("predicted_daily_orders", 0.0))
    break_even = float(results.get("break_even_daily_orders", 0.0))

    x_max = max(predicted * 2.0, 10.0)
    if break_even < UNREACHABLE_ORDERS:
        x_max = max(x_max, break_even * 1.5)
    x = np.linspace(0.0, x_max, 200)
    monthly_revenue = x * DAYS_PER_MONTH * price
    total_cost = fixed + monthly_revenue * var_ratio

    fig, ax = plt.subplots(figsize=(8, 5))
    try:
        ax.plot(x, monthly_revenue, label="Monthly revenue", color="tab:blue")
        ax.plot(x, total_cost, label="Total cost", color="tab:red")
        if break_even < x_max:
            ax.axvline(break_even, color="gray", linestyle="--", label="Break-even orders")
            ax.scatter(
                [break_even],
                [fixed + break_even * DAYS_PER_MONTH * price * var_ratio],
                zorder=5,
            )
        if predicted > 0:
            ax.axvline(predicted, color="green", linestyle=":", label="Predicted daily orders")
        ax.set_xlabel("Daily orders")
        ax.set_ylabel("Monthly amount (CNY)")
        ax.set_title(f"Break-even analysis: {project.name}")
        ax.legend()
        ax.grid(True, alpha=0.3)

        EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
        chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
        fig.tight_layout()
        fig.savefig(chart_path, dpi=120)
    finally:
        plt.close(fig)
    return chart_path


def _num(value: float) -> str:
    """Plain numeric formatting used for every numeric cell in the report."""
    return f"{value:.2f}"


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _payback_text(months: float) -> str:
    if months >= PAYBACK_CAP_MONTHS:
        return "Not recovered within the modelled horizon"
    return f"{months:.1f} months"


def _table_cell(text: str) -> str:
    """Make text safe for use inside a Markdown table cell."""
    return str(text).replace("|", "/").replace("\n", " ").strip()


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Generate a Markdown feasibility report (text and tables only).

    The break-even chart is written alongside the report, but the Markdown
    itself contains no images or lists. Returns the path of the written .md file.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    try:
        _draw_break_even_chart(project, results)
    except Exception:  # chart is auxiliary; never block the Markdown export
        pass

    predicted = float(results.get("predicted_daily_orders", 0.0))
    break_even_daily = float(results.get("break_even_daily_orders", 0.0))
    reachable = break_even_daily < UNREACHABLE_ORDERS
    safety_margin = (predicted - break_even_daily) / predicted if predicted > 0 and reachable else 0.0
    ranking = list(results.get("sensitivity_analysis", []))
    rank_of = {name: idx + 1 for idx, (name, _) in enumerate(ranking)}
    impact_of = dict(ranking)

    lines: list[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("## 1. Project Overview")
    add("")
    add("| Item | Value |")
    add("|---|---|")
    add(f"| City | {_table_cell(project.city)} |")
    add(f"| Region | {_table_cell(project.area)} |")
    add(f"| Business district type | {_table_cell(project.business_circle_type)} |")
    add(f"| Longitude / Latitude | {project.longitude:.6f} / {project.latitude:.6f} |")
    add(f"| Average item price (CNY) | {_num(project.avg_item_price)} |")
    add(f"| Daily customers (exposure base) | {_num(project.daily_customers)} |")
    add(f"| In-store conversion rate | {_pct(project.conversion_rate)} |")
    add(f"| Initial investment (CNY) | {_num(project.initial_investment)} |")
    add("")

    add("## 2. Category Composition")
    add("")
    add("| Category | Share |")
    add("|---|---|")
    for cat, ratio in project.categories.items():
        add(f"| {_table_cell(cat)} | {_pct(ratio)} |")
    add("")

    add("## 3. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("|---|---|")
    add(f"| Average daily orders | {_num(predicted)} |")
    add(f"| Customer unit price (CNY) | {_num(float(results.get('customer_unit_price', project.avg_item_price)))} |")
    add(f"| Gross profit margin | {_pct(float(results.get('gross_profit_margin', 0.0)))} |")
    add(f"| Monthly net profit (CNY) | {_num(float(results.get('net_profit', 0.0)))} |")
    add(f"| Payback period | {_payback_text(float(results.get('payback_period_months', 0.0)))} |")
    add("")

    add("## 4. Cost Structure")
    add("")
    add("| Cost item | Monthly amount (CNY) | Type |")
    add("|---|---|---|")
    breakdown = results.get("cost_breakdown", {})
    cost_rows = [
        ("Ingredients", "ingredient", "Variable"),
        ("Packaging", "packaging", "Variable"),
        ("Commission", "commission", "Variable"),
        ("Platform fee", "platform_fee", "Variable"),
        ("Rent", "rent", "Fixed"),
        ("Core labor", "labor", "Fixed"),
        ("Marketing", "marketing", "Fixed"),
        ("Equipment depreciation", "depreciation", "Fixed"),
    ]
    for label, key, kind in cost_rows:
        add(f"| {label} | {_num(float(breakdown.get(key, 0.0)))} | {kind} |")
    add("")

    add("## 5. Break-even Analysis")
    add("")
    add("| Metric | Value |")
    add("|---|---|")
    add(f"| Break-even reachable (1 = yes, 0 = no) | {1 if reachable else 0} |")
    add(f"| Contribution per order (CNY) | {_num(float(results.get('contribution_per_order', 0.0)))} |")
    add(f"| Break-even daily orders | {_num(break_even_daily)} |")
    add(f"| Break-even monthly revenue (CNY) | {_num(float(results.get('break_even_monthly_revenue', 0.0)))} |")
    add(f"| Predicted daily orders | {_num(predicted)} |")
    add(f"| Safety margin (%) | {_num(safety_margin * 100)} |")
    add("")

    add("## 6. Key Profitability Factors (Input Order)")
    add("")
    add("| Factor | Impact on monthly net profit (CNY, +/-10%) | Impact rank |")
    add("|---|---|---|")
    for factor in FACTOR_ORDER:
        impact = float(impact_of.get(factor, 0.0))
        add(f"| {factor} | {_num(impact)} | {rank_of.get(factor, '-')} |")
    add("")

    add("## 7. Sensitivity Ranking")
    add("")
    add("| Rank | Factor | Impact (CNY per month) |")
    add("|---|---|---|")
    for idx, (name, impact) in enumerate(ranking, start=1):
        add(f"| {idx} | {name} | {_num(float(impact))} |")
    add("")

    add("## 8. Improvement Suggestions")
    add("")
    add("| No. | Suggestion |")
    add("|---|---|")
    for idx, suggestion in enumerate(results.get("suggestions", []), start=1):
        add(f"| {idx} | {_table_cell(suggestion)} |")
    add("")

    add("## 9. Conclusion")
    add("")
    if float(results.get("net_profit", 0.0)) > 0 and predicted >= break_even_daily:
        verdict = "The project is financially feasible under the current assumptions."
    else:
        verdict = "The project is not yet financially feasible under the current assumptions."
    add(verdict)
    add("")

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return str(md_path)
