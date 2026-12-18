"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""
from __future__ import annotations

import math

from ..core.project_models import Project
from ..core.validators import BENCHMARKS, OPERATIONAL_BENCHMARKS

OPERATING_DAYS = 30
DEPRECIATION_MONTHS = 60
MAX_SUGGESTIONS = 5

# Tiered cost structures: (threshold, relative discount)
INGREDIENT_TIERS = ((200_000.0, 0.08), (120_000.0, 0.04))  # monthly revenue thresholds
DELIVERY_TIERS = ((200.0, 0.15), (120.0, 0.05))  # daily order thresholds (commission & platform fee)

SENSITIVITY_STEP = 0.10
SENSITIVITY_FACTORS = (
    ("daily_orders", "Daily order volume"),
    ("avg_item_price", "Customer unit price"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Platform commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
)

FIXED_COST_ITEMS = ("rent", "labor", "marketing", "depreciation")
VARIABLE_COST_ITEMS = ("ingredient", "packaging", "commission", "platform_fee")


def _build_params(project: Project, daily_orders: float, customer_price: float) -> dict[str, float]:
    return {
        "daily_orders": daily_orders,
        "avg_item_price": customer_price,
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": project.platform_fee_rate,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
        "monthly_depreciation": project.initial_investment / DEPRECIATION_MONTHS,
    }


def _evaluate(params: dict[str, float]) -> dict:
    """Compute monthly economics for a parameter set, applying tiered cost structures."""
    orders = max(float(params["daily_orders"]), 0.0)
    price = max(float(params["avg_item_price"]), 0.0)
    daily_revenue = orders * price
    monthly_revenue = daily_revenue * OPERATING_DAYS
    notes: list[str] = []

    ingredient_ratio = float(params["ingredient_cost_ratio"])
    for threshold, discount in INGREDIENT_TIERS:
        if monthly_revenue >= threshold:
            ingredient_ratio *= 1.0 - discount
            notes.append(
                f"Bulk-purchasing tier: {discount:.0%} ingredient discount applies "
                f"(monthly revenue >= {threshold:,.0f})"
            )
            break

    packaging_ratio = float(params["packaging_cost_ratio"])
    commission = float(params["commission_rate"])
    platform_fee = float(params["platform_fee_rate"])
    for threshold, discount in DELIVERY_TIERS:
        if orders >= threshold:
            commission *= 1.0 - discount
            platform_fee *= 1.0 - discount
            notes.append(
                f"Delivery subsidy tier: {discount:.0%} off commission and platform fee "
                f"(daily orders >= {threshold:.0f})"
            )
            break

    ingredient_cost = monthly_revenue * ingredient_ratio
    packaging_cost = monthly_revenue * packaging_ratio
    commission_cost = monthly_revenue * commission
    platform_cost = monthly_revenue * platform_fee
    variable_cost = ingredient_cost + packaging_cost + commission_cost + platform_cost
    variable_ratio = ingredient_ratio + packaging_ratio + commission + platform_fee

    rent = float(params["monthly_rent"])
    labor = float(params["monthly_labor_cost"])
    marketing = float(params["monthly_marketing_cost"])
    depreciation = float(params["monthly_depreciation"])
    fixed_cost = rent + labor + marketing + depreciation

    net_profit = monthly_revenue - variable_cost - fixed_cost
    if monthly_revenue > 0:
        gross_margin = (monthly_revenue - ingredient_cost - packaging_cost) / monthly_revenue * 100.0
    else:
        gross_margin = 0.0

    return {
        "daily_revenue": daily_revenue,
        "monthly_revenue": monthly_revenue,
        "variable_ratio": variable_ratio,
        "monthly_variable_cost": variable_cost,
        "monthly_fixed_cost": fixed_cost,
        "net_profit": net_profit,
        "gross_profit_margin": gross_margin,
        "breakdown": {
            "ingredient": ingredient_cost,
            "packaging": packaging_cost,
            "commission": commission_cost,
            "platform_fee": platform_cost,
            "rent": rent,
            "labor": labor,
            "marketing": marketing,
            "depreciation": depreciation,
        },
        "notes": notes,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyse costs, contribution margin, break-even and profitability.

    Returns the prediction results merged with the following keys:
    ``predicted_daily_orders``, ``avg_item_price`` (customer unit price after subsidy),
    ``gross_profit_margin`` (percent), ``net_profit`` (monthly), ``payback_period_months``
    (``float('inf')`` when the store never pays back). Other keys describe the cost structure.
    """
    orders = float(prediction_results["daily_orders"])
    price = float(prediction_results["customer_unit_price"])
    params = _build_params(project, orders, price)
    m = _evaluate(params)

    net_profit = m["net_profit"]
    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = math.inf

    variable_ratio = m["variable_ratio"]
    unit_contribution = price * (1.0 - variable_ratio)
    denominator = OPERATING_DAYS * unit_contribution
    break_even = m["monthly_fixed_cost"] / denominator if denominator > 0 else math.inf

    monthly_revenue = m["monthly_revenue"]
    breakdown = m["breakdown"]
    if monthly_revenue > 0:
        labor_ratio = breakdown["labor"] / monthly_revenue
        rent_ratio = breakdown["rent"] / monthly_revenue
        marketing_ratio = breakdown["marketing"] / monthly_revenue
    else:
        labor_ratio = rent_ratio = marketing_ratio = 0.0

    category_contribution = {
        name: price * max(ratio, 0.0) * (1.0 - variable_ratio)
        for name, ratio in project.categories.items()
    }

    result = dict(prediction_results)
    result.update(
        {
            "predicted_daily_orders": orders,
            "avg_item_price": price,
            "gross_profit_margin": m["gross_profit_margin"],
            "net_profit": net_profit,
            "annual_net_profit": net_profit * 12.0,
            "payback_period_months": payback,
            "monthly_revenue": monthly_revenue,
            "monthly_variable_cost": m["monthly_variable_cost"],
            "monthly_fixed_cost": m["monthly_fixed_cost"],
            "variable_cost_ratio": variable_ratio,
            "contribution_margin_ratio": 1.0 - variable_ratio,
            "unit_contribution": unit_contribution,
            "break_even_daily_orders": break_even,
            "cost_breakdown": breakdown,
            "cost_classification": {
                "fixed": list(FIXED_COST_ITEMS),
                "variable": list(VARIABLE_COST_ITEMS),
            },
            "category_unit_contribution": category_contribution,
            "tier_notes": list(m["notes"]),
            "labor_ratio": labor_ratio,
            "rent_ratio": rent_ratio,
            "marketing_ratio": marketing_ratio,
        }
    )
    return result


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their effect on monthly net profit and suggest key improvement areas.

    ``sensitivity_analysis`` is a list of ``(factor name, impact %)`` pairs, where the impact is
    the percentage change in net profit caused by a +10% change in that factor, sorted by
    absolute impact (largest first). ``suggestions`` is a list of actionable recommendations.
    """
    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    base_params = _build_params(project, orders, price)
    base_net = _evaluate(base_params)["net_profit"]

    ranking: list[tuple[str, float]] = []
    for key, label in SENSITIVITY_FACTORS:
        shifted = dict(base_params)
        shifted[key] = shifted[key] * (1.0 + SENSITIVITY_STEP)
        new_net = _evaluate(shifted)["net_profit"]
        delta = new_net - base_net
        if abs(base_net) > 1e-9:
            impact = delta / abs(base_net) * 100.0
        else:
            impact = delta
        ranking.append((label, round(float(impact), 4)))
    ranking.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions = _build_suggestions(analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}


def _build_suggestions(analysis: dict, ranking: list[tuple[str, float]]) -> list[str]:
    issues: list[tuple[float, str]] = []
    monthly_revenue = float(analysis.get("monthly_revenue", 0.0))
    breakdown = analysis.get("cost_breakdown", {})

    if monthly_revenue > 0:
        ingredient_ratio = breakdown.get("ingredient", 0.0) / monthly_revenue
        low, high, _ = BENCHMARKS["ingredient_cost_ratio"]
        if ingredient_ratio > high:
            issues.append(
                (
                    (ingredient_ratio - high) / high,
                    f"Reduce ingredient cost: it is {ingredient_ratio:.1%} of revenue, above the "
                    f"{high:.0%} benchmark. Negotiate bulk purchasing and tighten portion control.",
                )
            )

        checks = [
            ("labor_ratio", "labor", "Labor cost", "tune shift scheduling and staffing levels"),
            ("rent_ratio", "rent", "Rent", "renegotiate the lease or relocate within the district"),
            ("marketing_ratio", "marketing", "Marketing spend", "shift to targeted, conversion-driven campaigns"),
        ]
        for bench_key, item, label, action in checks:
            value = breakdown.get(item, 0.0) / monthly_revenue
            _, high = OPERATIONAL_BENCHMARKS[bench_key]
            if value > high:
                issues.append(
                    (
                        (value - high) / high,
                        f"{label} is {value:.1%} of revenue, above the {high:.0%} benchmark: {action}.",
                    )
                )

        delivery_ratio = (breakdown.get("commission", 0.0) + breakdown.get("platform_fee", 0.0)) / monthly_revenue
        _, delivery_high = OPERATIONAL_BENCHMARKS["delivery_ratio"]
        if delivery_ratio > delivery_high:
            issues.append(
                (
                    (delivery_ratio - delivery_high) / delivery_high,
                    f"Platform commissions and fees take {delivery_ratio:.1%} of revenue: push "
                    "private-domain ordering and reach delivery subsidy thresholds.",
                )
            )

    net_profit = float(analysis.get("net_profit", 0.0))
    if net_profit < 0:
        be = float(analysis.get("break_even_daily_orders", math.inf))
        predicted = float(analysis.get("predicted_daily_orders", 0.0))
        be_text = f"{be:.1f}" if math.isfinite(be) else "n/a"
        issues.append(
            (
                10.0,
                f"Monthly net profit is negative ({net_profit:,.0f}). Raise daily orders from "
                f"{predicted:.1f} to at least {be_text} or cut fixed costs.",
            )
        )

    payback = float(analysis.get("payback_period_months", math.inf))
    if not math.isfinite(payback) or payback > 36:
        issues.append(
            (
                5.0,
                "Payback period exceeds 36 months; consider lowering the initial investment "
                "or improving the contribution margin.",
            )
        )

    if ranking:
        top_name, top_impact = ranking[0]
        issues.append(
            (
                2.0,
                f"Focus management attention on {top_name}: a 10% change moves monthly net "
                f"profit by {top_impact:+.1f}%.",
            )
        )

    issues.sort(key=lambda item: item[0], reverse=True)
    selected = [text for _, text in issues[:MAX_SUGGESTIONS]]
    if not selected:
        selected = ["All key metrics are within industry benchmarks; keep monitoring monthly."]
    return selected
