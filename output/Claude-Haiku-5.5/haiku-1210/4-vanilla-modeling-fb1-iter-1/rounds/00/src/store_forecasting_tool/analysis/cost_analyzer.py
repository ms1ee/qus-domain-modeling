"""Cost structure, contribution margin, break-even, profit, sensitivity and suggestions."""
from __future__ import annotations

from dataclasses import replace
from typing import Any

from ..config import (
    BENCHMARKS,
    CATEGORY_PRICE_INDEX,
    DAYS_PER_MONTH,
    DEPRECIATION_MONTHS,
    NEVER_PAYS_BACK,
    SENSITIVITY_SHOCK,
)
from .prediction_engine import predict_daily_orders

SENSITIVITY_FACTORS = (
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Daily customer traffic"),
    ("conversion_rate", "In-store conversion rate"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Core labour cost"),
    ("monthly_marketing_cost", "Marketing cost"),
    ("subsidy_rate", "Platform subsidy rate"),
)


def _tier_discount(tiers, orders: float) -> float:
    """Highest discount among tiers whose order threshold is reached."""
    achieved = [t.discount_rate for t in tiers if orders >= t.threshold]
    return max(achieved) if achieved else 0.0


def _category_contribution(project, unit_price: float, cmr: float) -> dict[str, float]:
    cats = project.categories
    total = sum(max(v, 0.0) for v in cats.values())
    if not cats or total <= 0:
        return {}
    raw_index = {k: CATEGORY_PRICE_INDEX.get(str(k).strip().lower(), 1.0) for k in cats}
    weighted_avg = sum(max(cats[k], 0.0) * raw_index[k] for k in cats) / total
    result: dict[str, float] = {}
    for k in cats:
        index = raw_index[k] / weighted_avg if weighted_avg > 0 else 1.0
        result[k] = round(float(unit_price * index * cmr), 4)
    return result


def analyze_costs_and_profits(project, prediction_results) -> dict:
    """Compute monthly revenue, cost structure, profit, payback and break-even figures."""
    orders = max(float(prediction_results["predicted_daily_orders"]), 0.0)
    unit_price = float(prediction_results.get("customer_unit_price", project.avg_item_price))

    monthly_orders = orders * DAYS_PER_MONTH
    revenue = monthly_orders * unit_price

    ingredient_discount = _tier_discount(project.ingredient_cost_tiers, orders)
    platform_discount = _tier_discount(project.platform_fee_tiers, orders)

    ingredient_cost = revenue * project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging_cost = revenue * project.packaging_cost_ratio
    commission_cost = revenue * project.commission_rate
    platform_fee_cost = revenue * project.platform_fee_rate * (1.0 - platform_discount)
    variable_costs = ingredient_cost + packaging_cost + commission_cost + platform_fee_cost

    rent = float(project.monthly_rent)
    labor_cost = float(project.monthly_labor_cost)
    marketing_cost = float(project.monthly_marketing_cost)
    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    fixed_costs = rent + labor_cost + marketing_cost + depreciation

    gross_profit = revenue - ingredient_cost - packaging_cost
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    net_profit = revenue - variable_costs - fixed_costs
    net_margin = net_profit / revenue if revenue > 0 else 0.0

    cash_flow = net_profit + depreciation
    if project.initial_investment <= 0:
        payback = 0.0
    elif cash_flow > 0:
        payback = min(project.initial_investment / cash_flow, NEVER_PAYS_BACK)
    else:
        payback = NEVER_PAYS_BACK

    variable_ratio = variable_costs / revenue if revenue > 0 else 1.0
    cmr = 1.0 - variable_ratio
    unit_variable_cost = unit_price * variable_ratio
    unit_contribution = unit_price - unit_variable_cost

    if cmr > 0 and unit_price > 0:
        break_even_revenue = fixed_costs / cmr
        break_even_orders = break_even_revenue / (unit_price * DAYS_PER_MONTH)
    else:
        break_even_revenue = NEVER_PAYS_BACK
        break_even_orders = NEVER_PAYS_BACK

    if orders > 0 and break_even_orders < NEVER_PAYS_BACK:
        safety_margin = (orders - break_even_orders) / orders
    else:
        safety_margin = 0.0

    rent_ratio = rent / revenue if revenue > 0 else 0.0
    labor_ratio = labor_cost / revenue if revenue > 0 else 0.0

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": unit_price,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "net_profit_margin": net_margin,
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "monthly_gross_profit": gross_profit,
        "monthly_variable_costs": variable_costs,
        "monthly_fixed_costs": fixed_costs,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "commission_cost": commission_cost,
        "platform_fee_cost": platform_fee_cost,
        "rent": rent,
        "labor_cost": labor_cost,
        "marketing_cost": marketing_cost,
        "depreciation": depreciation,
        "rent_ratio": rent_ratio,
        "labor_ratio": labor_ratio,
        "contribution_margin_ratio": cmr,
        "unit_variable_cost": unit_variable_cost,
        "unit_contribution": unit_contribution,
        "break_even_daily_orders": break_even_orders,
        "break_even_monthly_revenue": break_even_revenue,
        "safety_margin": safety_margin,
        "category_unit_contribution": _category_contribution(project, unit_price, cmr),
        "ingredient_discount_rate": ingredient_discount,
        "platform_discount_rate": platform_discount,
        "exposure_rate": float(prediction_results.get("exposure_rate", 0.0)),
        "in_store_conversion_rate": float(prediction_results.get("in_store_conversion_rate", 0.0)),
        "order_conversion_rate": float(prediction_results.get("order_conversion_rate", 0.0)),
        "subsidy_rate": float(prediction_results.get("subsidy_rate", project.subsidy_rate)),
        "category_match": float(prediction_results.get("category_match", 1.0)),
        "volume_curves": list(prediction_results.get("volume_curves", [])),
    }


def _net_profit_for(project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _shifted(project, field_name: str, factor: float):
    value = float(getattr(project, field_name))
    return replace(project, **{field_name: value * factor})


def _build_suggestions(project, r: dict[str, Any]) -> list[str]:
    candidates: list[tuple[str, str]] = []
    revenue = float(r.get("monthly_revenue", 0.0))
    payback = float(r.get("payback_period_months", NEVER_PAYS_BACK))
    net_profit = float(r.get("net_profit", 0.0))

    if net_profit <= 0:
        candidates.append((
            "Profitability",
            "Monthly net profit is negative under current assumptions; cut fixed costs (rent, labour) "
            "and raise order volume before committing to expansion.",
        ))
    elif payback > BENCHMARKS["payback_period_months"]:
        candidates.append((
            "Investment recovery",
            f"Payback of {payback:.1f} months exceeds the {BENCHMARKS['payback_period_months']:.0f}-month "
            "benchmark; reduce the initial fit-out investment or lift the average ticket.",
        ))

    gpm = float(r.get("gross_profit_margin", 0.0))
    if gpm < BENCHMARKS["gross_profit_margin"]:
        candidates.append((
            "Ingredient cost",
            f"Gross profit margin is {gpm:.1%} against a {BENCHMARKS['gross_profit_margin']:.0%} benchmark; "
            "negotiate bulk-purchase tiers and tighten portion control.",
        ))

    if revenue > 0:
        labor_ratio = float(r.get("labor_cost", 0.0)) / revenue
        if labor_ratio > BENCHMARKS["labor_ratio"]:
            candidates.append((
                "Labour",
                f"Core labour takes {labor_ratio:.1%} of revenue (benchmark {BENCHMARKS['labor_ratio']:.0%}); "
                "align staffing with the weekday/weekend volume curves.",
            ))
        rent_ratio = float(r.get("rent", 0.0)) / revenue
        if rent_ratio > BENCHMARKS["rent_ratio"]:
            candidates.append((
                "Rent",
                f"Rent takes {rent_ratio:.1%} of revenue (benchmark {BENCHMARKS['rent_ratio']:.0%}); "
                "renegotiate the lease or consider a smaller unit.",
            ))
        channel_ratio = (float(r.get("commission_cost", 0.0)) + float(r.get("platform_fee_cost", 0.0))) / revenue
        if channel_ratio > 0.20:
            candidates.append((
                "Sales channels",
                f"Commission and platform fees take {channel_ratio:.1%} of revenue; push direct ordering and "
                "negotiate platform fee tiers.",
            ))

    if float(r.get("safety_margin", 0.0)) < 0.2:
        candidates.append((
            "Traffic and marketing",
            "The safety margin above break-even is thin; invest in exposure (location promotion, "
            "delivery visibility) to lift order volume.",
        ))

    if float(r.get("in_store_conversion_rate", 0.0)) < BENCHMARKS["conversion_rate"]:
        candidates.append((
            "In-store conversion",
            "In-store conversion is below the benchmark; improve menu presentation and category mix.",
        ))

    if float(r.get("subsidy_rate", 0.0)) > 0.10:
        candidates.append((
            "Platform subsidy",
            "The assumed platform subsidy exceeds 10%; test a smaller subsidy to protect unit margin.",
        ))

    fillers = [
        ("Demand planning", "Schedule staffing and inventory against the weekday, weekend and holiday volume curves."),
        ("Pricing", "Test a modest price increase on the best-contributing categories; the elasticity model "
                    "indicates limited volume loss."),
        ("Cost tiers", "Negotiate ingredient and platform-fee tiers that unlock at higher daily order thresholds."),
    ]
    for item in fillers:
        if len(candidates) >= 3:
            break
        candidates.append(item)

    return [f"{area}: {description}" for area, description in candidates[:5]]


def perform_sensitivity_analysis(project, analysis_results) -> dict:
    """Rank factors by profit impact of a +/-10% change and generate improvement suggestions."""
    if "net_profit" in analysis_results:
        base_net = float(analysis_results["net_profit"])
    else:
        base_net = _net_profit_for(project)

    sensitivity: list[tuple[str, float]] = []
    for field_name, label in SENSITIVITY_FACTORS:
        up = _net_profit_for(_shifted(project, field_name, 1.0 + SENSITIVITY_SHOCK))
        down = _net_profit_for(_shifted(project, field_name, 1.0 - SENSITIVITY_SHOCK))
        impact = abs(up - down) / 2.0
        sensitivity.append((label, round(float(impact), 2)))
    sensitivity.sort(key=lambda item: item[1], reverse=True)

    merged = dict(analysis_results)
    merged.setdefault("net_profit", base_net)
    return {
        "sensitivity_analysis": sensitivity,
        "suggestions": _build_suggestions(project, merged),
    }
