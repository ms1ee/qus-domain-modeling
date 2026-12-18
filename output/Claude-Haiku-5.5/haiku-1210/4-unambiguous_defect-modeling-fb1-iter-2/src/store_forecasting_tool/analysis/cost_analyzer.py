"""Cost structure analysis, profitability, break-even and sensitivity analysis."""
from __future__ import annotations

import math
from typing import Any

from ..core.project_models import Project
from ..core.validation import BENCHMARKS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH: int = 30
DEPRECIATION_MONTHS: int = 36
SENSITIVITY_CHANGE: float = 0.10

# Tiered cost structures: (threshold, discount, description), thresholds ascending.
INGREDIENT_BULK_TIERS: tuple[tuple[float, float, str], ...] = (
    (0.0, 0.00, "Standard purchasing: no ingredient bulk discount"),
    (50000.0, 0.03, "Monthly revenue >= 50,000 yuan: 3% ingredient bulk discount"),
    (100000.0, 0.06, "Monthly revenue >= 100,000 yuan: 6% ingredient bulk discount"),
)
DELIVERY_SUBSIDY_TIERS: tuple[tuple[float, float, str], ...] = (
    (0.0, 0.00, "Below 3,000 monthly orders: no platform fee subsidy"),
    (3000.0, 0.02, "Monthly orders >= 3,000: 2 percentage-point platform fee subsidy"),
)

SENSITIVITY_FACTORS: tuple[str, ...] = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "platform_subsidy_rate",
    "price_elasticity_coefficient",
    "category_influence_factor",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
)

PASSTHROUGH_KEYS: tuple[str, ...] = (
    "exposure_volume",
    "location_factor",
    "category_match",
    "category_influence_factor",
    "in_store_conversion_rate",
    "order_conversion_rate",
    "platform_subsidy_rate",
    "price_elasticity_coefficient",
    "period_order_curves",
    "weekday_profile",
    "decomposition_method",
)


def _select_tier(tiers: tuple[tuple[float, float, str], ...], value: float) -> tuple[float, str]:
    rate, note = tiers[0][1], tiers[0][2]
    for threshold, tier_rate, description in tiers:
        if value >= threshold:
            rate, note = tier_rate, description
    return rate, note


def _payback_months(investment: float, monthly_cash_flow: float) -> float:
    if investment <= 0:
        return 0.0
    if monthly_cash_flow <= 0:
        return math.inf
    return investment / monthly_cash_flow


def _safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _resolve_prediction(project: Project, prediction_results: Any) -> dict:
    if (
        prediction_results
        and "predicted_daily_orders" in prediction_results
        and "customer_unit_price" in prediction_results
    ):
        return dict(prediction_results)
    return predict_daily_orders(project)


def _evaluate(project: Project, prediction: dict) -> dict:
    """Full monthly profit model for a given prediction."""
    orders = float(prediction["predicted_daily_orders"])
    price = float(prediction["customer_unit_price"])
    monthly_orders = orders * DAYS_PER_MONTH
    revenue = monthly_orders * price

    ingredient_discount, ingredient_note = _select_tier(INGREDIENT_BULK_TIERS, revenue)
    platform_discount, delivery_note = _select_tier(DELIVERY_SUBSIDY_TIERS, monthly_orders)

    variable_breakdown = {
        "ingredient": revenue * project.ingredient_cost_ratio * (1.0 - ingredient_discount),
        "packaging": revenue * project.packaging_cost_ratio,
        "commission": revenue * project.commission_rate,
        "platform_fee": revenue * max(0.0, project.platform_fee_rate - platform_discount),
    }
    fixed_breakdown = {
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": project.initial_investment / DEPRECIATION_MONTHS,
    }

    variable_cost = sum(variable_breakdown.values())
    fixed_cost = sum(fixed_breakdown.values())
    cash_fixed_cost = fixed_cost - fixed_breakdown["depreciation"]
    gross_profit = revenue - variable_cost
    net_profit = gross_profit - fixed_cost
    monthly_cash_flow = gross_profit - cash_fixed_cost
    payback = _payback_months(project.initial_investment, monthly_cash_flow)

    variable_per_order = _safe_div(variable_cost, monthly_orders)
    unit_contribution = price - variable_per_order
    contribution_ratio = _safe_div(unit_contribution, price)
    if unit_contribution > 0:
        break_even_monthly = fixed_cost / unit_contribution
    else:
        break_even_monthly = math.inf
    break_even_daily = break_even_monthly / DAYS_PER_MONTH

    normalized = project.normalized_categories()
    category_contributions = {
        name: unit_contribution * share for name, share in normalized.items()
    }

    result: dict[str, Any] = {
        key: prediction[key] for key in PASSTHROUGH_KEYS if key in prediction
    }
    result.update(
        {
            "predicted_daily_orders": orders,
            "avg_item_price": price,
            "customer_unit_price": price,
            "monthly_orders": monthly_orders,
            "monthly_revenue": revenue,
            "monthly_variable_cost": variable_cost,
            "monthly_fixed_cost": fixed_cost,
            "monthly_gross_profit": gross_profit,
            "gross_profit_margin": _safe_div(gross_profit, revenue),
            "net_profit": net_profit,
            "net_profit_margin": _safe_div(net_profit, revenue),
            "monthly_cash_flow": monthly_cash_flow,
            "payback_period_months": payback,
            "variable_cost_per_order": variable_per_order,
            "unit_contribution": unit_contribution,
            "contribution_margin_ratio": contribution_ratio,
            "break_even_monthly_orders": break_even_monthly,
            "break_even_daily_orders": break_even_daily,
            "category_contributions": category_contributions,
            "cost_breakdown": {**variable_breakdown, **fixed_breakdown},
            "tier_notes": [ingredient_note, delivery_note],
        }
    )
    return result


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyse fixed/variable costs, profit, payback and break-even for a project.

    Returned keys include ``predicted_daily_orders``, ``avg_item_price`` (customer unit
    price after subsidy), ``gross_profit_margin``, ``net_profit`` (monthly) and
    ``payback_period_months``.  The payback value is ``math.inf`` when the store never
    pays back; no value is ``None``.
    """
    prediction = _resolve_prediction(project, prediction_results)
    return _evaluate(project, prediction)


def _net_profit_of(project: Project) -> float:
    return float(_evaluate(project, predict_daily_orders(project))["net_profit"])


def _rank_sensitivity(project: Project) -> list[tuple[str, float]]:
    ranking: list[tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        original = float(getattr(project, factor))
        low_project = project.copy()
        setattr(low_project, factor, original * (1.0 - SENSITIVITY_CHANGE))
        high_project = project.copy()
        setattr(high_project, factor, original * (1.0 + SENSITIVITY_CHANGE))
        swing = abs(_net_profit_of(high_project) - _net_profit_of(low_project))
        ranking.append((factor, float(swing)))
    ranking.sort(key=lambda item: item[1], reverse=True)
    return ranking


def _ratio(amount: float, revenue: float) -> float:
    return _safe_div(amount, revenue)


def build_benchmark_comparison(project: Project, results: dict) -> list[dict]:
    """Compare key operating metrics with industry benchmark values."""
    revenue = float(results.get("monthly_revenue", 0.0))
    breakdown = results.get("cost_breakdown", {})
    channel_fees = float(breakdown.get("commission", 0.0)) + float(breakdown.get("platform_fee", 0.0))
    values: list[tuple[str, float]] = [
        ("gross_profit_margin", float(results.get("gross_profit_margin", 0.0))),
        ("net_profit_margin", float(results.get("net_profit_margin", 0.0))),
        ("ingredient_cost_ratio", _ratio(float(breakdown.get("ingredient", 0.0)), revenue)),
        ("labor_cost_ratio", _ratio(float(breakdown.get("labor", 0.0)), revenue)),
        ("rent_cost_ratio", _ratio(float(breakdown.get("rent", 0.0)), revenue)),
        ("marketing_cost_ratio", _ratio(float(breakdown.get("marketing", 0.0)), revenue)),
        ("channel_fee_ratio", _ratio(channel_fees, revenue)),
        ("conversion_rate", float(results.get("in_store_conversion_rate", project.conversion_rate))),
        ("payback_period_months", float(results.get("payback_period_months", 0.0))),
    ]
    comparison: list[dict] = []
    for metric, value in values:
        benchmark = BENCHMARKS[metric]
        if benchmark.higher_is_better:
            status = "meets benchmark" if value >= benchmark.benchmark_value else "below benchmark"
        else:
            status = "meets benchmark" if value <= benchmark.benchmark_value else "above benchmark"
        comparison.append(
            {
                "metric": metric,
                "value": value,
                "benchmark": benchmark.benchmark_value,
                "unit": benchmark.unit,
                "status": status,
            }
        )
    return comparison


def build_suggestions(
    project: Project,
    results: dict,
    benchmarks: list[dict],
    sensitivity: list[tuple[str, float]],
) -> list[str]:
    """Suggest between three and five improvement areas, driven by the data."""
    bench = {item["metric"]: item for item in benchmarks}
    candidates: list[tuple[int, str]] = []

    net = float(results.get("net_profit", 0.0))
    if net < 0:
        candidates.append(
            (
                0,
                f"The base case is loss-making (monthly net profit {net:,.0f} yuan): "
                "review fixed-cost commitments and the volume required to break even.",
            )
        )

    gm = float(results.get("gross_profit_margin", 0.0))
    gm_bench = bench["gross_profit_margin"]["benchmark"]
    if gm < gm_bench:
        candidates.append(
            (
                1,
                f"Raise gross profit margin from {gm:.1%} to at least {gm_bench:.0%}: "
                "review ingredient procurement, portion control and menu pricing.",
            )
        )

    ingredient = bench["ingredient_cost_ratio"]
    if ingredient["value"] > ingredient["benchmark"]:
        candidates.append(
            (
                2,
                f"Ingredient cost is {ingredient['value']:.1%} of revenue against a "
                f"{ingredient['benchmark']:.0%} benchmark: negotiate bulk supply contracts "
                "and reduce waste.",
            )
        )

    labor = bench["labor_cost_ratio"]
    if labor["value"] > labor["benchmark"]:
        candidates.append(
            (
                3,
                f"Labor cost is {labor['value']:.1%} of revenue against a "
                f"{labor['benchmark']:.0%} benchmark: align staffing with peak-hour demand "
                "and cross-train staff.",
            )
        )

    rent = bench["rent_cost_ratio"]
    if rent["value"] > rent["benchmark"]:
        candidates.append(
            (
                4,
                f"Rent is {rent['value']:.1%} of revenue against a {rent['benchmark']:.0%} "
                "benchmark: renegotiate the lease or evaluate a relocation.",
            )
        )

    payback = bench["payback_period_months"]
    if not math.isfinite(payback["value"]):
        payback_text = (
            "The store never pays back its investment under current assumptions: "
            "increase order volume, pricing power or cut fixed costs."
        )
        candidates.append((2, payback_text))
    elif payback["value"] > payback["benchmark"]:
        payback_text = (
            f"Payback period of {payback['value']:.1f} months exceeds the "
            f"{payback['benchmark']:.0f}-month benchmark: increase order volume, "
            "pricing power or cut fixed costs."
        )
        candidates.append((2, payback_text))

    conversion = bench["conversion_rate"]
    if conversion["value"] < conversion["benchmark"]:
        candidates.append(
            (
                5,
                f"In-store conversion of {conversion['value']:.1%} is below the "
                f"{conversion['benchmark']:.0%} benchmark: improve menu presentation, "
                "promotions and service speed.",
            )
        )

    if float(results.get("category_match", 1.0)) < 0.9:
        candidates.append(
            (
                6,
                "The category mix has low diversity: broaden the category structure to "
                "improve in-store conversion.",
            )
        )

    channel = bench["channel_fee_ratio"]
    if channel["value"] > channel["benchmark"]:
        candidates.append(
            (
                6,
                f"Platform commission and fees take {channel['value']:.1%} of revenue: "
                "shift part of the demand to owned channels and membership programs.",
            )
        )

    marketing = bench["marketing_cost_ratio"]
    if marketing["value"] > marketing["benchmark"]:
        candidates.append(
            (
                7,
                f"Marketing spend is {marketing['value']:.1%} of revenue: focus spend on "
                "measurable campaigns with a clear return.",
            )
        )

    candidates.sort(key=lambda item: item[0])
    count = min(5, max(3, len(candidates)))
    selected = [text for _, text in candidates[:count]]

    for factor, swing in sensitivity:
        if len(selected) >= count:
            break
        if swing <= 0:
            continue
        selected.append(
            f"Sensitivity: {factor} moves monthly net profit by {swing:,.0f} yuan for a "
            f"{SENSITIVITY_CHANGE:.0%} change; monitor and control this driver closely."
        )

    fallbacks = (
        "Maintain current operating standards and review the KPIs every month.",
        "Track order volume against the STL-based weekday, weekend and holiday curves.",
    )
    for text in fallbacks:
        if len(selected) >= 3:
            break
        selected.append(text)
    return selected


def _base_results(project: Project, analysis_results: Any) -> dict:
    if analysis_results and "net_profit" in analysis_results and "monthly_revenue" in analysis_results:
        return dict(analysis_results)
    return analyze_costs_and_profits(project, predict_daily_orders(project))


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank profit drivers by sensitivity and generate improvement suggestions.

    Returns a dict with:
      - ``sensitivity_analysis``: list of (factor name, monthly net-profit swing in yuan)
        for a +/-10 % change of each factor, sorted from largest to smallest.
      - ``suggestions``: list of improvement suggestion strings (3 to 5 items).
      - ``benchmark_comparison``: list of dicts comparing key metrics with benchmarks.
    """
    base = _base_results(project, analysis_results)
    sensitivity = _rank_sensitivity(project)
    benchmarks = build_benchmark_comparison(project, base)
    suggestions = build_suggestions(project, base, benchmarks, sensitivity)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": sensitivity,
        "benchmark_comparison": benchmarks,
    }
