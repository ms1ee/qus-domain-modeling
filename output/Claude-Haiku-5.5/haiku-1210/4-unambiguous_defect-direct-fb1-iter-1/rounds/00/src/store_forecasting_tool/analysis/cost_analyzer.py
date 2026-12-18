"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

from ..core.project_models import Project, normalize_categories

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NEVER_VALUE = 9999.0
NEVER_PAYS_BACK_MONTHS = NEVER_VALUE
BULK_INGREDIENT_THRESHOLD = 300        # orders/day to unlock ingredient bulk discount
BULK_INGREDIENT_DISCOUNT = 0.05        # relative discount on ingredient cost ratio
DELIVERY_SUBSIDY_THRESHOLD = 500       # orders/day to unlock delivery commission subsidy
DELIVERY_SUBSIDY_CUT = 0.02            # commission rate reduction (absolute)
SENSITIVITY_STEP = 0.10
MAX_SUGGESTIONS = 5

BENCHMARKS = {
    "ingredient_ratio": 0.35,
    "labor_ratio": 0.25,
    "rent_ratio": 0.12,
    "marketing_ratio": 0.08,
    "platform_ratio": 0.25,
    "payback_months": 18.0,
    "break_even_margin": 1.20,
}


def _safe_ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator > 0 else 0.0


def _economics(
    *,
    orders: float,
    price: float,
    ingredient_ratio: float,
    packaging_ratio: float,
    commission_rate: float,
    platform_fee_rate: float,
    rent: float,
    labor: float,
    marketing: float,
    investment: float,
) -> dict:
    """Core monthly economics model shared by the analysis and sensitivity routines."""
    orders = max(0.0, float(orders))
    price = max(0.0, float(price))

    tier_ingredient = ingredient_ratio
    if orders >= BULK_INGREDIENT_THRESHOLD:
        tier_ingredient = ingredient_ratio * (1.0 - BULK_INGREDIENT_DISCOUNT)
    tier_commission = commission_rate
    if orders >= DELIVERY_SUBSIDY_THRESHOLD:
        tier_commission = max(0.0, commission_rate - DELIVERY_SUBSIDY_CUT)

    unit_costs = {
        "ingredient": price * tier_ingredient,
        "packaging": price * packaging_ratio,
        "commission": price * tier_commission,
        "platform_fee": price * platform_fee_rate,
    }
    variable_per_order = sum(unit_costs.values())
    unit_contribution = price - variable_per_order

    monthly_orders = orders * DAYS_PER_MONTH
    revenue = price * monthly_orders
    variable_monthly = {k: v * monthly_orders for k, v in unit_costs.items()}
    depreciation = investment / DEPRECIATION_MONTHS
    fixed_monthly = {
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "depreciation": depreciation,
    }
    fixed_total = sum(fixed_monthly.values())
    variable_total = sum(variable_monthly.values())

    gross_profit = revenue - variable_monthly["ingredient"] - variable_monthly["packaging"]
    gross_margin = _safe_ratio(gross_profit, revenue)
    net_profit = revenue - variable_total - fixed_total

    if investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = min(investment / net_profit, NEVER_VALUE)
    else:
        payback = NEVER_VALUE

    if unit_contribution > 0:
        break_even = min(fixed_total / (unit_contribution * DAYS_PER_MONTH), NEVER_VALUE)
    else:
        break_even = NEVER_VALUE

    return {
        "revenue": revenue,
        "gross_profit": gross_profit,
        "gross_margin": gross_margin,
        "net_profit": net_profit,
        "payback": payback,
        "unit_contribution": unit_contribution,
        "variable_per_order": variable_per_order,
        "unit_costs": unit_costs,
        "variable_monthly": variable_monthly,
        "variable_total": variable_total,
        "fixed_monthly": fixed_monthly,
        "fixed_total": fixed_total,
        "break_even": break_even,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute cost structure, profitability KPIs and break-even metrics.

    No returned value is None; a store that never pays back reports
    payback_period_months = 9999.0.
    """
    orders = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results.get("customer_unit_price", project.avg_item_price))

    econ = _economics(
        orders=orders,
        price=price,
        ingredient_ratio=project.ingredient_cost_ratio,
        packaging_ratio=project.packaging_cost_ratio,
        commission_rate=project.commission_rate,
        platform_fee_rate=project.platform_fee_rate,
        rent=project.monthly_rent,
        labor=project.monthly_labor_cost,
        marketing=project.monthly_marketing_cost,
        investment=project.initial_investment,
    )

    revenue = econ["revenue"]
    fixed = econ["fixed_monthly"]
    variable = econ["variable_monthly"]

    category_contribution = {}
    for name, share in normalize_categories(project.categories).items():
        cat_orders = orders * share
        category_contribution[name] = {
            "share": share,
            "orders_per_day": cat_orders,
            "unit_contribution": econ["unit_contribution"],
            "monthly_contribution": econ["unit_contribution"] * cat_orders * DAYS_PER_MONTH,
        }

    contribution_margin_ratio = _safe_ratio(econ["unit_contribution"], price)

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "gross_profit_margin": float(econ["gross_margin"]),
        "net_profit": float(econ["net_profit"]),
        "payback_period_months": float(econ["payback"]),
        "monthly_revenue": float(revenue),
        "monthly_gross_profit": float(econ["gross_profit"]),
        "monthly_variable_cost": float(econ["variable_total"]),
        "monthly_fixed_cost": float(econ["fixed_total"]),
        "variable_cost_per_order": float(econ["variable_per_order"]),
        "unit_contribution": float(econ["unit_contribution"]),
        "contribution_margin_ratio": float(contribution_margin_ratio),
        "break_even_daily_orders": float(econ["break_even"]),
        "ingredient_ratio": _safe_ratio(variable["ingredient"], revenue),
        "packaging_ratio": _safe_ratio(variable["packaging"], revenue),
        "commission_platform_ratio": _safe_ratio(variable["commission"] + variable["platform_fee"], revenue),
        "labor_ratio": _safe_ratio(fixed["labor"], revenue),
        "rent_ratio": _safe_ratio(fixed["rent"], revenue),
        "marketing_ratio": _safe_ratio(fixed["marketing"], revenue),
        "depreciation_monthly": float(fixed["depreciation"]),
        "cost_breakdown": {
            "fixed": {
                "rent": float(fixed["rent"]),
                "labor": float(fixed["labor"]),
                "marketing": float(fixed["marketing"]),
                "depreciation": float(fixed["depreciation"]),
            },
            "variable": {
                "ingredient": float(variable["ingredient"]),
                "packaging": float(variable["packaging"]),
                "commission": float(variable["commission"]),
                "platform_fee": float(variable["platform_fee"]),
            },
        },
        "category_contribution": category_contribution,
    }


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their effect on monthly net profit and suggest improvements.

    Returns:
        suggestions: list of actionable strings (number adapts to the findings)
        sensitivity_analysis: list of (factor name, change in monthly net profit
            caused by a +10% change in that factor), sorted by absolute impact.
    """
    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])

    base_params = {
        "orders": orders,
        "price": price,
        "ingredient_ratio": project.ingredient_cost_ratio,
        "packaging_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": project.platform_fee_rate,
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "investment": project.initial_investment,
    }
    factor_keys = {
        "avg_item_price": "price",
        "daily_orders": "orders",
        "ingredient_cost_ratio": "ingredient_ratio",
        "packaging_cost_ratio": "packaging_ratio",
        "commission_rate": "commission_rate",
        "platform_fee_rate": "platform_fee_rate",
        "monthly_rent": "rent",
        "monthly_labor_cost": "labor",
        "monthly_marketing_cost": "marketing",
    }

    base_net = _economics(**base_params)["net_profit"]
    sensitivity: list[tuple[str, float]] = []
    for label, key in factor_keys.items():
        params = dict(base_params)
        params[key] = base_params[key] * (1.0 + SENSITIVITY_STEP)
        up_net = _economics(**params)["net_profit"]
        sensitivity.append((label, float(up_net - base_net)))
    sensitivity.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions = _build_suggestions(project, analysis_results)
    return {"suggestions": suggestions, "sensitivity_analysis": sensitivity}


def _build_suggestions(project: Project, analysis_results: dict) -> list[str]:
    """Rank improvement areas by relative severity versus benchmarks."""
    candidates: list[tuple[float, str]] = []

    def check(value: float, benchmark: float, text: str) -> None:
        if value > benchmark:
            severity = (value - benchmark) / benchmark if benchmark > 0 else value
            candidates.append((severity, text.format(value=value * 100, bench=benchmark * 100)))

    check(
        analysis_results["ingredient_ratio"],
        BENCHMARKS["ingredient_ratio"],
        "Ingredient cost is {value:.1f}% of revenue (benchmark <= {bench:.0f}%): negotiate bulk "
        "purchasing, tighten portion control and review the menu price structure.",
    )
    check(
        analysis_results["labor_ratio"],
        BENCHMARKS["labor_ratio"],
        "Labor cost is {value:.1f}% of revenue (benchmark <= {bench:.0f}%): optimise shift "
        "scheduling around the peak-hour fluctuation curve and cross-train staff.",
    )
    check(
        analysis_results["rent_ratio"],
        BENCHMARKS["rent_ratio"],
        "Rent is {value:.1f}% of revenue (benchmark <= {bench:.0f}%): renegotiate the lease or "
        "evaluate a location with higher exposure.",
    )
    check(
        analysis_results["marketing_ratio"],
        BENCHMARKS["marketing_ratio"],
        "Marketing spend is {value:.1f}% of revenue (benchmark <= {bench:.0f}%): shift spend "
        "to high-conversion channels and measure campaign ROI.",
    )
    platform_ratio = analysis_results["commission_platform_ratio"]
    check(
        platform_ratio,
        BENCHMARKS["platform_ratio"],
        "Commission and platform fees are {value:.1f}% of revenue (benchmark <= {bench:.0f}%): "
        "reduce subsidy dependence and push private-domain ordering.",
    )

    payback = analysis_results["payback_period_months"]
    if payback >= NEVER_PAYS_BACK_MONTHS:
        candidates.append((5.0, "The store does not pay back under current assumptions: "
                               "revisit price, volume and cost structure before committing investment."))
    elif payback > BENCHMARKS["payback_months"]:
        severity = (payback - BENCHMARKS["payback_months"]) / BENCHMARKS["payback_months"]
        candidates.append((severity, f"Payback period is {payback:.1f} months (target <= "
                                     f"{BENCHMARKS['payback_months']:.0f}): reduce initial investment "
                                     "or raise daily order volume."))

    break_even = analysis_results["break_even_daily_orders"]
    orders = analysis_results["predicted_daily_orders"]
    if break_even < NEVER_PAYS_BACK_MONTHS:
        margin_target = break_even * BENCHMARKS["break_even_margin"]
        if orders < margin_target:
            severity = (margin_target - orders) / max(break_even, 1e-9)
            candidates.append((severity, f"Forecast orders ({orders:.0f}/day) are close to the break-even "
                                         f"point ({break_even:.0f}/day): grow exposure and in-store "
                                         "conversion through promotions and category optimisation."))
    else:
        candidates.append((5.0, "Contribution per order is not positive: adjust pricing or reduce "
                               "variable cost ratios."))

    if project.conversion_rate < 0.05:
        candidates.append((0.5, f"In-store conversion rate is {project.conversion_rate * 100:.1f}%: "
                                "improve signage, menu layout and combo offers to lift conversion."))

    candidates.sort(key=lambda item: item[0], reverse=True)
    suggestions = [text for _, text in candidates[:MAX_SUGGESTIONS]]
    if not suggestions:
        suggestions.append("All monitored metrics are within industry benchmarks; consider expansion "
                           "or a premium product mix to increase profit further.")
    return suggestions
