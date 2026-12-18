"""Cost structure, contribution margin, profit, break-even and sensitivity analysis."""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Tuple

from ..core.validation import compare_with_benchmarks
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
# (minimum daily orders, discount rate on ingredient cost) - bulk purchasing tiers
INGREDIENT_BULK_TIERS: Tuple[Tuple[float, float], ...] = ((500, 0.08), (300, 0.05), (150, 0.02))
# (minimum daily orders, relative reduction of commission) - delivery subsidy tiers
DELIVERY_SUBSIDY_TIERS: Tuple[Tuple[float, float], ...] = ((400, 0.10),)

GROSS_MARGIN_WARNING = 0.55
PAYBACK_WARNING_MONTHS = 24.0
RENT_RATIO_WARNING = 0.12
SENSITIVITY_SHOCK = 0.10

PARAM_KEYS = (
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
)
SENSITIVITY_FACTORS = ("avg_item_price", "predicted_daily_orders") + PARAM_KEYS


def tier_discount(daily_orders: float, tiers: Tuple[Tuple[float, float], ...]) -> float:
    """Return the discount of the highest tier reached by ``daily_orders``."""
    for threshold, rate in sorted(tiers, key=lambda t: t[0], reverse=True):
        if daily_orders >= threshold:
            return rate
    return 0.0


def _project_cost_params(project: Any) -> Dict[str, float]:
    return {key: float(getattr(project, key)) for key in PARAM_KEYS}


def _cost_structure(price: float, daily_orders: float, params: Mapping[str, float]) -> Dict[str, Any]:
    """Compute monthly economics for a given unit price and daily order volume."""
    ingredient_discount = tier_discount(daily_orders, INGREDIENT_BULK_TIERS)
    delivery_discount = tier_discount(daily_orders, DELIVERY_SUBSIDY_TIERS)

    ingredient_ratio = params["ingredient_cost_ratio"] * (1.0 - ingredient_discount)
    packaging_ratio = params["packaging_cost_ratio"]
    commission_ratio = params["commission_rate"] * (1.0 - delivery_discount)
    platform_ratio = params["platform_fee_rate"]
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio

    unit_contribution = price * (1.0 - variable_ratio)
    monthly_orders = daily_orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price

    variable_costs = {
        "ingredients": monthly_revenue * ingredient_ratio,
        "packaging": monthly_revenue * packaging_ratio,
        "commission": monthly_revenue * commission_ratio,
        "platform_fee": monthly_revenue * platform_ratio,
    }
    depreciation = params["initial_investment"] / DEPRECIATION_MONTHS
    fixed_costs = {
        "rent": params["monthly_rent"],
        "labor": params["monthly_labor_cost"],
        "marketing": params["monthly_marketing_cost"],
        "equipment_depreciation": depreciation,
    }
    monthly_variable = sum(variable_costs.values())
    monthly_fixed = sum(fixed_costs.values())
    monthly_gross = monthly_revenue - variable_costs["ingredients"] - variable_costs["packaging"]
    net_profit = monthly_revenue - monthly_variable - monthly_fixed

    return {
        "unit_contribution": unit_contribution,
        "variable_cost_ratio": variable_ratio,
        "monthly_revenue": monthly_revenue,
        "monthly_gross_profit": monthly_gross,
        "monthly_variable_cost": monthly_variable,
        "monthly_fixed_cost": monthly_fixed,
        "net_profit": net_profit,
        "monthly_cash_flow": net_profit + depreciation,
        "variable_costs": variable_costs,
        "fixed_costs": fixed_costs,
        "ingredient_discount_rate": ingredient_discount,
        "delivery_subsidy_rate": delivery_discount,
    }


def break_even_daily_orders(unit_contribution: float, monthly_fixed_cost: float) -> float:
    """Daily orders needed to cover fixed costs. Returns -1.0 if unreachable."""
    if unit_contribution <= 0:
        return -1.0
    return monthly_fixed_cost / (DAYS_PER_MONTH * unit_contribution)


def build_break_even_scenarios(
    price: float, variable_ratio: float, monthly_fixed_cost: float
) -> List[Dict[str, Any]]:
    """Break-even points under alternative scenarios (price, variable and fixed cost shocks)."""
    definitions = [
        ("Base", price, variable_ratio, monthly_fixed_cost),
        ("Price -10%", price * 0.9, variable_ratio, monthly_fixed_cost),
        ("Variable cost +10%", price, variable_ratio * 1.1, monthly_fixed_cost),
        ("Fixed cost +10%", price, variable_ratio, monthly_fixed_cost * 1.1),
    ]
    scenarios = []
    for label, unit_price, ratio, fixed in definitions:
        contribution = unit_price * (1.0 - ratio)
        scenarios.append(
            {
                "scenario": label,
                "unit_price": unit_price,
                "unit_contribution": contribution,
                "monthly_fixed_cost": fixed,
                "break_even_daily_orders": break_even_daily_orders(contribution, fixed),
            }
        )
    return scenarios


def analyze_costs_and_profits(project: Any, prediction_results: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Compute KPIs, cost structure, contribution margins and break-even figures."""
    if prediction_results is None:
        prediction_results = predict_daily_orders(project)

    daily_orders = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results.get("customer_unit_price", project.avg_item_price))
    params = _project_cost_params(project)
    structure = _cost_structure(price, daily_orders, params)

    revenue = structure["monthly_revenue"]
    gross_margin = structure["monthly_gross_profit"] / revenue if revenue > 0 else 0.0
    net_profit = structure["net_profit"]

    investment = params["initial_investment"]
    cash_flow = structure["monthly_cash_flow"]
    if investment <= 0:
        payback = 0.0
    elif cash_flow > 0:
        payback = investment / cash_flow
    else:
        payback = -1.0  # never pays back

    rent_ratio = params["monthly_rent"] / revenue if revenue > 0 else 0.0
    monthly_orders = daily_orders * DAYS_PER_MONTH
    category_contributions = {}
    for name, proportion in project.categories.items():
        category_contributions[name] = {
            "proportion": proportion,
            "unit_contribution": structure["unit_contribution"],
            "monthly_contribution": structure["unit_contribution"] * monthly_orders * proportion,
        }

    break_even = break_even_daily_orders(structure["unit_contribution"], structure["monthly_fixed_cost"])
    scenarios = build_break_even_scenarios(
        price, structure["variable_cost_ratio"], structure["monthly_fixed_cost"]
    )

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_revenue": revenue,
        "monthly_gross_profit": structure["monthly_gross_profit"],
        "monthly_variable_cost": structure["monthly_variable_cost"],
        "monthly_fixed_cost": structure["monthly_fixed_cost"],
        "monthly_cash_flow": cash_flow,
        "unit_contribution": structure["unit_contribution"],
        "variable_cost_ratio": structure["variable_cost_ratio"],
        "break_even_daily_orders": break_even,
        "break_even_scenarios": scenarios,
        "cost_structure": {
            "variable": dict(structure["variable_costs"]),
            "fixed": dict(structure["fixed_costs"]),
        },
        "category_contributions": category_contributions,
        "ingredient_discount_rate": structure["ingredient_discount_rate"],
        "delivery_subsidy_rate": structure["delivery_subsidy_rate"],
        "rent_to_revenue_ratio": rent_ratio,
    }


def _net_profit_from_state(state: Mapping[str, float]) -> float:
    params = {key: state[key] for key in PARAM_KEYS}
    return _cost_structure(state["avg_item_price"], state["predicted_daily_orders"], params)["net_profit"]


def _build_suggestions(
    project: Any, results: Mapping[str, Any], sensitivity: List[Tuple[str, float]]
) -> List[str]:
    messages: List[str] = list(compare_with_benchmarks(project))

    margin = float(results["gross_profit_margin"])
    if margin < GROSS_MARGIN_WARNING:
        messages.append(
            f"Gross profit margin {margin:.1%} is below the {GROSS_MARGIN_WARNING:.0%} target: "
            "review ingredient and packaging costs or the pricing strategy."
        )

    net = float(results["net_profit"])
    break_even = float(results["break_even_daily_orders"])
    if net <= 0:
        if break_even > 0:
            messages.append(
                f"Predicted monthly net profit is not positive; reach at least "
                f"{break_even:.1f} orders/day or reduce fixed costs."
            )
        else:
            messages.append(
                "Contribution margin is not positive; the store cannot break even at any volume."
            )

    payback = float(results["payback_period_months"])
    if payback < 0:
        messages.append("The initial investment is not recovered under current assumptions.")
    elif payback > PAYBACK_WARNING_MONTHS:
        messages.append(
            f"Payback period of {payback:.1f} months exceeds {PAYBACK_WARNING_MONTHS:.0f} months; "
            "consider lowering the investment or improving volume."
        )

    rent_ratio = float(results["rent_to_revenue_ratio"])
    if rent_ratio > RENT_RATIO_WARNING:
        messages.append(
            f"Rent accounts for {rent_ratio:.1%} of revenue (above {RENT_RATIO_WARNING:.0%}); "
            "renegotiate the lease or seek a higher-traffic location."
        )

    if sensitivity:
        top_factor = sensitivity[0][0]
        messages.append(
            f"The most sensitive driver is '{top_factor}'; prioritise monitoring and managing it."
        )
    if not messages:
        messages.append("All indicators are within the reference ranges.")
    return messages


def perform_sensitivity_analysis(project: Any, analysis_results: Mapping[str, Any]) -> Dict[str, Any]:
    """Rank factors by their impact on monthly net profit for a +/-10% change.

    Returns ``suggestions`` (list of str) and ``sensitivity_analysis`` (list of
    (factor name, impact in CNY per month) pairs, sorted from most to least sensitive).
    """
    daily_orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    base_state: Dict[str, float] = {
        "avg_item_price": price,
        "predicted_daily_orders": daily_orders,
    }
    base_state.update(_project_cost_params(project))

    impacts: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        if factor not in base_state:
            continue
        low_state = dict(base_state)
        high_state = dict(base_state)
        low_state[factor] = base_state[factor] * (1.0 - SENSITIVITY_SHOCK)
        high_state[factor] = base_state[factor] * (1.0 + SENSITIVITY_SHOCK)
        impact = abs(_net_profit_from_state(high_state) - _net_profit_from_state(low_state)) / 2.0
        impacts.append((factor, float(impact)))

    impacts.sort(key=lambda item: item[1], reverse=True)
    sensitivity = [(name, round(value, 2)) for name, value in impacts]
    suggestions = _build_suggestions(project, analysis_results, sensitivity)
    return {"suggestions": suggestions, "sensitivity_analysis": sensitivity}
