"""Domain models, industry benchmarks and validation rules for store planning projects."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from typing import Any

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
EQUIPMENT_DEPRECIATION_MONTHS = 60
OPERATING_DAYS_PER_MONTH = 30
NOT_PAID_BACK = -1.0


@dataclass
class Benchmark:
    """Industry-standard reference value for a critical metric."""

    metric_name: str
    value: float
    source: str


BENCHMARKS: dict[str, Benchmark] = {
    "ingredient_cost_ratio": Benchmark(
        "ingredient_cost_ratio", 0.32, "Chain restaurant industry average (30%-35% of revenue)"),
    "packaging_cost_ratio": Benchmark(
        "packaging_cost_ratio", 0.04, "Chain restaurant industry average (3%-5% of revenue)"),
    "commission_rate": Benchmark(
        "commission_rate", 0.18, "Typical delivery platform commission (15%-20%)"),
    "platform_fee_rate": Benchmark(
        "platform_fee_rate", 0.03, "Typical payment and platform service fee (2%-4%)"),
    "conversion_rate": Benchmark(
        "conversion_rate", 0.25, "Typical store order conversion rate (20%-30%)"),
    "rent_share": Benchmark(
        "rent_share", 0.15, "Upper limit of rent share of revenue (10%-15%)"),
    "labor_share": Benchmark(
        "labor_share", 0.25, "Core labor share of revenue (20%-25%)"),
    "marketing_share": Benchmark(
        "marketing_share", 0.08, "Marketing share of revenue (5%-8%)"),
    "gross_profit_margin": Benchmark(
        "gross_profit_margin", 0.60, "Gross profit margin after ingredients and packaging (60%-70%)"),
    "payback_period_months": Benchmark(
        "payback_period_months", 24.0, "Target store investment payback period (18-24 months)"),
}


@dataclass
class ValidationRule:
    """Range check for a single project attribute, optionally linked to a benchmark."""

    attribute_name: str
    min_value: float
    max_value: float
    message: str
    benchmark: Benchmark | None = None


RULES: list[ValidationRule] = [
    ValidationRule("longitude", -180.0, 180.0, "Longitude must be within [-180, 180]"),
    ValidationRule("latitude", -90.0, 90.0, "Latitude must be within [-90, 90]"),
    ValidationRule("avg_item_price", 1.0, 2000.0, "Average item price must be within [1, 2000]"),
    ValidationRule("daily_customers", 0.0, 100000.0,
                   "Daily passing customers must be within [0, 100000]"),
    ValidationRule("conversion_rate", 0.0, 1.0,
                   "Order conversion rate must be within [0, 1]", BENCHMARKS["conversion_rate"]),
    ValidationRule("ingredient_cost_ratio", 0.0, 1.0,
                   "Ingredient cost ratio must be within [0, 1]", BENCHMARKS["ingredient_cost_ratio"]),
    ValidationRule("packaging_cost_ratio", 0.0, 0.3,
                   "Packaging cost ratio must be within [0, 0.3]", BENCHMARKS["packaging_cost_ratio"]),
    ValidationRule("monthly_rent", 0.0, 5000000.0, "Monthly rent must be within [0, 5000000]"),
    ValidationRule("monthly_labor_cost", 0.0, 5000000.0,
                   "Monthly labor cost must be within [0, 5000000]"),
    ValidationRule("monthly_marketing_cost", 0.0, 2000000.0,
                   "Monthly marketing cost must be within [0, 2000000]"),
    ValidationRule("commission_rate", 0.0, 0.5,
                   "Commission rate must be within [0, 0.5]", BENCHMARKS["commission_rate"]),
    ValidationRule("platform_fee_rate", 0.0, 0.5,
                   "Platform fee rate must be within [0, 0.5]", BENCHMARKS["platform_fee_rate"]),
    ValidationRule("initial_investment", 0.0, 50000000.0,
                   "Initial investment must be within [0, 50000000]"),
    ValidationRule("subsidy_rate", 0.0, 0.5, "Platform subsidy rate must be within [0, 0.5]"),
    ValidationRule("price_elasticity", 0.0, 5.0, "Price elasticity must be within [0, 5]"),
    ValidationRule("category_influence", 0.0, 3.0, "Category influence factor must be within [0, 3]"),
]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


@dataclass
class TieredCostRule:
    """A tiered cost rule, e.g. an ingredient discount for bulk purchasing above a revenue threshold."""

    threshold: float
    discount_rate: float
    description: str = ""


def default_ingredient_tiers() -> list[TieredCostRule]:
    return [
        TieredCostRule(50000.0, 0.03, "Bulk ingredient purchase tier 1 (monthly revenue >= 50,000)"),
        TieredCostRule(100000.0, 0.05, "Bulk ingredient purchase tier 2 (monthly revenue >= 100,000)"),
    ]


@dataclass
class Project:
    """A store business planning project with all input parameters."""

    name: str
    city: str = ""
    area: str = ""
    business_circle_type: str = ""
    longitude: float = 0.0
    latitude: float = 0.0
    categories: dict[str, float] = field(default_factory=dict)
    avg_item_price: float = 30.0
    daily_customers: float = 1500.0
    conversion_rate: float = 0.25
    ingredient_cost_ratio: float = 0.32
    packaging_cost_ratio: float = 0.04
    monthly_rent: float = 30000.0
    monthly_labor_cost: float = 60000.0
    monthly_marketing_cost: float = 5000.0
    commission_rate: float = 0.18
    platform_fee_rate: float = 0.03
    initial_investment: float = 800000.0
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE
    ingredient_tiers: list[TieredCostRule] = field(default_factory=default_ingredient_tiers)
    project_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    created_at: str = field(default_factory=_now)
    updated_at: str = field(default_factory=_now)

    def touch(self) -> None:
        """Update the modification timestamp."""
        self.updated_at = _now()

    def to_dict(self) -> dict[str, Any]:
        """Serialize the project into a JSON-compatible dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Create a project from a dictionary, ignoring unknown keys."""
        valid = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in valid}
        if "categories" in kwargs:
            kwargs["categories"] = {str(k): float(v) for k, v in (kwargs["categories"] or {}).items()}
        if "ingredient_tiers" in kwargs:
            kwargs["ingredient_tiers"] = [
                item if isinstance(item, TieredCostRule) else TieredCostRule(**item)
                for item in (kwargs["ingredient_tiers"] or [])
            ]
        return cls(**kwargs)

    def validate(self) -> tuple[list[str], list[str]]:
        """Run range checks, logical consistency checks and benchmark comparisons.

        Returns:
            A tuple (errors, warnings). Errors make the project invalid.
        """
        errors: list[str] = []
        warnings: list[str] = []

        if not str(self.name).strip():
            errors.append("Project name must not be empty.")

        for rule in RULES:
            value = float(getattr(self, rule.attribute_name))
            if not rule.min_value <= value <= rule.max_value:
                errors.append(f"{rule.attribute_name} = {value:g}: {rule.message}.")

        if not self.categories:
            warnings.append("No category composition supplied; the default category match score is used.")
        else:
            for category, ratio in self.categories.items():
                if not 0.0 <= float(ratio) <= 1.0:
                    errors.append(f"Category '{category}' proportion {ratio:g} must be within [0, 1].")
            total = sum(float(v) for v in self.categories.values())
            if abs(total - 1.0) > 0.01:
                warnings.append(f"Category proportions sum to {total:.2%}, expected 100%.")

        variable_ratio = (self.ingredient_cost_ratio + self.packaging_cost_ratio
                          + self.commission_rate + self.platform_fee_rate)
        if variable_ratio >= 0.9:
            warnings.append(f"Variable cost ratios total {variable_ratio:.1%} of revenue, leaving very little margin.")
        if self.subsidy_rate > 0.10:
            warnings.append(f"Platform subsidy rate {self.subsidy_rate:.1%} is above 10%; subsidies may be unsustainable.")
        if self.monthly_rent > 0 and self.daily_customers == 0:
            warnings.append("Monthly rent is set but daily passing customers is zero.")
        if not str(self.city).strip():
            warnings.append("City is empty.")

        for rule in RULES:
            if rule.benchmark is None or rule.attribute_name == "conversion_rate":
                continue
            value = float(getattr(self, rule.attribute_name))
            if value > rule.benchmark.value * 1.5:
                warnings.append(
                    f"{rule.attribute_name} {value:.1%} is well above the benchmark "
                    f"{rule.benchmark.value:.1%} ({rule.benchmark.source}).")
        conversion_bench = BENCHMARKS["conversion_rate"].value
        if 0 < self.conversion_rate < conversion_bench * 0.5:
            warnings.append(
                f"Order conversion rate {self.conversion_rate:.1%} is far below the benchmark "
                f"{conversion_bench:.1%}.")
        return errors, warnings
