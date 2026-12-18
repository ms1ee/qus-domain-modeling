"""Cost structure, contribution margin, break-even, payback and sensitivity analysis."""
from __future__ import annotations

import copy
from typing import Any, Dict, List, Tuple

from ..analysis.prediction_engine import predict_daily_orders
from ..core.benchmarks import BENCHMARKS

OPERATING_DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NEVER_PAYS_BACK_MONTHS = 9999.0
BREAK_EVEN_UNREACHABLE = 9999.0
SENSITIVITY_PERTURBATION = 0.10
SCENARIO_MULTIPLIERS = (0.2, 0.4, 0.6, 0.8, 1.0, 1.2, 1.4, 1.6, 1.8, 2.0)
MAX_SUGGESTIONS = 5

SENSITIVITY_FACTORS = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)

# Tiered cost structure: (daily order threshold, discount rate, description)
INGREDIENT_TIER_RULES = (
    (300.0, 0.03, "bulk ingredient purchasing tier (>= 300 orders/day): 3% ingredient discount"),
    (500.0, 0.06, "bulk ingredient purchasing tier (>= 500 orders/day): 6% ingredient discount"),
)
DELIVERY_TIER_RULES = (
    (200.0, 0.10, "delivery subsidy tier (>= 200 orders/day): 10% reduction of platform fee"),
)


def effective_unit_price(project) -> float:
    """Customer unit price after the platform subsidy."""
    return float(project.avg_item_price) * (1.0 - float(project.platform_subsidy_rate))


def _tier_discount(daily_orders: float, rules) -> Tuple[float, str]:
    rate = 0.0
    note = ""
    for threshold, discount, description in rules:
        if daily_orders >= threshold:
            rate = discount
            note = description
    return rate, note


def compute_financials(project, daily_orders: float) -> Dict[str, Any]:
    """Compute unit economics and monthly P&L for a given average daily order volume."""
    price = effective_unit_price(project)
    ingredient_discount, ingredient_note = _tier_discount(daily_orders, INGREDIENT_TIER_RULES)
    delivery_discount, delivery_note = _tier_discount(daily_orders, DELIVERY_TIER_RULES)

    ingredient_ratio = float(project.ingredient_cost_ratio) * (1.0 - ingredient_discount)
    packaging_ratio = float(project.packaging_cost_ratio)
    commission_ratio = float(project.commission_rate)
    platform_ratio = float(project.platform_fee_rate) * (1.0 - delivery_discount)
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio

    unit_variable_cost = price * variable_ratio
    unit_contribution = price - unit_variable_cost
    contribution_margin_ratio = unit_contribution / price if price > 0 else 0.0

    monthly_orders = daily_orders * OPERATING_DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price
    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    monthly_fixed = rent + labor + marketing + depreciation

    monthly_ingredients = monthly_orders * price * ingredient_ratio
    monthly_packaging = monthly_orders * price * packaging_ratio
    monthly_commission = monthly_orders * price * commission_ratio
    monthly_platform = monthly_orders * price * platform_ratio
    monthly_variable = monthly_ingredients + monthly_packaging + monthly_commission + monthly_platform
    monthly_contribution = monthly_orders * unit_contribution
    net_profit = monthly_contribution - monthly_fixed

    food_cost = monthly_ingredients + monthly_packaging
    gross_profit_margin = (monthly_revenue - food_cost) / monthly_revenue * 100.0 if monthly_revenue > 0 else 0.0

    if monthly_fixed <= 0:
        break_even_daily = 0.0
    elif unit_contribution > 0:
        break_even_daily = monthly_fixed / (OPERATING_DAYS_PER_MONTH * unit_contribution)
    else:
        break_even_daily = BREAK_EVEN_UNREACHABLE

    cost_items: List[Dict[str, Any]] = [
        {"name": "Rent", "monthly_amount": round(rent, 2), "behavior": "fixed", "type": "occupancy"},
        {"name": "Equipment depreciation", "monthly_amount": round(depreciation, 2), "behavior": "fixed", "type": "capital"},
        {"name": "Core personnel salaries", "monthly_amount": round(labor, 2), "behavior": "fixed", "type": "personnel"},
        {"name": "Promotional expenses", "monthly_amount": round(marketing, 2), "behavior": "fixed", "type": "promotion"},
        {"name": "Ingredients", "monthly_amount": round(monthly_ingredients, 2), "behavior": "variable", "type": "food"},
        {"name": "Packaging", "monthly_amount": round(monthly_packaging, 2), "behavior": "variable", "type": "consumables"},
        {"name": "Commissions", "monthly_amount": round(monthly_commission, 2), "behavior": "variable", "type": "platform"},
        {"name": "Platform fee", "monthly_amount": round(monthly_platform, 2), "behavior": "variable", "type": "platform"},
    ]

    return {
        "unit_price": price,
        "ingredient_ratio": ingredient_ratio,
        "packaging_ratio": packaging_ratio,
        "commission_ratio": commission_ratio,
        "platform_ratio": platform_ratio,
        "variable_ratio": variable_ratio,
        "unit_variable_cost": unit_variable_cost,
        "unit_contribution": unit_contribution,
        "contribution_margin_ratio": contribution_margin_ratio,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_cost": monthly_variable,
        "monthly_fixed_cost": monthly_fixed,
        "monthly_rent": rent,
        "monthly_labor_cost": labor,
        "monthly_marketing_cost": marketing,
        "monthly_contribution": monthly_contribution,
        "net_profit": net_profit,
        "gross_profit_margin": gross_profit_margin,
        "break_even_daily_orders": break_even_daily,
        "tier_notes": [note for note in (ingredient_note, delivery_note) if note],
        "cost_items": cost_items,
    }


def _payback_months(project, net_profit: float) -> float:
    investment = float(project.initial_investment)
    if investment <= 0:
        return 0.0
    if net_profit <= 0:
        return NEVER_PAYS_BACK_MONTHS
    return investment / net_profit


def break_even_scenarios(project, base_daily_orders: float) -> List[Dict[str, float]]:
    """Revenue and total cost (monthly) under different order volume scenarios."""
    base = max(float(base_daily_orders), 1.0)
    scenarios: List[Dict[str, float]] = []
    for multiplier in SCENARIO_MULTIPLIERS:
        volume = base * multiplier
        fin = compute_financials(project, volume)
        scenarios.append(
            {
                "orderVolume": round(volume, 2),
                "totalRevenue": round(fin["monthly_revenue"], 2),
                "totalCost": round(fin["monthly_variable_cost"] + fin["monthly_fixed_cost"], 2),
            }
        )
    return scenarios


def _profit_for_project(project) -> float:
    prediction = predict_daily_orders(project)
    return float(compute_financials(project, prediction["predicted_daily_orders"])["net_profit"])


def analyze_costs_and_profits(project, prediction_results) -> Dict[str, Any]:
    """Compute KPIs, cost structure, contribution margin and break-even for a forecast."""
    daily = float(prediction_results["predicted_daily_orders"])
    fin = compute_financials(project, daily)
    payback = _payback_months(project, fin["net_profit"])
    break_even = fin["break_even_daily_orders"]
    break_even_monthly_revenue = break_even * OPERATING_DAYS_PER_MONTH * fin["unit_price"]

    return {
        "predicted_daily_orders": round(daily, 2),
        "avg_item_price": round(fin["unit_price"], 2),
        "gross_profit_margin": round(fin["gross_profit_margin"], 2),
        "net_profit": round(fin["net_profit"], 2),
        "payback_period_months": round(payback, 2),
        "unit_contribution": round(fin["unit_contribution"], 2),
        "contribution_margin_ratio": round(fin["contribution_margin_ratio"], 4),
        "monthly_revenue": round(fin["monthly_revenue"], 2),
        "monthly_variable_cost": round(fin["monthly_variable_cost"], 2),
        "monthly_fixed_cost": round(fin["monthly_fixed_cost"], 2),
        "break_even_daily_orders": round(break_even, 2),
        "break_even_monthly_revenue": round(break_even_monthly_revenue, 2),
        "cost_items": fin["cost_items"],
        "tier_notes": fin["tier_notes"],
        "break_even_scenarios": break_even_scenarios(project, daily),
    }


def _check_upper(issues, bench_name: str, value: float, label: str, advice: str, as_percent: bool = False) -> None:
    bench = BENCHMARKS[bench_name].value
    if value > bench:
        severity = (value - bench) / bench if bench > 0 else 1.0
        shown = f"{value:.1f}%" if as_percent else f"{value:.2f}"
        limit = f"{bench:.1f}%" if as_percent else f"{bench:.2f}"
        issues.append((severity, f"{label} is {shown} against a {limit} benchmark. {advice}."))


def _check_lower(issues, bench_name: str, value: float, label: str, advice: str) -> None:
    bench = BENCHMARKS[bench_name].value
    if value < bench:
        severity = (bench - value) / bench if bench > 0 else 1.0
        issues.append((severity, f"{label} is {value:.2f} against a {bench:.2f} benchmark. {advice}."))


def _build_suggestions(project, daily_orders: float, fin: Dict[str, Any], payback: float, ranking) -> List[str]:
    issues: List[Tuple[float, str]] = []
    revenue = fin["monthly_revenue"]

    gm_bench = BENCHMARKS["gross_profit_margin"].value
    gm = fin["gross_profit_margin"]
    if gm < gm_bench:
        issues.append(
            (
                (gm_bench - gm) / gm_bench,
                f"Gross profit margin {gm:.1f}% is below the {gm_bench:.0f}% benchmark: renegotiate ingredient "
                "supply, tighten portion control and reduce waste.",
            )
        )

    if revenue > 0:
        labor_ratio = fin["monthly_labor_cost"] / revenue * 100.0
        rent_ratio = fin["monthly_rent"] / revenue * 100.0
        marketing_ratio = fin["monthly_marketing_cost"] / revenue * 100.0
        _check_upper(issues, "labor_cost_ratio", labor_ratio, "Labour cost ratio",
                     "Adjust shift scheduling and cross-train staff", as_percent=True)
        _check_upper(issues, "rent_cost_ratio", rent_ratio, "Rent ratio",
                     "Renegotiate the lease or evaluate a smaller site", as_percent=True)
        _check_upper(issues, "marketing_cost_ratio", marketing_ratio, "Promotional spend ratio",
                     "Shift promotion toward higher-return channels and cap campaign spend", as_percent=True)

    _check_upper(issues, "ingredient_cost_ratio", float(project.ingredient_cost_ratio), "Ingredient cost ratio",
                 "Negotiate bulk purchasing and standardise recipes")
    _check_upper(issues, "packaging_cost_ratio", float(project.packaging_cost_ratio), "Packaging cost ratio",
                 "Switch to lower-cost, lighter packaging")
    _check_lower(issues, "conversion_rate", float(project.conversion_rate), "In-store conversion rate",
                 "Improve menu merchandising and service speed")

    payback_bench = BENCHMARKS["payback_period_months"].value
    if payback > payback_bench:
        if payback >= NEVER_PAYS_BACK_MONTHS:
            issues.append((5.0, "The store does not pay back its investment at the forecast volume: "
                                "raise order volume or unit contribution."))
        else:
            issues.append(((payback - payback_bench) / payback_bench,
                           f"Payback period of {payback:.1f} months exceeds the {payback_bench:.0f}-month benchmark: "
                           "accelerate sales or reduce the initial investment."))

    break_even = fin["break_even_daily_orders"]
    utilisation_bench = BENCHMARKS["break_even_utilisation"].value
    if break_even >= BREAK_EVEN_UNREACHABLE:
        issues.append((5.0, "Unit contribution is not positive: reduce variable cost ratios or raise the price."))
    elif daily_orders > 0:
        utilisation = break_even / daily_orders
        if utilisation > utilisation_bench:
            issues.append(((utilisation - utilisation_bench) / utilisation_bench,
                           f"Break-even requires {break_even:.1f} orders/day ({utilisation * 100:.0f}% of the forecast): "
                           "increase traffic, conversion or customer unit price."))

    tier_threshold = INGREDIENT_TIER_RULES[0][0]
    if daily_orders < tier_threshold:
        issues.append((0.1, f"Forecast volume ({daily_orders:.0f} orders/day) is below the "
                            f"{tier_threshold:.0f} orders/day bulk-purchasing tier: growing volume unlocks ingredient discounts."))

    issues.sort(key=lambda item: item[0], reverse=True)
    chosen = [text for _, text in issues[:MAX_SUGGESTIONS]]
    if not chosen:
        chosen = ["Current operating metrics meet the benchmarks: keep operations stable and monitor performance."]
    if ranking:
        top_name, top_score = ranking[0]
        chosen.append(
            f"Keep {top_name} under close monitoring: it is the most sensitive profit driver (score {top_score:.3f})."
        )
    return chosen


def perform_sensitivity_analysis(project, analysis_results) -> Dict[str, Any]:
    """Rank profit drivers by sensitivity and produce improvement suggestions.

    Each driver is perturbed by +/-10% and the resulting change in monthly net profit
    is normalised by the absolute base profit.
    """
    base_profit = _profit_for_project(project)
    ranking: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        original = float(getattr(project, factor))
        up = copy.copy(project)
        down = copy.copy(project)
        setattr(up, factor, original * (1.0 + SENSITIVITY_PERTURBATION))
        setattr(down, factor, original * (1.0 - SENSITIVITY_PERTURBATION))
        profit_up = _profit_for_project(up)
        profit_down = _profit_for_project(down)
        score = abs(profit_up - profit_down) / max(abs(base_profit), 1.0)
        ranking.append((factor, score))
    ranking.sort(key=lambda item: item[1], reverse=True)
    sensitivity = [(name, round(score, 4)) for name, score in ranking]

    daily = float(analysis_results.get("predicted_daily_orders", 0.0))
    if "predicted_daily_orders" not in analysis_results:
        daily = float(predict_daily_orders(project)["predicted_daily_orders"])
    fin = compute_financials(project, daily)
    payback = _payback_months(project, fin["net_profit"])
    suggestions = _build_suggestions(project, daily, fin, payback, sensitivity)

    return {"suggestions": suggestions, "sensitivity_analysis": sensitivity}
