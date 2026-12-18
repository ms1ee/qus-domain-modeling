"""Project data model, input validation rules and industry benchmarks."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

CORE_FIELDS = (
    "name", "city", "area", "business_circle_type", "longitude", "latitude", "categories",
    "avg_item_price", "daily_customers", "conversion_rate", "ingredient_cost_ratio",
    "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost", "monthly_marketing_cost",
    "commission_rate", "platform_fee_rate", "initial_investment",
)

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")

NUMERIC_FIELDS = (
    "longitude", "latitude", "avg_item_price", "daily_customers", "conversion_rate",
    "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost",
    "monthly_marketing_cost", "commission_rate", "platform_fee_rate", "initial_investment",
)

# Typical values used when a field is missing (e.g. in CSV import).
DEFAULT_VALUES: Dict[str, float] = {
    "longitude": 116.40,
    "latitude": 39.90,
    "avg_item_price": 35.0,
    "daily_customers": 800.0,
    "conversion_rate": 0.12,
    "ingredient_cost_ratio": 0.30,
    "packaging_cost_ratio": 0.05,
    "monthly_rent": 30000.0,
    "monthly_labor_cost": 60000.0,
    "monthly_marketing_cost": 5000.0,
    "commission_rate": 0.18,
    "platform_fee_rate": 0.06,
    "initial_investment": 800000.0,
}


@dataclass(frozen=True)
class ValidationRule:
    """Allowed numeric range for an input field."""

    field_name: str
    min_value: float
    max_value: float
    logical_consistency_prompt: str = ""


VALIDATION_RULES = (
    ValidationRule("longitude", -180.0, 180.0),
    ValidationRule("latitude", -90.0, 90.0),
    ValidationRule("avg_item_price", 1.0, 500.0,
                   "check that the average item price covers variable costs"),
    ValidationRule("daily_customers", 0.0, 100000.0),
    ValidationRule("conversion_rate", 0.0, 1.0,
                   "typical order conversion is 5%-25%"),
    ValidationRule("ingredient_cost_ratio", 0.0, 1.0),
    ValidationRule("packaging_cost_ratio", 0.0, 0.5),
    ValidationRule("monthly_rent", 0.0, 1000000.0),
    ValidationRule("monthly_labor_cost", 0.0, 10000000.0),
    ValidationRule("monthly_marketing_cost", 0.0, 1000000.0),
    ValidationRule("commission_rate", 0.0, 0.5),
    ValidationRule("platform_fee_rate", 0.0, 0.3),
    ValidationRule("initial_investment", 0.0, 100000000.0),
    ValidationRule("platform_subsidy_rate", 0.0, 0.5,
                   "subsidies above 20% usually erode margin"),
    ValidationRule("price_elasticity", 0.0, 5.0),
    ValidationRule("category_influence_factor", 0.1, 3.0),
)

RULE_BY_FIELD = {rule.field_name: rule for rule in VALIDATION_RULES}


@dataclass(frozen=True)
class Benchmark:
    """Industry benchmark range for a critical metric."""

    metric_name: str
    low: float
    high: float
    source: str


BENCHMARKS = (
    Benchmark("ingredient_cost_ratio", 0.25, 0.35, "Chain QSR industry typical range"),
    Benchmark("packaging_cost_ratio", 0.03, 0.08, "Takeaway packaging typical range"),
    Benchmark("commission_rate", 0.15, 0.25, "Delivery platform commission typical range"),
    Benchmark("conversion_rate", 0.05, 0.25, "Order conversion typical range"),
    Benchmark("rent_ratio", 0.05, 0.12, "Rent as share of revenue (QSR benchmark)"),
    Benchmark("labor_ratio", 0.20, 0.35, "Labor as share of revenue (QSR benchmark)"),
)

_INVALID_NAME_CHARS = re.compile(r'[\\/:*?"<>|]')


def is_valid_project_name(name: str) -> bool:
    """Return True if the name can safely be used as a file name."""
    text = (name or "").strip()
    return bool(text) and not _INVALID_NAME_CHARS.search(text) and ".." not in text


def _parse_ratio(text: str) -> float:
    text = text.strip()
    if text.endswith("%"):
        return float(text[:-1]) / 100.0
    return float(text)


def parse_category_string(text: str) -> Dict[str, float]:
    """Parse 'Rice:0.5,Noodles:0.3,Drinks:20%' into a dict of name -> ratio."""
    result: Dict[str, float] = {}
    for chunk in re.split(r"[,;|]", text or ""):
        chunk = chunk.strip()
        if not chunk:
            continue
        parts = re.split(r"[:=]", chunk)
        if len(parts) != 2:
            raise ValueError(f"invalid category entry '{chunk}', expected name:ratio")
        name = parts[0].strip()
        if not name:
            raise ValueError(f"category name missing in '{chunk}'")
        try:
            result[name] = _parse_ratio(parts[1])
        except ValueError as exc:
            raise ValueError(f"invalid ratio in category entry '{chunk}'") from exc
    if not result:
        raise ValueError("no categories were given")
    return result


class Project:
    """A store project: location, category mix, cost parameters and forecasting settings."""

    def __init__(self, name, city, area, business_circle_type, longitude, latitude, categories,
                 avg_item_price, daily_customers, conversion_rate, ingredient_cost_ratio,
                 packaging_cost_ratio, monthly_rent, monthly_labor_cost, monthly_marketing_cost,
                 commission_rate, platform_fee_rate, initial_investment):
        self.project_id = uuid.uuid4().hex
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories = {str(k): float(v) for k, v in dict(categories).items()}
        self.avg_item_price = float(avg_item_price)
        self.daily_customers = float(daily_customers)
        self.conversion_rate = float(conversion_rate)
        self.ingredient_cost_ratio = float(ingredient_cost_ratio)
        self.packaging_cost_ratio = float(packaging_cost_ratio)
        self.monthly_rent = float(monthly_rent)
        self.monthly_labor_cost = float(monthly_labor_cost)
        self.monthly_marketing_cost = float(monthly_marketing_cost)
        self.commission_rate = float(commission_rate)
        self.platform_fee_rate = float(platform_fee_rate)
        self.initial_investment = float(initial_investment)
        # Forecasting parameters adjustable by the user.
        self.platform_subsidy_rate = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor = DEFAULT_CATEGORY_INFLUENCE_FACTOR
        self.created_at = datetime.now()
        self.saved_at = None
        self.file_path = None

    def to_dict(self) -> dict:
        data = {"project_id": self.project_id}
        for field in CORE_FIELDS:
            data[field] = getattr(self, field)
        data.update({
            "platform_subsidy_rate": self.platform_subsidy_rate,
            "price_elasticity": self.price_elasticity,
            "category_influence_factor": self.category_influence_factor,
            "created_at": self.created_at.isoformat(),
            "saved_at": self.saved_at.isoformat() if self.saved_at else None,
            "file_path": self.file_path,
        })
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        missing = [f for f in CORE_FIELDS if f not in data]
        if missing:
            raise ValueError(f"project data missing fields: {', '.join(missing)}")
        project = cls(**{f: data[f] for f in CORE_FIELDS})
        if data.get("project_id"):
            project.project_id = str(data["project_id"])
        project.platform_subsidy_rate = float(
            data.get("platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE))
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        project.category_influence_factor = float(
            data.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR))
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(data["created_at"])
        if data.get("saved_at"):
            project.saved_at = datetime.fromisoformat(data["saved_at"])
        project.file_path = data.get("file_path")
        return project


def validate_project(project: Project) -> List[str]:
    """Range checks and logical consistency checks.

    Returns a list of messages; messages starting with 'ERROR' are range or
    hard logic violations, 'WARN' messages are consistency prompts.
    """
    issues: List[str] = []
    if not is_valid_project_name(project.name):
        issues.append("ERROR: project name is empty or contains illegal characters")
    if not project.city:
        issues.append("WARN: city is empty")
    if not project.area:
        issues.append("WARN: region (area) is empty")

    for rule in VALIDATION_RULES:
        value = float(getattr(project, rule.field_name))
        if value < rule.min_value or value > rule.max_value:
            msg = (f"ERROR: {rule.field_name}={value:g} is outside the allowed range "
                   f"[{rule.min_value:g}, {rule.max_value:g}]")
            if rule.logical_consistency_prompt:
                msg += f" (hint: {rule.logical_consistency_prompt})"
            issues.append(msg)

    if not project.categories:
        issues.append("WARN: no category composition given")
    else:
        if any(v < 0 for v in project.categories.values()):
            issues.append("ERROR: category proportions must not be negative")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            issues.append(f"WARN: category proportions sum to {total:.2f}; they should total 1.00")

    cost_share = (project.ingredient_cost_ratio + project.packaging_cost_ratio
                  + project.commission_rate + project.platform_fee_rate)
    if cost_share >= 1.0:
        issues.append(f"ERROR: variable cost ratios total {cost_share:.2f}, leaving no contribution margin")
    elif cost_share >= 0.85:
        issues.append(f"WARN: variable cost ratios total {cost_share:.2f}; contribution margin is below 15%")
    if project.conversion_rate > 0.40:
        issues.append("WARN: order conversion rate above 40% is unusually high")
    if project.monthly_labor_cost > 0 and project.monthly_rent > 0 and project.initial_investment == 0:
        issues.append("WARN: initial investment is zero although the store has fixed operating costs")
    return issues


def check_benchmarks(project: Project, monthly_revenue: float) -> List[str]:
    """Compare critical metrics with industry benchmark ranges."""
    if monthly_revenue <= 0:
        return ["Benchmark check skipped: estimated monthly revenue is zero."]
    metrics = {
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "conversion_rate": project.conversion_rate,
        "rent_ratio": project.monthly_rent / monthly_revenue,
        "labor_ratio": project.monthly_labor_cost / monthly_revenue,
    }
    lines = []
    for bench in BENCHMARKS:
        value = metrics[bench.metric_name]
        if value < bench.low:
            status = "below"
        elif value > bench.high:
            status = "above"
        else:
            status = "within"
        lines.append(f"{bench.metric_name}: {value:.2%} ({status} benchmark "
                     f"{bench.low:.0%}-{bench.high:.0%}; source: {bench.source})")
    return lines
