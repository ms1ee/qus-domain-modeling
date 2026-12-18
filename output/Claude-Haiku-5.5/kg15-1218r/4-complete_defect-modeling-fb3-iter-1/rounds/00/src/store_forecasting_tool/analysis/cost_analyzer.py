"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""

from __future__ import annotations

import copy
import math
from typing import Any

from ..core.benchmarks import format_metric_value, get_benchmark, meets_benchmark
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
SENSITIVITY_CHANGE = 0.10

# Ingredient cost multipliers by category keyword (drinks cost less, meat costs more).
CATEGORY_INGREDIENT_MULTIPLIERS: dict[str, float] = {
    "drink": 0.6,
    "beverage": 0.6,
    "dessert": 0.8,
    "snack": 0.9,
    "staple": 1.1,
    "meat": 1.2,
    "seafood": 1.3,
}

SENSITIVITY_FACTORS: tuple[str, ...] = (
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
)


def _safe_ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _resolve_tiered_discounts(project: Any, monthly_revenue: float) -> dict[str, float]:
    """Return the highest satisfied discount per target (ingredient, platform_fee)."""
    discounts: dict[str, float] = {}
    for rule in project.tiered_cost_rules:
        target = str(rule.get("target", ""))
        threshold = float(rule.get("threshold", 0.0))
        rate = float(rule.get("discount_rate", 0.0))
        if monthly_revenue >= threshold and rate > discounts.get(target, 0.0):
            discounts[target] = rate
    return discounts


def _category_ingredient_multiplier(category_name: str) -> float:
    lowered = category_name.lower()
    for keyword, multiplier in CATEGORY_INGREDIENT_MULTIPLIERS.items():
        if keyword in lowered:
            return multiplier
    return 1.0


def analyze_costs_and_profits(project: Any, prediction_results: dict[str, Any]) -> dict[str, Any]:
    """Analyse fixed and variable costs, contribution margin, break-even and profit.

    Monetary values are monthly unless stated otherwise. Payback period uses
    cash profit (net profit plus depreciation). A store that never pays back
    reports float('inf') for payback_period_months.
    """
    orders = max(0.0, float(prediction_results["average_daily_orders"]))
    subsidy_rate = float(project.platform_subsidy_rate)
    list_price = float(project.avg_item_price)
    price = list_price * (1.0 - subsidy_rate)

    monthly_orders = orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price

    discounts = _resolve_tiered_discounts(project, monthly_revenue)
    ingredient_rate = project.ingredient_cost_ratio * (1.0 - discounts.get("ingredient", 0.0))
    platform_rate = project.platform_fee_rate * (1.0 - discounts.get("platform_fee", 0.0))
    packaging_rate = project.packaging_cost_ratio
    commission_rate = project.commission_rate
    variable_ratio = ingredient_rate + packaging_rate + commission_rate + platform_rate

    unit_variable_cost = price * variable_ratio
    unit_contribution = price - unit_variable_cost

    monthly_ingredient = monthly_revenue * ingredient_rate
    monthly_packaging = monthly_revenue * packaging_rate
    monthly_commission = monthly_revenue * commission_rate
    monthly_platform = monthly_revenue * platform_rate
    monthly_variable = monthly_ingredient + monthly_packaging + monthly_commission + monthly_platform

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    monthly_rent = project.monthly_rent
    monthly_labor = project.monthly_labor_cost
    monthly_marketing = project.monthly_marketing_cost
    monthly_fixed = monthly_rent + monthly_labor + monthly_marketing + depreciation

    monthly_gross_profit = monthly_revenue - monthly_ingredient - monthly_packaging
    gross_profit_margin = _safe_ratio(monthly_gross_profit, monthly_revenue) * 100.0

    net_profit = monthly_revenue - monthly_variable - monthly_fixed
    net_profit_margin = _safe_ratio(net_profit, monthly_revenue) * 100.0

    cash_profit = net_profit + depreciation
    if project.initial_investment <= 0:
        payback_months = 0.0
    elif cash_profit <= 0:
        payback_months = float("inf")
    else:
        payback_months = project.initial_investment / cash_profit

    if unit_contribution > 0:
        break_even_daily_orders = monthly_fixed / (DAYS_PER_MONTH * unit_contribution)
    else:
        break_even_daily_orders = float("inf")

    cost_items = [
        {"name": "Rent", "behavior": "fixed", "monthly_amount": round(monthly_rent, 2)},
        {"name": "Equipment depreciation", "behavior": "fixed", "monthly_amount": round(depreciation, 2)},
        {"name": "Core personnel salaries", "behavior": "fixed", "monthly_amount": round(monthly_labor, 2)},
        {"name": "Promotional expenses", "behavior": "fixed", "monthly_amount": round(monthly_marketing, 2)},
        {"name": "Ingredients", "behavior": "variable", "monthly_amount": round(monthly_ingredient, 2)},
        {"name": "Packaging", "behavior": "variable", "monthly_amount": round(monthly_packaging, 2)},
        {"name": "Platform commission", "behavior": "variable", "monthly_amount": round(monthly_commission, 2)},
        {"name": "Platform service fee", "behavior": "variable", "monthly_amount": round(monthly_platform, 2)},
    ]

    contribution_by_category: dict[str, dict[str, float]] = {}
    mix_contribution = 0.0
    for category_name, proportion in project.categories.items():
        multiplier = _category_ingredient_multiplier(category_name)
        category_variable_ratio = (
            ingredient_rate * multiplier + packaging_rate + commission_rate + platform_rate
        )
        category_contribution = price * (1.0 - category_variable_ratio)
        weighted = proportion * category_contribution
        mix_contribution += weighted
        contribution_by_category[category_name] = {
            "proportion": round(proportion, 4),
            "unit_contribution": round(category_contribution, 4),
            "weighted_contribution": round(weighted, 4),
        }

    return {
        "predicted_daily_orders": round(orders, 4),
        "avg_item_price": round(price, 4),
        "list_price": round(list_price, 4),
        "platform_subsidy_rate": subsidy_rate,
        "gross_profit_margin": round(gross_profit_margin, 4),
        "net_profit": round(net_profit, 4),
        "payback_period_months": round(payback_months, 4) if math.isfinite(payback_months) else float("inf"),
        "net_profit_margin": round(net_profit_margin, 4),
        "monthly_revenue": round(monthly_revenue, 4),
        "monthly_fixed_costs": round(monthly_fixed, 4),
        "monthly_variable_costs": round(monthly_variable, 4),
        "monthly_gross_profit": round(monthly_gross_profit, 4),
        "unit_variable_cost": round(unit_variable_cost, 4),
        "unit_contribution": round(unit_contribution, 4),
        "variable_cost_ratio": round(variable_ratio, 6),
        "break_even_daily_orders": (
            round(break_even_daily_orders, 4) if math.isfinite(break_even_daily_orders) else float("inf")
        ),
        "applied_tiered_discounts": {key: round(value, 4) for key, value in discounts.items()},
        "cost_items": cost_items,
        "contribution_by_category": contribution_by_category,
        "category_mix_unit_contribution": round(mix_contribution, 4),
    }


def compute_break_even_scenarios(analysis_results: dict[str, Any]) -> list[dict[str, Any]]:
    """Break-even points under several scenarios (base, fixed cost +10%, price -10%)."""
    price = float(analysis_results["avg_item_price"])
    variable_ratio = float(analysis_results["variable_cost_ratio"])
    fixed = float(analysis_results["monthly_fixed_costs"])
    definitions = (
        ("Base case", 1.0, 1.0),
        ("Fixed costs +10%", 1.0, 1.10),
        ("Customer price -10%", 0.90, 1.0),
    )
    scenarios: list[dict[str, Any]] = []
    for name, price_multiplier, fixed_multiplier in definitions:
        scenario_price = price * price_multiplier
        scenario_fixed = fixed * fixed_multiplier
        unit_contribution = scenario_price * (1.0 - variable_ratio)
        if unit_contribution > 0:
            break_even = scenario_fixed / (DAYS_PER_MONTH * unit_contribution)
        else:
            break_even = float("inf")
        scenarios.append(
            {
                "scenario": name,
                "unit_contribution": unit_contribution,
                "monthly_fixed_costs": scenario_fixed,
                "break_even_daily_orders": break_even,
            }
        )
    return scenarios


def _net_profit_after_change(project: Any, attribute: str, multiplier: float) -> float:
    trial = copy.deepcopy(project)
    setattr(trial, attribute, float(getattr(trial, attribute)) * multiplier)
    prediction = predict_daily_orders(trial)
    return float(analyze_costs_and_profits(trial, prediction)["net_profit"])


def perform_sensitivity_analysis(project: Any, analysis_results: dict[str, Any]) -> dict[str, Any]:
    """Rank factors by the monthly net profit swing caused by a ±10% change.

    Returns:
        "sensitivity_analysis": list of (factor name, impact) pairs sorted by impact (desc),
            where impact is |net profit at +10% - net profit at -10%| per month.
        "suggestions": list of actionable suggestion strings.
    """
    rankings: list[tuple[str, float]] = []
    for attribute in SENSITIVITY_FACTORS:
        up = _net_profit_after_change(project, attribute, 1.0 + SENSITIVITY_CHANGE)
        down = _net_profit_after_change(project, attribute, 1.0 - SENSITIVITY_CHANGE)
        rankings.append((attribute, round(abs(up - down), 2)))
    rankings.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, rankings)
    return {"sensitivity_analysis": rankings, "suggestions": suggestions}


def _build_suggestions(
    project: Any, results: dict[str, Any], rankings: list[tuple[str, float]]
) -> list[str]:
    suggestions: list[str] = []
    net_profit = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    revenue = float(results.get("monthly_revenue", 0.0))
    gross_margin = float(results["gross_profit_margin"])
    predicted = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    if net_profit < 0:
        suggestions.append(
            f"Monthly net profit is negative ({net_profit:,.2f}); reduce fixed costs "
            "or raise daily order volume before opening."
        )

    if math.isinf(payback):
        suggestions.append(
            "The initial investment is not recovered under the current assumptions; revisit the cost structure."
        )
    elif meets_benchmark("payback_period_months", payback) is False:
        suggestions.append(
            f"Payback period of {format_metric_value('payback_period_months', payback)} exceeds the "
            f"benchmark of {format_metric_value('payback_period_months', 24.0)}; consider lower rent or higher volume."
        )

    if meets_benchmark("gross_profit_margin", gross_margin) is False:
        suggestions.append(
            f"Gross profit margin of {format_metric_value('gross_profit_margin', gross_margin)} is below the "
            f"benchmark of {format_metric_value('gross_profit_margin', 60.0)}; review ingredient and packaging costs."
        )

    if revenue > 0:
        ratio_checks = (
            ("ingredient_cost_ratio", project.ingredient_cost_ratio, "Ingredient cost ratio"),
            ("commission_rate", project.commission_rate, "Platform commission rate"),
            ("labor_cost_ratio", project.monthly_labor_cost / revenue, "Labor cost ratio"),
            ("rent_cost_ratio", project.monthly_rent / revenue, "Rent cost ratio"),
        )
        for metric, value, label in ratio_checks:
            if meets_benchmark(metric, value) is False:
                benchmark = get_benchmark(metric)
                target = format_metric_value(metric, benchmark.industry_value) if benchmark else "N/A"
                suggestions.append(
                    f"{label} of {format_metric_value(metric, value)} exceeds the benchmark of {target}; "
                    "renegotiate supplier, commission or lease terms."
                )

    if math.isfinite(break_even) and predicted > 0:
        if break_even >= predicted:
            suggestions.append(
                f"Break-even volume of {break_even:.1f} orders/day exceeds the forecast of {predicted:.1f}; "
                "volume must grow to cover costs."
            )
        else:
            margin = (predicted - break_even) / predicted
            suggestions.append(
                f"The forecast exceeds break-even by {margin:.1%} "
                f"({break_even:.1f} orders/day break-even vs {predicted:.1f} forecast)."
            )

    discounts = results.get("applied_tiered_discounts", {})
    if "ingredient" not in discounts:
        upcoming = [
            float(rule["threshold"])
            for rule in project.tiered_cost_rules
            if rule.get("target") == "ingredient" and float(rule["threshold"]) > revenue
        ]
        if upcoming:
            suggestions.append(
                f"Reach monthly revenue of {min(upcoming):,.0f} to unlock the ingredient bulk purchasing discount."
            )

    if rankings:
        top_factor, top_impact = rankings[0]
        suggestions.append(
            f"Net profit is most sensitive to '{top_factor}' (a ±10% change swings monthly profit by "
            f"about {top_impact:,.2f}); prioritise managing this factor."
        )

    if len(project.categories) == 1:
        suggestions.append("The category mix is a single category; diversifying the menu can lift in-store conversion.")

    if not suggestions:
        suggestions.append("All key indicators meet industry benchmarks; maintain the current operating plan.")
    return suggestions
