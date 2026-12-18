"""Cost structure, contribution margin, break-even, KPIs, sensitivity and suggestions."""

from __future__ import annotations

import dataclasses
import math
from typing import Any, Dict, List, Tuple

from ..config import DAYS_PER_MONTH, DEPRECIATION_MONTHS
from ..core.benchmarks import BENCHMARKS
from ..core.project_models import ENTRY_ORDER, Project
from .prediction_engine import predict_daily_orders

# (monthly revenue threshold, ingredient discount rate) – bulk purchasing tiers
INGREDIENT_BULK_TIERS: Tuple[Tuple[float, float], ...] = (
    (0.0, 0.0),
    (100000.0, 0.03),
    (200000.0, 0.05),
)
# Delivery subsidy tier: platform fee reduction once daily orders reach threshold
DELIVERY_SUBSIDY_THRESHOLD_ORDERS = 200.0
DELIVERY_SUBSIDY_REDUCTION = 0.20

SENSITIVITY_STEP = 0.10
TOP_KEY_FACTORS = 4
SCENARIO_POINTS = 11

CATEGORY_PRICE_INDEX: Dict[str, float] = {
    "main": 1.0,
    "meal": 1.0,
    "combo": 1.2,
    "drink": 0.5,
    "snack": 0.6,
    "side": 0.6,
    "dessert": 0.7,
}


def _ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator > 0 else 0.0


def _ingredient_discount(monthly_revenue: float) -> float:
    discount = 0.0
    for threshold, rate in INGREDIENT_BULK_TIERS:
        if monthly_revenue >= threshold:
            discount = rate
    return discount


def _effective_ratios(project: Project, monthly_revenue: float, daily_orders: float) -> Dict[str, Any]:
    discount = _ingredient_discount(monthly_revenue)
    ingredient = float(project.ingredient_cost_ratio) * (1.0 - discount)
    applied = daily_orders >= DELIVERY_SUBSIDY_THRESHOLD_ORDERS
    platform_factor = (1.0 - DELIVERY_SUBSIDY_REDUCTION) if applied else 1.0
    platform = float(project.platform_fee_rate) * platform_factor
    return {
        "ingredient": ingredient,
        "packaging": float(project.packaging_cost_ratio),
        "commission": float(project.commission_rate),
        "platform": platform,
        "ingredient_discount": discount,
        "delivery_subsidy_applied": applied,
    }


def _scenario_points(daily_orders: float, break_even: float) -> List[float]:
    upper = max(daily_orders * 2.0, 1.0)
    if not math.isinf(break_even):
        upper = max(upper, break_even * 1.5)
    return [upper * i / (SCENARIO_POINTS - 1) for i in range(SCENARIO_POINTS)]


def _category_contributions(project: Project, price: float, variable_ratio: float) -> Dict[str, Dict[str, float]]:
    result: Dict[str, Dict[str, float]] = {}
    for name, share in project.categories.items():
        index = CATEGORY_PRICE_INDEX.get(name.strip().lower(), 1.0)
        unit_price = price * index
        unit_contribution = unit_price * (1.0 - variable_ratio)
        result[name] = {
            "share": round(float(share), 4),
            "unit_price": round(unit_price, 2),
            "unit_contribution": round(unit_contribution, 2),
            "margin_rate": round(_ratio(unit_contribution, unit_price), 4),
        }
    return result


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    daily_orders = max(float(prediction_results["predicted_daily_orders"]), 0.0)
    default_price = float(project.avg_item_price) * (1.0 - float(project.subsidy_rate))
    price = float(prediction_results.get("effective_unit_price", default_price))

    daily_revenue = daily_orders * price
    monthly_revenue = daily_revenue * DAYS_PER_MONTH

    ratios = _effective_ratios(project, monthly_revenue, daily_orders)
    cogs_ratio = ratios["ingredient"] + ratios["packaging"]
    variable_ratio = cogs_ratio + ratios["commission"] + ratios["platform"]

    investment = max(float(project.initial_investment), 0.0)
    depreciation = investment / DEPRECIATION_MONTHS

    fixed_items = [
        {"name": "Rent", "behavior": "fixed", "category": "rent",
         "monthly_amount": float(project.monthly_rent)},
        {"name": "Core personnel salaries", "behavior": "fixed", "category": "labor",
         "monthly_amount": float(project.monthly_labor_cost)},
        {"name": "Promotional expenses", "behavior": "fixed", "category": "marketing",
         "monthly_amount": float(project.monthly_marketing_cost)},
        {"name": "Equipment depreciation", "behavior": "fixed", "category": "depreciation",
         "monthly_amount": depreciation},
    ]
    variable_items = [
        {"name": "Ingredients", "behavior": "variable", "category": "ingredient",
         "monthly_amount": monthly_revenue * ratios["ingredient"]},
        {"name": "Packaging", "behavior": "variable", "category": "packaging",
         "monthly_amount": monthly_revenue * ratios["packaging"]},
        {"name": "Platform commission", "behavior": "variable", "category": "commission",
         "monthly_amount": monthly_revenue * ratios["commission"]},
        {"name": "Platform service fee", "behavior": "variable", "category": "platform_fee",
         "monthly_amount": monthly_revenue * ratios["platform"]},
    ]
    for item in fixed_items + variable_items:
        item["ratio_of_revenue"] = round(_ratio(item["monthly_amount"], monthly_revenue), 4)

    monthly_fixed = sum(i["monthly_amount"] for i in fixed_items)
    monthly_variable = monthly_revenue * variable_ratio
    total_cost = monthly_fixed + monthly_variable
    gross_profit = monthly_revenue * (1.0 - cogs_ratio)
    gross_margin = _ratio(gross_profit, monthly_revenue)
    net_profit = monthly_revenue - total_cost
    cash_flow = net_profit + depreciation

    if investment <= 0:
        payback = 0.0
    elif cash_flow > 0:
        payback = investment / cash_flow
    else:
        payback = math.inf

    unit_variable_cost = price * variable_ratio
    unit_contribution = price - unit_variable_cost
    contribution_rate = _ratio(unit_contribution, price)

    if unit_contribution > 0:
        break_even_daily = monthly_fixed / (unit_contribution * DAYS_PER_MONTH)
    else:
        break_even_daily = math.inf
    if math.isinf(break_even_daily):
        break_even_revenue = math.inf
    else:
        break_even_revenue = break_even_daily * price * DAYS_PER_MONTH

    scenarios = []
    for volume in _scenario_points(daily_orders, break_even_daily):
        scen_revenue = volume * price * DAYS_PER_MONTH
        scen_cost = monthly_fixed + unit_variable_cost * volume * DAYS_PER_MONTH
        scenarios.append({
            "order_volume": round(volume, 2),
            "revenue": round(scen_revenue, 2),
            "total_cost": round(scen_cost, 2),
            "profit": round(scen_revenue - scen_cost, 2),
        })

    cost_ratios = {
        "ingredient": ratios["ingredient"],
        "packaging": ratios["packaging"],
        "commission": ratios["commission"],
        "platform": ratios["platform"],
        "rent": _ratio(float(project.monthly_rent), monthly_revenue),
        "labor": _ratio(float(project.monthly_labor_cost), monthly_revenue),
        "marketing": _ratio(float(project.monthly_marketing_cost), monthly_revenue),
    }

    out: Dict[str, Any] = dict(prediction_results)
    out.update({
        "predicted_daily_orders": round(daily_orders, 2),
        "avg_item_price": round(price, 2),
        "daily_revenue": round(daily_revenue, 2),
        "monthly_revenue": round(monthly_revenue, 2),
        "monthly_fixed_costs": round(monthly_fixed, 2),
        "monthly_variable_costs": round(monthly_variable, 2),
        "monthly_depreciation": round(depreciation, 2),
        "total_monthly_cost": round(total_cost, 2),
        "monthly_gross_profit": round(gross_profit, 2),
        "gross_profit_margin": round(gross_margin, 4),
        "net_profit": round(net_profit, 2),
        "cash_flow_monthly": round(cash_flow, 2),
        "payback_period_months": payback if math.isinf(payback) else round(payback, 2),
        "unit_variable_cost": round(unit_variable_cost, 4),
        "unit_contribution": round(unit_contribution, 4),
        "contribution_margin_rate": round(contribution_rate, 4),
        "category_contributions": _category_contributions(project, price, variable_ratio),
        "cost_structure": fixed_items + variable_items,
        "cost_ratios": cost_ratios,
        "ingredient_discount_rate": ratios["ingredient_discount"],
        "delivery_subsidy_applied": ratios["delivery_subsidy_applied"],
        "break_even_daily_orders": break_even_daily if math.isinf(break_even_daily) else round(break_even_daily, 2),
        "break_even_monthly_revenue": break_even_revenue if math.isinf(break_even_revenue) else round(break_even_revenue, 2),
        "break_even_scenarios": scenarios,
    })
    return out


def _net_profit_with_override(project: Project, name: str, value: float) -> float:
    variant = dataclasses.replace(project, **{name: value})
    prediction = predict_daily_orders(variant)
    return float(analyze_costs_and_profits(variant, prediction)["net_profit"])


def _build_suggestions(results: Dict[str, Any]) -> List[str]:
    ratios = results.get("cost_ratios", {})
    candidates: List[Tuple[int, str]] = []

    ing = ratios.get("ingredient", 0.0)
    bench = BENCHMARKS["ingredient_cost_ratio"].value
    if ing > bench:
        candidates.append((1, f"Ingredient cost is {ing:.1%} of revenue against a {bench:.0%} benchmark: "
                              "negotiate bulk-purchase discounts to reach the next ingredient tier and enforce portion standards."))

    labor = ratios.get("labor", 0.0)
    bench = BENCHMARKS["labor_cost_ratio"].value
    if labor > bench:
        candidates.append((2, f"Labor cost is {labor:.1%} of revenue against a {bench:.0%} benchmark: "
                              "optimize peak-period staffing using the weekday and weekend fluctuation curves."))

    rent = ratios.get("rent", 0.0)
    bench = BENCHMARKS["rent_cost_ratio"].value
    if rent > bench:
        candidates.append((2, f"Rent is {rent:.1%} of revenue against a {bench:.0%} benchmark: "
                              "renegotiate the lease or prioritize higher-traffic locations for future stores."))

    gpm = results.get("gross_profit_margin", 0.0)
    bench = BENCHMARKS["gross_profit_margin"].value
    if gpm < bench:
        candidates.append((1, f"Gross profit margin is {gpm:.1%} against a {bench:.0%} benchmark: "
                              "review menu pricing and high-cost items to lift contribution per order."))

    payback = results.get("payback_period_months", 0.0)
    bench = BENCHMARKS["payback_period_months"].value
    if math.isinf(payback) or payback > bench:
        text = "never pays back at current volumes" if math.isinf(payback) else f"{payback:.1f} months"
        candidates.append((1, f"Payback period is {text} against a {bench:.0f}-month benchmark: "
                              "reduce initial investment (e.g., equipment leasing) or raise daily orders."))

    channel = ratios.get("commission", 0.0) + ratios.get("platform", 0.0)
    bench = BENCHMARKS["commission_rate"].value + BENCHMARKS["platform_fee_rate"].value
    if channel > bench:
        candidates.append((3, f"Platform commissions and fees take {channel:.1%} of revenue: "
                              "grow private-domain and self-ordering channels to reduce channel dependence."))

    marketing = ratios.get("marketing", 0.0)
    bench = BENCHMARKS["marketing_cost_ratio"].value
    if marketing > bench:
        candidates.append((3, f"Promotional spend is {marketing:.1%} of revenue against a {bench:.0%} benchmark: "
                              "shift budget toward low-cost member retention campaigns."))

    orders = results.get("predicted_daily_orders", 0.0)
    be = results.get("break_even_daily_orders", math.inf)
    if not math.isinf(be) and orders < be * 1.2:
        candidates.append((1, f"Break-even requires {be:.1f} orders/day versus a forecast of {orders:.1f}: "
                              "the safety margin is thin, so prioritize traffic and conversion initiatives."))

    if results.get("subsidy_rate", 0.0) > 0.10:
        candidates.append((2, f"Platform subsidy rate is {results['subsidy_rate']:.0%}: "
                              "evaluate subsidy return on investment against the price elasticity assumption."))

    if results.get("category_match", 1.0) < 0.95:
        candidates.append((3, "The category mix is concentrated: broaden the three-level category structure "
                              "to strengthen in-store conversion."))

    candidates.sort(key=lambda c: c[0])
    texts = [t for _, t in candidates][:5]

    fallbacks = [
        "Schedule staff and inventory against the weekday, weekend and holiday volume curves.",
        "Track weekly daily order volume against the break-even level and react early to shortfalls.",
        "Test price and subsidy trade-offs in small pilots before rolling out platform-wide discounts.",
    ]
    for text in fallbacks:
        if len(texts) >= 3:
            break
        texts.append(text)
    return texts[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    ranking: List[Dict[str, Any]] = []
    for entry_order, name in enumerate(ENTRY_ORDER, start=1):
        base = float(getattr(project, name))
        up = _net_profit_with_override(project, name, base * (1 + SENSITIVITY_STEP))
        down = _net_profit_with_override(project, name, base * (1 - SENSITIVITY_STEP))
        impact = abs(up - down) / 2.0
        ranking.append({"parameter": name, "impact": impact, "entry_order": entry_order})

    ranking.sort(key=lambda item: item["impact"], reverse=True)
    for rank, item in enumerate(ranking, start=1):
        item["rank"] = rank
        item["impact"] = round(item["impact"], 2)

    sensitivity_pairs = [(item["parameter"], float(item["impact"])) for item in ranking]
    key_factors = sorted(ranking[:TOP_KEY_FACTORS], key=lambda item: item["entry_order"])

    return {
        "suggestions": _build_suggestions(analysis_results),
        "sensitivity_analysis": sensitivity_pairs,
        "sensitivity_details": ranking,
        "key_factors": key_factors,
    }
