"""Cost structure, contribution margin, break-even, payback and sensitivity analysis."""

from __future__ import annotations

from ..core.project_models import Project

PAYBACK_CAP_MONTHS = 999.0
UNREACHABLE_ORDERS = 999999.0
DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
BULK_ORDER_THRESHOLD = 6000.0
BULK_INGREDIENT_DISCOUNT = 0.05
DELIVERY_SUBSIDY_THRESHOLD = 9000.0
DELIVERY_SUBSIDY_FEE_FACTOR = 0.8
CATEGORY_MARGIN_FACTORS = {"main": 1.0, "side": 1.1, "drink": 1.3, "dessert": 1.2}
SENSITIVITY_STEP = 0.10

# Factor names in the fixed order in which the parameters are entered.
FACTOR_ORDER = (
    "avg_item_price",
    "daily_orders",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
)

_FACTOR_TO_PARAM = {
    "avg_item_price": "price",
    "daily_orders": "daily_orders",
    "ingredient_cost_ratio": "ingredient_ratio",
    "packaging_cost_ratio": "packaging_ratio",
    "monthly_rent": "monthly_rent",
    "monthly_labor_cost": "monthly_labor",
    "monthly_marketing_cost": "monthly_marketing",
    "commission_rate": "commission_rate",
    "platform_fee_rate": "platform_fee_rate",
}


def _economics(
    price: float,
    daily_orders: float,
    ingredient_ratio: float,
    packaging_ratio: float,
    commission_rate: float,
    platform_fee_rate: float,
    monthly_rent: float,
    monthly_labor: float,
    monthly_marketing: float,
    initial_investment: float,
) -> dict:
    """Monthly economics for given parameters, including tiered cost structures."""
    monthly_orders = max(0.0, daily_orders) * DAYS_PER_MONTH
    revenue = monthly_orders * price

    # Tier 1: bulk purchasing discount on ingredients.
    ingredient_eff = ingredient_ratio
    if monthly_orders >= BULK_ORDER_THRESHOLD:
        ingredient_eff = ingredient_ratio * (1.0 - BULK_INGREDIENT_DISCOUNT)
    # Tier 2: delivery platform fee subsidy at high volume.
    platform_eff = platform_fee_rate
    if monthly_orders >= DELIVERY_SUBSIDY_THRESHOLD:
        platform_eff = platform_fee_rate * DELIVERY_SUBSIDY_FEE_FACTOR

    ingredient_cost = revenue * ingredient_eff
    packaging_cost = revenue * packaging_ratio
    commission_cost = revenue * commission_rate
    platform_cost = revenue * platform_eff
    variable_costs = ingredient_cost + packaging_cost + commission_cost + platform_cost

    gross_profit = revenue - ingredient_cost - packaging_cost
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0

    depreciation = initial_investment / DEPRECIATION_MONTHS
    fixed_costs = monthly_rent + monthly_labor + monthly_marketing + depreciation
    net_profit = revenue - variable_costs - fixed_costs

    variable_ratio = ingredient_eff + packaging_ratio + commission_rate + platform_eff
    contribution_per_order = price * (1.0 - variable_ratio)
    contribution_margin_ratio = 1.0 - variable_ratio

    if contribution_per_order > 0:
        break_even_monthly_orders = fixed_costs / contribution_per_order
    else:
        break_even_monthly_orders = UNREACHABLE_ORDERS * DAYS_PER_MONTH
    break_even_monthly_orders = min(break_even_monthly_orders, UNREACHABLE_ORDERS * DAYS_PER_MONTH)

    return {
        "monthly_orders": float(monthly_orders),
        "monthly_revenue": float(revenue),
        "ingredient_cost": float(ingredient_cost),
        "packaging_cost": float(packaging_cost),
        "commission_cost": float(commission_cost),
        "platform_cost": float(platform_cost),
        "variable_costs": float(variable_costs),
        "gross_profit": float(gross_profit),
        "gross_profit_margin": float(gross_margin),
        "depreciation": float(depreciation),
        "fixed_costs": float(fixed_costs),
        "net_profit": float(net_profit),
        "variable_cost_ratio": float(variable_ratio),
        "contribution_per_order": float(contribution_per_order),
        "contribution_margin_ratio": float(contribution_margin_ratio),
        "break_even_monthly_orders": float(break_even_monthly_orders),
        "break_even_daily_orders": float(break_even_monthly_orders / DAYS_PER_MONTH),
        "break_even_monthly_revenue": float(break_even_monthly_orders * price),
        "ingredient_cost_ratio_effective": float(ingredient_eff),
        "platform_fee_rate_effective": float(platform_eff),
    }


def _base_params(project: Project, daily_orders: float) -> dict:
    return {
        "price": project.avg_item_price,
        "daily_orders": daily_orders,
        "ingredient_ratio": project.ingredient_cost_ratio,
        "packaging_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": project.platform_fee_rate,
        "monthly_rent": project.monthly_rent,
        "monthly_labor": project.monthly_labor_cost,
        "monthly_marketing": project.monthly_marketing_cost,
        "initial_investment": project.initial_investment,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyse cost structure, margins, net profit and payback period."""
    daily_orders = float(prediction_results.get("predicted_daily_orders", 0.0))
    price = float(project.avg_item_price)
    econ = _economics(**_base_params(project, daily_orders))

    investment = float(project.initial_investment)
    net_profit = econ["net_profit"]
    if investment <= 0:
        payback = 0.0
    elif net_profit <= 0:
        payback = PAYBACK_CAP_MONTHS
    else:
        payback = min(PAYBACK_CAP_MONTHS, investment / net_profit)

    total_mix = sum(max(0.0, v) for v in project.categories.values()) or 1.0
    category_unit_contribution: dict[str, float] = {}
    weighted_unit = 0.0
    for name, ratio in project.categories.items():
        factor = CATEGORY_MARGIN_FACTORS.get(name.strip().lower(), 1.0)
        unit = price * factor * econ["contribution_margin_ratio"]
        category_unit_contribution[name] = float(unit)
        weighted_unit += unit * (max(0.0, ratio) / total_mix)

    results = {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "customer_unit_price": float(
            prediction_results.get("customer_unit_price", price)
        ),
        "gross_profit_margin": econ["gross_profit_margin"],
        "gross_profit": econ["gross_profit"],
        "net_profit": float(net_profit),
        "payback_period_months": float(payback),
        "monthly_orders": econ["monthly_orders"],
        "monthly_revenue": econ["monthly_revenue"],
        "variable_costs": econ["variable_costs"],
        "variable_cost_ratio": econ["variable_cost_ratio"],
        "fixed_costs": econ["fixed_costs"],
        "contribution_per_order": econ["contribution_per_order"],
        "contribution_margin_ratio": econ["contribution_margin_ratio"],
        "break_even_monthly_orders": econ["break_even_monthly_orders"],
        "break_even_daily_orders": econ["break_even_daily_orders"],
        "break_even_monthly_revenue": econ["break_even_monthly_revenue"],
        "cost_breakdown": {
            "ingredient": econ["ingredient_cost"],
            "packaging": econ["packaging_cost"],
            "commission": econ["commission_cost"],
            "platform_fee": econ["platform_cost"],
            "rent": float(project.monthly_rent),
            "labor": float(project.monthly_labor_cost),
            "marketing": float(project.monthly_marketing_cost),
            "depreciation": econ["depreciation"],
        },
        "category_unit_contribution": category_unit_contribution,
        "weighted_unit_contribution": float(weighted_unit),
    }
    return results


def _suggestions(
    project: Project, analysis: dict, ranking: list[tuple[str, float]]
) -> list[str]:
    candidates: list[str] = []
    revenue = float(analysis.get("monthly_revenue", 0.0))

    if analysis.get("gross_profit_margin", 0.0) < 0.62:
        candidates.append(
            "Gross margin is below 62%: renegotiate ingredient supply contracts and "
            "tighten portion control to lower the ingredient cost ratio."
        )
    if revenue > 0 and project.monthly_rent / revenue > 0.12:
        candidates.append(
            "Rent exceeds 12% of revenue: review lease terms or consider relocating "
            "to a lower-rent business circle."
        )
    if revenue > 0 and project.monthly_labor_cost / revenue > 0.30:
        candidates.append(
            "Labor cost exceeds 30% of revenue: optimise shift scheduling and "
            "cross-train staff for peak hours."
        )
    if revenue > 0 and project.monthly_marketing_cost / revenue > 0.08:
        candidates.append(
            "Marketing spend exceeds 8% of revenue: shift budget toward private-domain "
            "traffic and member retention."
        )
    channel_share = (
        analysis.get("commission_rate_effective", project.commission_rate)
        + analysis.get("platform_fee_rate_effective", project.platform_fee_rate)
    )
    if channel_share > 0.20:
        candidates.append(
            "Delivery channel costs exceed 20% of revenue: encourage direct ordering "
            "and negotiate platform commission tiers."
        )
    if analysis.get("break_even_daily_orders", 0.0) > analysis.get("predicted_daily_orders", 0.0):
        candidates.append(
            "Predicted daily orders are below break-even: raise traffic through "
            "location-targeted promotion or menu upgrades to increase conversion."
        )
    if project.conversion_rate < 0.25:
        candidates.append(
            "In-store conversion is below 25%: refine the menu and signage to lift "
            "the conversion rate."
        )

    for name, impact in ranking:
        if len(candidates) >= 3:
            break
        candidates.append(
            f"Prioritise {name}: a 10% change moves monthly net profit by about "
            f"{impact:,.0f} CNY, so track it closely."
        )
    return candidates[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by impact on monthly net profit and suggest improvements.

    Each factor is moved by +/-10%; the impact is half the net-profit swing.
    """
    daily_orders = float(analysis_results.get("predicted_daily_orders", 0.0))
    base = _base_params(project, daily_orders)

    impacts: list[tuple[str, float]] = []
    for factor in FACTOR_ORDER:
        param = _FACTOR_TO_PARAM[factor]
        low_params = dict(base)
        high_params = dict(base)
        low_params[param] = base[param] * (1.0 - SENSITIVITY_STEP)
        high_params[param] = base[param] * (1.0 + SENSITIVITY_STEP)
        net_low = _economics(**low_params)["net_profit"]
        net_high = _economics(**high_params)["net_profit"]
        impacts.append((factor, float(abs(net_high - net_low) / 2.0)))

    ranking = sorted(impacts, key=lambda pair: pair[1], reverse=True)
    base_net = _economics(**base)["net_profit"]

    # Feed effective ratios into the suggestion logic.
    analysis_view = dict(analysis_results)
    econ = _economics(**base)
    analysis_view.setdefault("monthly_revenue", econ["monthly_revenue"])
    analysis_view.setdefault("gross_profit_margin", econ["gross_profit_margin"])
    analysis_view.setdefault("break_even_daily_orders", econ["break_even_daily_orders"])
    analysis_view.setdefault("predicted_daily_orders", daily_orders)
    analysis_view["commission_rate_effective"] = project.commission_rate
    analysis_view["platform_fee_rate_effective"] = econ["platform_fee_rate_effective"]

    return {
        "suggestions": _suggestions(project, analysis_view, ranking),
        "sensitivity_analysis": [(name, float(value)) for name, value in ranking],
        "base_net_profit": float(base_net),
    }
