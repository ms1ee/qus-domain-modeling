"""Cost structure, contribution margin, break-even and sensitivity analysis."""

from __future__ import annotations

from ..core.project_models import INDUSTRY_BENCHMARKS, Project

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NEVER_PAYBACK_MONTHS = 999.0
UNREACHABLE_ORDERS = 999999.0
SENSITIVITY_STEP = 0.10
PAYBACK_TARGET_MONTHS = 24.0
# (minimum daily orders, ingredient discount) for bulk purchasing tiers.
BULK_INGREDIENT_TIERS = ((800.0, 0.05), (500.0, 0.03))
# Delivery subsidy: commission reduction once daily orders reach the threshold.
DELIVERY_SUBSIDY_THRESHOLD = 600.0
DELIVERY_SUBSIDY_RATE = 0.02

SENSITIVITY_DRIVERS = (
    ("Daily orders", "daily_orders"),
    ("Average item price", "price"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Depreciation", "monthly_depreciation"),
)


def _ingredient_discount(daily_orders: float) -> float:
    for threshold, discount in BULK_INGREDIENT_TIERS:
        if daily_orders >= threshold:
            return discount
    return 0.0


def _build_inputs(project: Project, daily_orders: float, price: float) -> dict[str, float]:
    """Collect the driver values used by the financial model."""
    return {
        "daily_orders": float(daily_orders),
        "price": float(price),
        "ingredient_cost_ratio": float(project.ingredient_cost_ratio),
        "packaging_cost_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "monthly_rent": float(project.monthly_rent),
        "monthly_labor_cost": float(project.monthly_labor_cost),
        "monthly_marketing_cost": float(project.monthly_marketing_cost),
        "monthly_depreciation": float(project.initial_investment) / DEPRECIATION_MONTHS,
    }


def _financials(inputs: dict[str, float]) -> dict:
    """Compute unit and monthly economics for the given drivers."""
    orders = max(0.0, inputs["daily_orders"])
    price = max(0.0, inputs["price"])

    discount = _ingredient_discount(orders)
    subsidy_applied = orders >= DELIVERY_SUBSIDY_THRESHOLD
    commission_rate = max(
        0.0, inputs["commission_rate"] - (DELIVERY_SUBSIDY_RATE if subsidy_applied else 0.0)
    )

    ingredient_unit = price * inputs["ingredient_cost_ratio"] * (1.0 - discount)
    packaging_unit = price * inputs["packaging_cost_ratio"]
    commission_unit = price * commission_rate
    platform_unit = price * inputs["platform_fee_rate"]
    variable_unit = ingredient_unit + packaging_unit + commission_unit + platform_unit

    monthly_orders = orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price
    variable_costs = {
        "ingredient": monthly_orders * ingredient_unit,
        "packaging": monthly_orders * packaging_unit,
        "commission": monthly_orders * commission_unit,
        "platform_fee": monthly_orders * platform_unit,
    }
    monthly_variable = sum(variable_costs.values())
    monthly_gross = monthly_revenue - monthly_variable

    fixed_costs = {
        "rent": inputs["monthly_rent"],
        "labor": inputs["monthly_labor_cost"],
        "marketing": inputs["monthly_marketing_cost"],
        "depreciation": inputs["monthly_depreciation"],
    }
    monthly_fixed = sum(fixed_costs.values())
    monthly_net = monthly_gross - monthly_fixed
    margin = monthly_gross / monthly_revenue if monthly_revenue > 0 else 0.0

    return {
        "monthly_revenue": monthly_revenue,
        "monthly_variable_costs": monthly_variable,
        "monthly_gross_profit": monthly_gross,
        "monthly_fixed_costs": monthly_fixed,
        "monthly_net_profit": monthly_net,
        "gross_profit_margin": margin,
        "variable_cost_per_order": variable_unit,
        "contribution_per_order": price - variable_unit,
        "variable_costs": variable_costs,
        "fixed_costs": fixed_costs,
        "ingredient_discount": discount,
        "delivery_subsidy_applied": subsidy_applied,
    }


def _payback_months(initial_investment: float, monthly_net: float) -> float:
    if initial_investment <= 0:
        return 0.0
    if monthly_net <= 0:
        return NEVER_PAYBACK_MONTHS
    return min(NEVER_PAYBACK_MONTHS, initial_investment / monthly_net)


def _break_even_orders(monthly_fixed: float, contribution_per_order: float) -> float:
    if contribution_per_order <= 0:
        return UNREACHABLE_ORDERS
    return monthly_fixed / (DAYS_PER_MONTH * contribution_per_order)


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyse costs, margins, payback and break-even for the predicted order volume."""
    orders = float(prediction_results.get("daily_orders", 0.0))
    price = float(project.avg_item_price)
    fin = _financials(_build_inputs(project, orders, price))

    net = fin["monthly_net_profit"]
    contribution = fin["contribution_per_order"]
    mix = project.normalized_categories()
    category_contribution = {name: contribution * ratio for name, ratio in mix.items()}

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "customer_unit_price": float(prediction_results.get("customer_unit_price", price)),
        "gross_profit_margin": fin["gross_profit_margin"],
        "net_profit": net,
        "payback_period_months": _payback_months(float(project.initial_investment), net),
        "monthly_revenue": fin["monthly_revenue"],
        "monthly_gross_profit": fin["monthly_gross_profit"],
        "monthly_variable_costs": fin["monthly_variable_costs"],
        "monthly_fixed_costs": fin["monthly_fixed_costs"],
        "variable_cost_per_order": fin["variable_cost_per_order"],
        "contribution_per_order": contribution,
        "break_even_daily_orders": _break_even_orders(fin["monthly_fixed_costs"], contribution),
        "cost_structure": {"fixed": fin["fixed_costs"], "variable": fin["variable_costs"]},
        "category_contribution": category_contribution,
        "ingredient_discount": fin["ingredient_discount"],
        "delivery_subsidy_applied": fin["delivery_subsidy_applied"],
        "prediction": dict(prediction_results),
    }


def break_even_scenarios(
    project: Project,
    analysis_results: dict,
    price_changes: tuple[float, ...] = (-0.10, 0.0, 0.10),
) -> list[dict]:
    """Break-even points under different average item price scenarios."""
    orders = float(analysis_results["predicted_daily_orders"])
    base_price = float(analysis_results["avg_item_price"])
    scenarios = []
    for change in price_changes:
        price = base_price * (1.0 + change)
        fin = _financials(_build_inputs(project, orders, price))
        contribution = fin["contribution_per_order"]
        fixed = fin["monthly_fixed_costs"]
        label = "Base price" if change == 0 else f"Price {change * 100:+.0f}%"
        scenarios.append(
            {
                "label": label,
                "price": price,
                "predicted_daily_orders": orders,
                "fixed_costs": fixed,
                "variable_cost_per_order": fin["variable_cost_per_order"],
                "contribution_per_order": contribution,
                "break_even_daily_orders": _break_even_orders(fixed, contribution),
            }
        )
    return scenarios


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank drivers by the monthly net profit impact of a 10% change, and give suggestions."""
    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    base_inputs = _build_inputs(project, orders, price)
    base = _financials(base_inputs)
    base_net = base["monthly_net_profit"]

    ranking: list[tuple[str, float]] = []
    for label, key in SENSITIVITY_DRIVERS:
        bumped = dict(base_inputs)
        bumped[key] = bumped[key] * (1.0 + SENSITIVITY_STEP)
        delta = _financials(bumped)["monthly_net_profit"] - base_net
        ranking.append((label, float(delta)))
    ranking.sort(key=lambda pair: abs(pair[1]), reverse=True)

    suggestions: list[str] = []

    margin = base["gross_profit_margin"]
    low, high = INDUSTRY_BENCHMARKS["gross_profit_margin"]
    if margin < low:
        suggestions.append(
            f"Gross profit margin {margin:.1%} is below the benchmark {low:.0%}-{high:.0%}: "
            "raise the average item price or reduce ingredient, packaging and commission costs."
        )

    checks = (
        ("Ingredient cost ratio", project.ingredient_cost_ratio, "ingredient_cost_ratio",
         "negotiate bulk purchasing or revise recipes and portions"),
        ("Packaging cost ratio", project.packaging_cost_ratio, "packaging_cost_ratio",
         "switch to lower-cost packaging or reduce packaging per order"),
        ("Commission rate", project.commission_rate, "commission_rate",
         "review delivery platform terms and grow self-pickup or private traffic"),
        ("Platform fee rate", project.platform_fee_rate, "platform_fee_rate",
         "review payment and platform service fees"),
    )
    for label, value, key, advice in checks:
        low, high = INDUSTRY_BENCHMARKS[key]
        if value > high:
            suggestions.append(
                f"{label} {value:.1%} is above the benchmark {low:.0%}-{high:.0%}: {advice}."
            )

    revenue = base["monthly_revenue"]
    if revenue > 0:
        ratio_checks = (
            ("Rent-to-revenue", project.monthly_rent / revenue, "rent_to_revenue",
             "renegotiate the lease or improve sales density"),
            ("Labor-to-revenue", project.monthly_labor_cost / revenue, "labor_to_revenue",
             "optimise scheduling and peak-hour staffing"),
            ("Marketing-to-revenue", project.monthly_marketing_cost / revenue, "marketing_to_revenue",
             "shift promotion budget to higher-return channels"),
        )
        for label, value, key, advice in ratio_checks:
            low, high = INDUSTRY_BENCHMARKS[key]
            if value > high:
                suggestions.append(
                    f"{label} {value:.1%} is above the benchmark {low:.0%}-{high:.0%}: {advice}."
                )

    net = base_net
    payback = float(analysis_results.get("payback_period_months", NEVER_PAYBACK_MONTHS))
    if net <= 0:
        suggestions.append(
            f"Monthly net profit is negative (CNY {net:,.2f}); the store is not financially "
            "feasible under the current assumptions."
        )
    elif payback > PAYBACK_TARGET_MONTHS:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds the {PAYBACK_TARGET_MONTHS:.0f}-month "
            "target: reduce fixed costs or raise order volume."
        )

    break_even = float(analysis_results.get("break_even_daily_orders", UNREACHABLE_ORDERS))
    if break_even < UNREACHABLE_ORDERS and orders < break_even:
        suggestions.append(
            f"Predicted daily orders ({orders:.1f}) are below the break-even level "
            f"({break_even:.1f}): increase exposure, in-store conversion or order conversion."
        )

    if ranking:
        top_label, top_delta = ranking[0]
        suggestions.append(
            f"Most sensitive driver is '{top_label}': a {SENSITIVITY_STEP:.0%} change moves "
            f"monthly net profit by CNY {top_delta:+,.2f}; manage it as the first priority."
        )

    if not suggestions:
        suggestions.append("All key metrics are within industry benchmarks; maintain current operations.")

    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
