"""Cost structure, profit forecasting, break-even and sensitivity analysis."""

from __future__ import annotations

from typing import Any

from ..core.project_models import PARAMETER_ORDER, Project
from ..core.validators import BENCHMARKS


DAYS_PER_MONTH: int = 30
DEPRECIATION_MONTHS: int = 36
NEVER_PAYBACK_MONTHS: float = 999.0
NEVER_BREAK_EVEN: float = 999999.0
INGREDIENT_TIERS: tuple[tuple[float, float], ...] = (
    (300000.0, 0.05),  # monthly revenue >= threshold -> ingredient discount
    (150000.0, 0.02),
)
DELIVERY_SUBSIDY_ORDER_THRESHOLD: float = 6000.0  # monthly orders
DELIVERY_SUBSIDY_RATE: float = 0.02  # platform fee reduction when threshold met
SENSITIVITY_STEP: float = 0.10
RENT_SHARE_BENCHMARK: float = 0.12
LABOR_SHARE_BENCHMARK: float = 0.25
MARKETING_SHARE_BENCHMARK: float = 0.05
FIXED_COST_KEYS: tuple[str, ...] = ("rent", "labor", "marketing", "depreciation")
VARIABLE_COST_KEYS: tuple[str, ...] = ("ingredient", "packaging", "commission", "platform_fee")

FACTOR_LABELS: dict[str, str] = {
    "daily_customers": "Daily customer flow",
    "conversion_rate": "In-store conversion rate",
    "avg_item_price": "Average item price",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
    "commission_rate": "Commission rate",
    "platform_fee_rate": "Platform fee rate",
    "initial_investment": "Initial investment (depreciation)",
}

SENSITIVITY_FACTORS: tuple[str, ...] = tuple(
    name for name in PARAMETER_ORDER if name in FACTOR_LABELS
)


def _unit_price(results: dict) -> float:
    """Customer unit price actually charged (after platform subsidy)."""
    if "customer_unit_price" in results:
        return float(results["customer_unit_price"])
    return float(results["avg_item_price"])


def ingredient_discount(monthly_revenue: float) -> float:
    """Bulk-purchasing discount on ingredient cost based on monthly revenue tiers."""
    for threshold, discount in INGREDIENT_TIERS:
        if monthly_revenue >= threshold:
            return discount
    return 0.0


def _breakdown(
    daily_orders: float,
    unit_price: float,
    ingredient_cost_ratio: float,
    packaging_cost_ratio: float,
    commission_rate: float,
    platform_fee_rate: float,
    monthly_rent: float,
    monthly_labor_cost: float,
    monthly_marketing_cost: float,
    initial_investment: float,
) -> dict[str, Any]:
    """Compute the monthly P&L for given volumes and cost parameters."""
    monthly_orders = max(float(daily_orders), 0.0) * DAYS_PER_MONTH
    revenue = monthly_orders * float(unit_price)

    discount = ingredient_discount(revenue)
    ingredient = revenue * ingredient_cost_ratio * (1.0 - discount)
    packaging = revenue * packaging_cost_ratio

    subsidy = DELIVERY_SUBSIDY_RATE if monthly_orders >= DELIVERY_SUBSIDY_ORDER_THRESHOLD else 0.0
    platform_rate = max(platform_fee_rate - subsidy, 0.0)
    commission = revenue * commission_rate
    platform_fee = revenue * platform_rate

    depreciation = initial_investment / DEPRECIATION_MONTHS
    variable = ingredient + packaging + commission + platform_fee
    cogs = ingredient + packaging
    gross_profit = revenue - cogs
    contribution = revenue - variable
    fixed = monthly_rent + monthly_labor_cost + monthly_marketing_cost + depreciation
    net_profit = contribution - fixed

    return {
        "monthly_orders": monthly_orders,
        "revenue": revenue,
        "ingredient_discount": discount,
        "platform_rate": platform_rate,
        "ingredient": ingredient,
        "packaging": packaging,
        "commission": commission,
        "platform_fee": platform_fee,
        "rent": monthly_rent,
        "labor": monthly_labor_cost,
        "marketing": monthly_marketing_cost,
        "depreciation": depreciation,
        "variable_costs": variable,
        "fixed_costs": fixed,
        "gross_profit": gross_profit,
        "contribution": contribution,
        "net_profit": net_profit,
    }


def _cost_args(project: Project, daily_orders: float, unit_price: float) -> dict[str, float]:
    return {
        "daily_orders": float(daily_orders),
        "unit_price": float(unit_price),
        "ingredient_cost_ratio": float(project.ingredient_cost_ratio),
        "packaging_cost_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "monthly_rent": float(project.monthly_rent),
        "monthly_labor_cost": float(project.monthly_labor_cost),
        "monthly_marketing_cost": float(project.monthly_marketing_cost),
        "initial_investment": float(project.initial_investment),
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Forecast profitability from predicted orders and the project's cost structure.

    Returns a dict with the required keys (``predicted_daily_orders``,
    ``avg_item_price``, ``gross_profit_margin``, ``net_profit``,
    ``payback_period_months``) plus supporting metrics. No value is None.
    ``avg_item_price`` is the project's item price; ``customer_unit_price`` is
    the price charged after the platform subsidy.
    """
    daily = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results.get("effective_unit_price", project.avg_item_price))
    breakdown = _breakdown(**_cost_args(project, daily, price))

    monthly_orders = breakdown["monthly_orders"]
    revenue = breakdown["revenue"]
    net = breakdown["net_profit"]
    fixed = breakdown["fixed_costs"]

    if monthly_orders > 0:
        unit_contribution = breakdown["contribution"] / monthly_orders
    else:
        unit_contribution = 0.0

    if unit_contribution > 0:
        break_even_monthly = min(fixed / unit_contribution, NEVER_BREAK_EVEN)
    else:
        break_even_monthly = NEVER_BREAK_EVEN
    break_even_daily = min(break_even_monthly / DAYS_PER_MONTH, NEVER_BREAK_EVEN)

    investment = float(project.initial_investment)
    if investment <= 0:
        payback = 0.0
        within_horizon = True
    elif net > 0:
        raw_payback = investment / net
        payback = min(raw_payback, NEVER_PAYBACK_MONTHS)
        within_horizon = raw_payback < NEVER_PAYBACK_MONTHS
    else:
        payback = NEVER_PAYBACK_MONTHS
        within_horizon = False

    gross_margin = breakdown["gross_profit"] / revenue if revenue > 0 else 0.0
    contribution_margin = breakdown["contribution"] / revenue if revenue > 0 else 0.0
    net_margin = net / revenue if revenue > 0 else 0.0
    safety_margin = 1.0 - (break_even_daily / daily) if daily > 0 else 0.0

    cost_breakdown = {key: float(breakdown[key]) for key in VARIABLE_COST_KEYS + FIXED_COST_KEYS}

    return {
        "predicted_daily_orders": daily,
        "predicted_monthly_orders": monthly_orders,
        "avg_item_price": float(project.avg_item_price),
        "customer_unit_price": price,
        "monthly_revenue": revenue,
        "monthly_gross_profit": breakdown["gross_profit"],
        "gross_profit_margin": gross_margin,
        "contribution_margin": contribution_margin,
        "unit_contribution": unit_contribution,
        "variable_costs": breakdown["variable_costs"],
        "fixed_costs": fixed,
        "cost_breakdown": cost_breakdown,
        "net_profit": net,
        "net_profit_margin": net_margin,
        "payback_period_months": float(payback),
        "payback_within_horizon": bool(within_horizon),
        "break_even_daily_orders": float(break_even_daily),
        "break_even_monthly_orders": float(break_even_monthly),
        "safety_margin": float(safety_margin),
        "initial_investment": investment,
        "ingredient_discount": breakdown["ingredient_discount"],
        "platform_fee_rate_applied": breakdown["platform_rate"],
    }


def build_break_even_curve(project: Project, analysis_results: dict, points: int = 60) -> dict:
    """Revenue and total cost across a range of daily order volumes."""
    daily = float(analysis_results["predicted_daily_orders"])
    price = _unit_price(analysis_results)
    break_even = float(analysis_results.get("break_even_daily_orders", 0.0))
    upper = max(daily * 2.0, min(break_even, NEVER_BREAK_EVEN) * 1.5, 10.0)

    xs = [upper * i / points for i in range(points + 1)]
    revenue: list[float] = []
    total_cost: list[float] = []
    for x in xs:
        result = _breakdown(**_cost_args(project, x, price))
        revenue.append(result["revenue"])
        total_cost.append(result["revenue"] - result["net_profit"])
    return {
        "daily_orders": xs,
        "revenue": revenue,
        "total_cost": total_cost,
        "break_even_daily_orders": break_even,
    }


def _perturbed_net_profit(base_args: dict[str, float], factor: str) -> float:
    args = dict(base_args)
    scale = 1.0 + SENSITIVITY_STEP
    if factor in ("daily_customers", "conversion_rate"):
        args["daily_orders"] *= scale
    elif factor == "avg_item_price":
        args["unit_price"] *= scale
    else:
        args[factor] = args[factor] * scale
    return _breakdown(**args)["net_profit"]


def _build_suggestions(
    project: Project,
    breakdown: dict[str, Any],
    ranking: list[tuple[str, float]],
) -> list[str]:
    candidates: list[tuple[float, str]] = []
    revenue = breakdown["revenue"]

    def above(value: float, key: str, text: str) -> None:
        _, high = BENCHMARKS[key]
        if value > high:
            candidates.append(((value - high) / max(high, 1e-9), text))

    above(
        project.ingredient_cost_ratio,
        "ingredient_cost_ratio",
        f"Reduce the ingredient cost ratio from {project.ingredient_cost_ratio:.1%} toward the "
        f"{BENCHMARKS['ingredient_cost_ratio'][1]:.0%} benchmark via bulk purchasing tiers and supplier negotiation.",
    )
    above(
        project.packaging_cost_ratio,
        "packaging_cost_ratio",
        f"Standardize packaging and consolidate suppliers to cut the packaging cost ratio "
        f"from {project.packaging_cost_ratio:.1%}.",
    )
    above(
        project.commission_rate,
        "commission_rate",
        f"Shift orders toward direct channels (membership, mini-program) to reduce the "
        f"{project.commission_rate:.1%} commission burden.",
    )
    above(
        project.platform_fee_rate,
        "platform_fee_rate",
        f"Renegotiate the platform fee ({project.platform_fee_rate:.1%}) or reach the delivery "
        f"subsidy order threshold to lower it.",
    )

    conv_low, _ = BENCHMARKS["conversion_rate"]
    if project.conversion_rate < conv_low:
        candidates.append(
            (
                (conv_low - project.conversion_rate) / conv_low,
                f"Raise in-store conversion from {project.conversion_rate:.1%} through menu "
                f"optimization, combo pricing and improved storefront visibility.",
            )
        )

    if revenue > 0:
        rent_share = breakdown["rent"] / revenue
        if rent_share > RENT_SHARE_BENCHMARK:
            candidates.append(
                (
                    (rent_share - RENT_SHARE_BENCHMARK) / RENT_SHARE_BENCHMARK,
                    f"Rent equals {rent_share:.1%} of revenue (benchmark {RENT_SHARE_BENCHMARK:.0%}); "
                    f"negotiate lease terms or review the site.",
                )
            )
        labor_share = breakdown["labor"] / revenue
        if labor_share > LABOR_SHARE_BENCHMARK:
            candidates.append(
                (
                    (labor_share - LABOR_SHARE_BENCHMARK) / LABOR_SHARE_BENCHMARK,
                    f"Labor equals {labor_share:.1%} of revenue (benchmark {LABOR_SHARE_BENCHMARK:.0%}); "
                    f"optimize shift scheduling against the order curve.",
                )
            )
        marketing_share = breakdown["marketing"] / revenue
        if marketing_share > MARKETING_SHARE_BENCHMARK:
            candidates.append(
                (
                    (marketing_share - MARKETING_SHARE_BENCHMARK) / MARKETING_SHARE_BENCHMARK,
                    f"Marketing equals {marketing_share:.1%} of revenue; shift spend toward "
                    f"measurable, high-return promotions.",
                )
            )

    if breakdown["net_profit"] <= 0:
        candidates.append(
            (
                10.0,
                "Current volume does not cover fixed costs; increase daily orders or reduce "
                "fixed costs until monthly net profit turns positive.",
            )
        )

    candidates.sort(key=lambda item: item[0], reverse=True)
    texts = [text for _, text in candidates[:5]]

    for factor, impact in ranking:
        if len(texts) >= 3:
            break
        label = FACTOR_LABELS.get(factor, factor)
        text = (
            f"Monitor {label}: a 10% change moves monthly net profit by about {impact:,.0f}, "
            f"making it a priority control point."
        )
        if text not in texts:
            texts.append(text)
    return texts[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by impact on monthly net profit (10% change) and suggest improvements.

    Returns:
        ``suggestions``: list of 3-5 improvement suggestions.
        ``sensitivity_analysis``: list of (factor name, impact) pairs sorted by impact, descending.
    """
    daily = float(analysis_results["predicted_daily_orders"])
    price = _unit_price(analysis_results)
    base_args = _cost_args(project, daily, price)
    base_breakdown = _breakdown(**base_args)
    base_net = base_breakdown["net_profit"]

    impacts: list[tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        delta = _perturbed_net_profit(base_args, factor) - base_net
        impacts.append((factor, float(abs(delta))))
    impacts.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, base_breakdown, impacts)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": impacts,
    }
