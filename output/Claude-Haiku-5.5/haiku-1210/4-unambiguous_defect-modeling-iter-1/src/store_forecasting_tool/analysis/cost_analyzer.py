"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Sequence, Tuple

from ..core.project_models import Project
from .benchmarks import BENCHMARKS, BenchmarkValue
from .prediction_engine import simulate_orders

DAYS_PER_MONTH = 30
EQUIPMENT_DEPRECIATION_MONTHS = 60
MAX_PAYBACK_MONTHS = 999.0
BREAK_EVEN_CAP = 1_000_000.0
SENSITIVITY_STEP = 0.10
MAX_SUGGESTIONS = 5
SCENARIO_POINTS = 9

# Tiered cost structure: (minimum average daily orders, ingredient discount, description)
TIERED_INGREDIENT_RULES: Tuple[Tuple[float, float, str], ...] = (
    (0.0, 0.00, "Base tier: standard ingredient purchasing"),
    (300.0, 0.03, "Bulk-purchasing tier: at least 300 orders/day gives a 3% ingredient discount"),
    (500.0, 0.05, "Bulk-purchasing tier: at least 500 orders/day gives a 5% ingredient discount"),
)

# (project attribute, human readable factor name)
SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Daily customer exposure"),
    ("conversion_rate", "In-store conversion rate"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
)
RATIO_CAPPED_FACTORS = frozenset(
    {"conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio", "commission_rate", "platform_fee_rate"}
)
FORECAST_PARAMETER_KEYS = (
    "platform_subsidy_rate",
    "price_elasticity_coefficient",
    "category_influence_factor",
)

ISSUE_TEMPLATES: Mapping[str, str] = {
    "gross_profit_margin": (
        "Gross profit margin is {actual} against a benchmark of {bench}: renegotiate ingredient and "
        "packaging supply contracts and tighten portion control."
    ),
    "net_profit_margin": (
        "Net profit margin is {actual} against a benchmark of {bench}: review the fixed cost base "
        "and pricing of the best-selling items."
    ),
    "ingredient_cost_ratio": (
        "Ingredient cost ratio is {actual} against a benchmark of {bench}: review recipe costing, "
        "menu pricing and the bulk purchasing tiers."
    ),
    "rent_to_revenue": (
        "Rent takes {actual} of revenue against a benchmark of {bench}: renegotiate the lease or "
        "raise sales volume to dilute rent."
    ),
    "labor_to_revenue": (
        "Labor cost is {actual} of revenue against a benchmark of {bench}: optimise shift scheduling "
        "for peak and off-peak hours."
    ),
    "marketing_to_revenue": (
        "Marketing spend is {actual} of revenue against a benchmark of {bench}: move spend towards "
        "channels with the best conversion."
    ),
    "conversion_rate": (
        "In-store conversion of {actual} is below the benchmark of {bench}: improve storefront "
        "presentation, product mix and service speed."
    ),
    "payback_period_months": (
        "Payback period of {actual} exceeds the {bench} target: reduce the initial investment or "
        "increase order volume."
    ),
}

SENSITIVITY_LABELS: Mapping[str, str] = {name: label for name, label in SENSITIVITY_FACTORS}


def ingredient_discount_for(daily_orders: float) -> float:
    """Ingredient discount reached at the given average daily order volume."""
    discount = 0.0
    for threshold, rate, _ in TIERED_INGREDIENT_RULES:
        if daily_orders >= threshold:
            discount = rate
    return discount


def unit_economics(project: Project, daily_orders: float) -> Dict[str, float]:
    """Per-order variable costs and contribution at a given order volume."""
    price = float(project.avg_item_price)
    discount = ingredient_discount_for(daily_orders)
    ingredient = price * float(project.ingredient_cost_ratio) * (1.0 - discount)
    packaging = price * float(project.packaging_cost_ratio)
    commission = price * float(project.commission_rate)
    platform_fee = price * float(project.platform_fee_rate)
    variable = ingredient + packaging + commission + platform_fee
    return {
        "ingredient_per_order": ingredient,
        "packaging_per_order": packaging,
        "commission_per_order": commission,
        "platform_fee_per_order": platform_fee,
        "variable_per_order": variable,
        "contribution_per_order": price - variable,
        "ingredient_discount": discount,
    }


def monthly_fixed_costs(project: Project) -> Dict[str, float]:
    """Fixed monthly costs: rent, core labor, marketing and equipment depreciation."""
    depreciation = max(0.0, float(project.initial_investment)) / EQUIPMENT_DEPRECIATION_MONTHS
    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    total = rent + labor + marketing + depreciation
    return {
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "equipment_depreciation": depreciation,
        "total": total,
    }


def _ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator > 0 else 0.0


def _break_even_daily_orders(contribution_per_order: float, fixed_monthly: float) -> float:
    if contribution_per_order <= 0:
        return BREAK_EVEN_CAP
    value = fixed_monthly / (DAYS_PER_MONTH * contribution_per_order)
    return min(value, BREAK_EVEN_CAP)


def _scenario_volumes(daily_orders: float, break_even: float) -> List[float]:
    candidates = [daily_orders * 1.5, 10.0]
    if break_even < BREAK_EVEN_CAP:
        candidates.append(break_even * 1.5)
    else:
        candidates.append(daily_orders * 2.0)
    upper = max(candidates)
    step = upper / (SCENARIO_POINTS - 1)
    return [round(step * i, 2) for i in range(SCENARIO_POINTS)]


def _break_even_scenarios(project: Project, fixed_total: float, volumes: Sequence[float]) -> List[Dict[str, float]]:
    rows: List[Dict[str, float]] = []
    price = float(project.avg_item_price)
    for volume in volumes:
        econ = unit_economics(project, volume)
        monthly_orders = volume * DAYS_PER_MONTH
        revenue = monthly_orders * price
        total_cost = fixed_total + monthly_orders * econ["variable_per_order"]
        profit = revenue - total_cost
        rows.append(
            {
                "orderVolume": round(volume, 2),
                "revenue": round(revenue, 2),
                "totalCost": round(total_cost, 2),
                "profit": round(profit, 2),
            }
        )
    return rows


def _benchmark_comparison(values: Mapping[str, float]) -> Dict[str, Dict[str, Any]]:
    result: Dict[str, Dict[str, Any]] = {}
    for metric, actual in values.items():
        bench: BenchmarkValue = BENCHMARKS[metric]
        if bench.higher_is_better:
            status = "meets" if actual >= bench.value else "below"
        else:
            status = "meets" if actual <= bench.value else "above"
        result[metric] = {
            "actual": round(float(actual), 4),
            "benchmark": bench.value,
            "status": status,
            "source": bench.source,
        }
    return result


def analyze_costs_and_profits(project: Project, prediction_results: Mapping[str, Any]) -> Dict[str, Any]:
    """Compute unit economics, monthly profit, payback, break-even and benchmark comparison."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    price = float(project.avg_item_price)
    econ = unit_economics(project, daily_orders)
    fixed = monthly_fixed_costs(project)

    monthly_orders = daily_orders * DAYS_PER_MONTH
    revenue = monthly_orders * price
    ingredient_monthly = monthly_orders * econ["ingredient_per_order"]
    packaging_monthly = monthly_orders * econ["packaging_per_order"]
    commission_monthly = monthly_orders * (econ["commission_per_order"] + econ["platform_fee_per_order"])
    cogs = ingredient_monthly + packaging_monthly
    gross_profit = revenue - cogs
    gross_margin = _ratio(gross_profit, revenue)
    variable_total = cogs + commission_monthly
    contribution = revenue - variable_total
    net_profit = contribution - fixed["total"]
    net_margin = _ratio(net_profit, revenue)

    initial = max(0.0, float(project.initial_investment))
    if initial <= 0:
        payback = 0.0
        payback_note = "No initial investment specified."
    elif net_profit > 0:
        payback = min(initial / net_profit, MAX_PAYBACK_MONTHS)
        payback_note = "Store pays back its investment at the forecast volume."
    else:
        payback = MAX_PAYBACK_MONTHS
        payback_note = "Store never pays back at the forecast volume (capped value)."

    break_even = _break_even_daily_orders(econ["contribution_per_order"], fixed["total"])
    volumes = _scenario_volumes(daily_orders, break_even)
    scenarios = _break_even_scenarios(project, fixed["total"], volumes)

    category_contribution = {
        str(name): round(float(ratio) * contribution, 2) for name, ratio in project.categories.items()
    }

    benchmark_values = {
        "gross_profit_margin": gross_margin,
        "net_profit_margin": net_margin,
        "ingredient_cost_ratio": float(project.ingredient_cost_ratio) * (1.0 - econ["ingredient_discount"]),
        "rent_to_revenue": _ratio(fixed["rent"], revenue),
        "labor_to_revenue": _ratio(fixed["labor"], revenue),
        "marketing_to_revenue": _ratio(fixed["marketing"], revenue),
        "conversion_rate": float(project.conversion_rate),
        "payback_period_months": payback,
    }

    return {
        "predicted_daily_orders": round(daily_orders, 2),
        "avg_item_price": round(price, 2),
        "customer_unit_price": round(float(prediction_results.get("customer_unit_price", price)), 2),
        "monthly_revenue": round(revenue, 2),
        "gross_profit": round(gross_profit, 2),
        "gross_profit_margin": round(gross_margin, 4),
        "contribution_per_order": round(econ["contribution_per_order"], 2),
        "contribution_margin_ratio": round(_ratio(econ["contribution_per_order"], price), 4),
        "ingredient_discount": round(econ["ingredient_discount"], 4),
        "fixed_costs": {k: round(v, 2) for k, v in fixed.items()},
        "variable_costs": {
            "ingredients": round(ingredient_monthly, 2),
            "packaging": round(packaging_monthly, 2),
            "commission_and_platform_fees": round(commission_monthly, 2),
        },
        "net_profit": round(net_profit, 2),
        "net_profit_margin": round(net_margin, 4),
        "payback_period_months": round(payback, 2),
        "payback_note": payback_note,
        "break_even_order_volume": round(break_even, 2),
        "break_even_scenarios": scenarios,
        "category_contribution": category_contribution,
        "benchmark_comparison": _benchmark_comparison(benchmark_values),
        "period_daily_orders": dict(prediction_results.get("period_daily_orders", {})),
        "volume_curves": list(prediction_results.get("volume_curves", [])),
        "forecast_parameters": dict(prediction_results.get("forecast_parameters", {})),
    }


def _forecast_params(analysis_results: Mapping[str, Any]) -> Dict[str, float]:
    params = analysis_results.get("forecast_parameters") or {}
    return {key: float(params[key]) for key in FORECAST_PARAMETER_KEYS if key in params}


def _net_profit_for(project: Project, params: Mapping[str, float]) -> float:
    prediction = simulate_orders(project, **dict(params))
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _gap(bench: BenchmarkValue, actual: float) -> float:
    if bench.value <= 0:
        return 0.0
    if bench.higher_is_better:
        return max(0.0, (bench.value - actual) / bench.value)
    return max(0.0, (actual - bench.value) / bench.value)


def _format_metric(metric: str, value: float) -> str:
    if metric == "payback_period_months":
        return f"{value:.1f} months"
    return f"{value:.1%}"


def _build_suggestions(
    analysis_results: Mapping[str, Any],
    sensitivity: Sequence[Tuple[str, float]],
) -> List[str]:
    issues: List[Tuple[float, str]] = []
    comparison = analysis_results["benchmark_comparison"]

    for metric, template in ISSUE_TEMPLATES.items():
        entry = comparison.get(metric)
        if entry is None:
            continue
        bench = BENCHMARKS[metric]
        severity = _gap(bench, float(entry["actual"]))
        if severity > 0:
            text = template.format(
                actual=_format_metric(metric, float(entry["actual"])),
                bench=_format_metric(metric, float(bench.value)),
            )
            issues.append((severity, text))

    net_profit = float(analysis_results["net_profit"])
    if net_profit < 0:
        issues.append(
            (
                1.0,
                f"Monthly net profit is {net_profit:,.0f}: the forecast volume does not cover fixed costs. "
                f"Reach {float(analysis_results['break_even_order_volume']):.1f} orders/day or cut fixed costs.",
            )
        )

    ranked = [text for _, text in sorted(issues, key=lambda item: -item[0])]
    if not ranked:
        ranked.append("All monitored metrics are within benchmark ranges; keep tracking them monthly.")

    if sensitivity and sensitivity[0][1] > 0:
        top_name, top_impact = sensitivity[0]
        sensitivity_line = (
            f"Most sensitive driver is '{top_name}': a 10% change moves monthly net profit by about "
            f"{top_impact:,.0f}; prioritise managing it."
        )
        if len(ranked) >= MAX_SUGGESTIONS:
            ranked = ranked[: MAX_SUGGESTIONS - 1]
        ranked.append(sensitivity_line)

    return ranked[:MAX_SUGGESTIONS]


def perform_sensitivity_analysis(project: Project, analysis_results: Mapping[str, Any]) -> Dict[str, Any]:
    """Rank factors by their impact on monthly net profit and derive improvement suggestions.

    Every factor is increased by 10% (ratios capped at 1.0) and the full forecast-and-cost
    chain is re-run. ``sensitivity_analysis`` is a list of (factor name, impact) pairs
    sorted by impact, where impact is the absolute change in monthly net profit.
    """
    if "benchmark_comparison" not in analysis_results or "break_even_scenarios" not in analysis_results:
        analysis_results = analyze_costs_and_profits(
            project, simulate_orders(project, **_forecast_params(analysis_results))
        )

    params = _forecast_params(analysis_results)
    base_net = _net_profit_for(project, params)

    impacts: List[Tuple[str, float]] = []
    for attribute, label in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, attribute))
        if base_value == 0:
            impact = 0.0
        else:
            new_value = base_value * (1.0 + SENSITIVITY_STEP)
            if attribute in RATIO_CAPPED_FACTORS:
                new_value = min(new_value, 1.0)
            changed = project.copy_with(**{attribute: new_value})
            impact = _net_profit_for(changed, params) - base_net
        impacts.append((label, round(abs(impact), 2)))

    impacts.sort(key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(analysis_results, impacts)
    return {"suggestions": suggestions, "sensitivity_analysis": impacts}
