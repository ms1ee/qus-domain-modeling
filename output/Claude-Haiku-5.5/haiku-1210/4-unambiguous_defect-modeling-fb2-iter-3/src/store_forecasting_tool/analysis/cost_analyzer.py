"""Cost structure, profit, break-even and sensitivity analysis."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

from ..core.benchmarks import BENCHMARKS
from ..core.project_models import Project
from .prediction_engine import category_match_score, customer_unit_price

DAYS_PER_MONTH = 30.0
DEPRECIATION_MONTHS = 36.0
MAX_PAYBACK_MONTHS = 999.0
MAX_BREAK_EVEN_DAILY_ORDERS = 1e9
SENSITIVITY_STEP = 0.10
MAX_SUGGESTIONS = 5
# (monthly revenue threshold, discount rate applied to ingredient cost)
INGREDIENT_BULK_TIERS: Tuple[Tuple[float, float], ...] = (
    (0.0, 0.0),
    (80000.0, 0.03),
    (150000.0, 0.06),
)
SENSITIVITY_FACTORS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("Daily order volume", ("daily_orders",)),
    ("Customer unit price", ("unit_price",)),
    ("Ingredient cost ratio", ("ingredient_ratio",)),
    ("Packaging cost ratio", ("packaging_ratio",)),
    ("Commission rate", ("commission_rate",)),
    ("Platform fee rate", ("platform_fee_rate",)),
    ("Monthly rent", ("rent",)),
    ("Monthly labor cost", ("labor",)),
    ("Monthly marketing cost", ("marketing",)),
)


def _ingredient_discount(monthly_revenue: float) -> float:
    discount = 0.0
    for threshold, rate in INGREDIENT_BULK_TIERS:
        if monthly_revenue >= threshold:
            discount = rate
    return discount


def _build_model(project: Project, daily_orders: float) -> Dict[str, float]:
    return {
        "daily_orders": float(daily_orders),
        "unit_price": customer_unit_price(project),
        "menu_price": float(project.avg_item_price),
        "ingredient_ratio": float(project.ingredient_cost_ratio),
        "packaging_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "rent": float(project.monthly_rent),
        "labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "depreciation": float(project.initial_investment) / DEPRECIATION_MONTHS,
        "initial_investment": float(project.initial_investment),
    }


def _financials(params: Dict[str, float]) -> Dict[str, float]:
    monthly_orders = params["daily_orders"] * DAYS_PER_MONTH
    revenue = monthly_orders * params["unit_price"]
    discount = _ingredient_discount(revenue)
    ingredient_gross = monthly_orders * params["menu_price"] * params["ingredient_ratio"]
    ingredient = ingredient_gross * (1.0 - discount)
    packaging = monthly_orders * params["menu_price"] * params["packaging_ratio"]
    commission = revenue * params["commission_rate"]
    platform_fee = revenue * params["platform_fee_rate"]
    variable = ingredient + packaging + commission + platform_fee
    fixed = params["rent"] + params["labor"] + params["marketing"] + params["depreciation"]
    gross_profit = revenue - ingredient - packaging
    net_profit = revenue - variable - fixed
    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "ingredient_cost": ingredient,
        "packaging_cost": packaging,
        "commission_cost": commission,
        "platform_fee_cost": platform_fee,
        "variable_cost": variable,
        "fixed_cost": fixed,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_profit / revenue if revenue > 0 else 0.0,
        "net_profit": net_profit,
        "ingredient_discount": discount,
    }


def _net_profit_at(params: Dict[str, float], daily_orders: float) -> float:
    trial = dict(params)
    trial["daily_orders"] = daily_orders
    return _financials(trial)["net_profit"]


def _break_even_daily_orders(params: Dict[str, float]) -> float:
    if _net_profit_at(params, 0.0) >= 0:
        return 0.0
    high = 1.0
    while _net_profit_at(params, high) < 0:
        high *= 2.0
        if high > MAX_BREAK_EVEN_DAILY_ORDERS:
            return MAX_BREAK_EVEN_DAILY_ORDERS
    low = 0.0
    for _ in range(100):
        mid = (low + high) / 2.0
        if _net_profit_at(params, mid) < 0:
            low = mid
        else:
            high = mid
    return high


def _payback_months(investment: float, cash_monthly_profit: float) -> float:
    if investment <= 0:
        return 0.0
    if cash_monthly_profit <= 0:
        return MAX_PAYBACK_MONTHS
    return min(investment / cash_monthly_profit, MAX_PAYBACK_MONTHS)


def _category_contribution(project: Project, unit_contribution: float) -> Dict[str, float]:
    total = sum(project.categories.values())
    if total <= 0:
        return {}
    return {name: unit_contribution * ratio / total for name, ratio in project.categories.items()}


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute cost structure, profitability, payback and break-even figures."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    params = _build_model(project, daily_orders)
    fin = _financials(params)

    unit_price = params["unit_price"]
    per_order_fin = _financials({**params, "daily_orders": 1.0})
    unit_variable = per_order_fin["variable_cost"] / DAYS_PER_MONTH
    unit_contribution = unit_price - unit_variable
    contribution_ratio = unit_contribution / unit_price if unit_price > 0 else 0.0

    break_even = _break_even_daily_orders(params)
    if daily_orders > 0 and break_even < MAX_BREAK_EVEN_DAILY_ORDERS:
        safety_margin = (daily_orders - break_even) / daily_orders
    else:
        safety_margin = 0.0

    cash_profit = fin["net_profit"] + params["depreciation"]
    payback = _payback_months(params["initial_investment"], cash_profit)
    if params["initial_investment"] <= 0:
        payback_status = "No initial investment recorded; payback is immediate."
    elif payback >= MAX_PAYBACK_MONTHS:
        payback_status = "Store never pays back under current assumptions."
    else:
        payback_status = f"Initial investment is recovered in about {payback:.1f} months."

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": float(project.avg_item_price),
        "customer_unit_price": unit_price,
        "monthly_revenue": fin["monthly_revenue"],
        "monthly_variable_cost": fin["variable_cost"],
        "monthly_fixed_cost": fin["fixed_cost"],
        "total_fixed_cost": fin["fixed_cost"],
        "ingredient_cost": fin["ingredient_cost"],
        "packaging_cost": fin["packaging_cost"],
        "commission_cost": fin["commission_cost"],
        "platform_fee_cost": fin["platform_fee_cost"],
        "depreciation_monthly": params["depreciation"],
        "ingredient_discount_rate": fin["ingredient_discount"],
        "gross_profit_margin": fin["gross_profit_margin"],
        "gross_profit": fin["gross_profit"],
        "net_profit": fin["net_profit"],
        "payback_period_months": payback,
        "payback_status": payback_status,
        "unit_contribution": unit_contribution,
        "contribution_margin_ratio": contribution_ratio,
        "category_contribution": _category_contribution(project, unit_contribution),
        "break_even_daily_orders": break_even,
        "safety_margin_ratio": safety_margin,
    }


def build_break_even_curve(project: Project, analysis_results: Dict[str, Any],
                           points: int = 60) -> Dict[str, Any]:
    """Revenue and total cost (monthly) against daily order volume."""
    daily_orders = float(analysis_results["predicted_daily_orders"])
    params = _build_model(project, daily_orders)
    break_even = _break_even_daily_orders(params)
    if break_even < MAX_BREAK_EVEN_DAILY_ORDERS:
        x_max = max(daily_orders * 2.0, break_even * 1.5, 1.0)
    else:
        x_max = max(daily_orders * 2.0, 1.0)

    xs: List[float] = []
    revenues: List[float] = []
    costs: List[float] = []
    for index in range(points):
        x = x_max * index / (points - 1)
        trial = dict(params)
        trial["daily_orders"] = x
        fin = _financials(trial)
        xs.append(x)
        revenues.append(fin["monthly_revenue"])
        costs.append(fin["variable_cost"] + fin["fixed_cost"])
    return {
        "daily_orders": xs,
        "revenue": revenues,
        "total_cost": costs,
        "break_even_daily_orders": break_even,
    }


def build_break_even_scenarios(project: Project, analysis_results: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Profit and break-even under several operating scenarios."""
    daily_orders = float(analysis_results["predicted_daily_orders"])
    base = _build_model(project, daily_orders)
    definitions: Sequence[Tuple[str, Dict[str, float]]] = (
        ("Base case", {}),
        ("Order volume -20%", {"daily_orders": 0.8}),
        ("Order volume +20%", {"daily_orders": 1.2}),
        ("Unit price -10% (extra subsidy)", {"unit_price": 0.9}),
        ("Ingredient cost +10%", {"ingredient_ratio": 1.1}),
    )
    scenarios: List[Dict[str, Any]] = []
    for name, multipliers in definitions:
        params = dict(base)
        for key, factor in multipliers.items():
            params[key] = params[key] * factor
        fin = _financials(params)
        scenarios.append({
            "name": name,
            "order_volume": params["daily_orders"],
            "profit": fin["net_profit"],
            "break_even_daily_orders": _break_even_daily_orders(params),
        })
    return scenarios


def _perturbed(params: Dict[str, float], keys: Tuple[str, ...], factor: float) -> Dict[str, float]:
    trial = dict(params)
    for key in keys:
        trial[key] = trial[key] * factor
    return trial


def _build_suggestions(project: Project, params: Dict[str, float],
                       fin: Dict[str, float], top_factor: str) -> List[str]:
    revenue = fin["monthly_revenue"]
    if revenue <= 0:
        return ["Monthly revenue is zero; verify daily customers, conversion and subsidy inputs."]

    candidates: List[Tuple[float, str]] = []

    def share_check(share: float, benchmark_key: str, default_limit: float, message: str) -> None:
        limit = BENCHMARKS[benchmark_key].benchmark_value if benchmark_key in BENCHMARKS else default_limit
        if share > limit:
            candidates.append(((share - limit) / limit, message.format(share=share * 100, limit=limit * 100)))

    share_check(fin["ingredient_cost"] / revenue, "ingredient_cost_ratio", 0.32,
                "Reduce ingredient waste or negotiate bulk purchasing; ingredient cost is {share:.1f}% of revenue (benchmark {limit:.1f}%).")
    share_check(params["labor"] / revenue, "labor_cost_ratio", 0.25,
                "Optimize staffing schedules; labor cost is {share:.1f}% of revenue (benchmark {limit:.1f}%).")
    share_check(params["rent"] / revenue, "rent_cost_ratio", 0.10,
                "Renegotiate rent or review location; rent is {share:.1f}% of revenue (benchmark {limit:.1f}%).")
    share_check(params["marketing"] / revenue, "", 0.08,
                "Rebalance marketing spend toward high-conversion channels; marketing is {share:.1f}% of revenue (limit {limit:.1f}%).")
    channel_share = (fin["commission_cost"] + fin["platform_fee_cost"]) / revenue
    share_check(channel_share, "", 0.25,
                "Shift part of the order mix to direct channels; platform commission and fees are {share:.1f}% of revenue (limit {limit:.1f}%).")

    conversion_bench = BENCHMARKS["conversion_rate"].benchmark_value
    if project.conversion_rate < conversion_bench:
        candidates.append(((conversion_bench - project.conversion_rate) / conversion_bench,
                           f"Raise in-store conversion from {project.conversion_rate * 100:.1f}% toward the {conversion_bench * 100:.1f}% benchmark through menu and service improvements."))

    margin_bench = BENCHMARKS["gross_profit_margin"].benchmark_value
    if fin["gross_profit_margin"] < margin_bench:
        candidates.append(((margin_bench - fin["gross_profit_margin"]) / margin_bench,
                           f"Improve gross profit margin ({fin['gross_profit_margin'] * 100:.1f}%) toward the {margin_bench * 100:.0f}% benchmark via pricing and portion control."))

    if fin["net_profit"] <= 0:
        candidates.append((2.0, "Net profit is not positive; reduce fixed costs or increase daily order volume before opening."))

    payback_bench = BENCHMARKS["payback_period_months"].benchmark_value
    cash_profit = fin["net_profit"] + params["depreciation"]
    if params["initial_investment"] > 0:
        payback = _payback_months(params["initial_investment"], cash_profit)
        if payback > payback_bench:
            candidates.append(((payback - payback_bench) / payback_bench,
                               f"Payback of {payback:.1f} months exceeds the {payback_bench:.0f}-month benchmark; reduce initial investment or raise volume."))

    break_even = _break_even_daily_orders(params)
    daily = params["daily_orders"]
    if daily > 0 and break_even < MAX_BREAK_EVEN_DAILY_ORDERS and (daily - break_even) / daily < 0.2:
        candidates.append((0.5, f"Safety margin above break-even is thin; build demand above {break_even:.1f} orders/day."))

    if project.platform_subsidy_rate > 0.10:
        candidates.append((0.4, f"Platform subsidy of {project.platform_subsidy_rate * 100:.0f}% erodes unit price; cap subsidies to protect margins."))

    if category_match_score(project.categories) < 0.5:
        candidates.append((0.3, "Category mix is concentrated; diversify the menu to improve order conversion."))

    candidates.append((0.1, f"Monitor '{top_factor}' closely; it has the largest impact on monthly net profit."))

    if len(candidates) <= 1:
        return ["Current parameters are within benchmark ranges; maintain operations and review monthly."]
    ordered = sorted(candidates, key=lambda item: item[0], reverse=True)
    count = min(len(ordered), MAX_SUGGESTIONS)
    return [message for _, message in ordered[:count]]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank factors by their swing in monthly net profit and generate suggestions."""
    daily_orders = float(analysis_results["predicted_daily_orders"])
    params = _build_model(project, daily_orders)
    fin = _financials(params)

    sensitivity: List[Tuple[str, float]] = []
    for label, keys in SENSITIVITY_FACTORS:
        up = _financials(_perturbed(params, keys, 1.0 + SENSITIVITY_STEP))["net_profit"]
        down = _financials(_perturbed(params, keys, 1.0 - SENSITIVITY_STEP))["net_profit"]
        sensitivity.append((label, float(abs(up - down))))
    sensitivity.sort(key=lambda item: item[1], reverse=True)

    top_factor = sensitivity[0][0] if sensitivity else "Daily order volume"
    suggestions = _build_suggestions(project, params, fin, top_factor)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": sensitivity,
    }
