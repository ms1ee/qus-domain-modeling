"""Business project model with input validation, consistency checks and benchmarks."""

from __future__ import annotations

import re
from typing import Any

# Industry-standard benchmark ranges for critical metrics: (low, high, description)
BENCHMARKS: dict[str, tuple[float, float, str]] = {
    "ingredient_cost_ratio": (0.28, 0.35, "chain restaurant ingredient cost is usually 28%-35% of revenue"),
    "packaging_cost_ratio": (0.02, 0.06, "packaging cost is usually 2%-6% of revenue"),
    "commission_rate": (0.06, 0.18, "platform commission is usually 6%-18% of revenue"),
    "platform_fee_rate": (0.00, 0.06, "payment / service fees are usually 0%-6% of revenue"),
    "conversion_rate": (0.15, 0.40, "in-store conversion is usually 15%-40% of exposed customers"),
}

RATIO_FIELDS = (
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)
TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
MONEY_FIELDS = (
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
)
REQUIRED_FIELDS = (
    "name",
    "city",
    "area",
    "business_circle_type",
    "longitude",
    "latitude",
    "categories",
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
)
OPTIONAL_DEFAULTS: dict[str, Any] = {
    "platform_subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
    "operating_days_per_month": 30,
    "depreciation_months": 36,
}

_INVALID_NAME_CHARS = re.compile(r'[\\/:*?"<>|]')


def parse_number(text: str) -> float:
    """Parse a number from text. Accepts thousands separators and a trailing '%'."""
    cleaned = str(text).strip().replace(",", "")
    if cleaned.endswith("%"):
        return float(cleaned[:-1]) / 100.0
    return float(cleaned)


def parse_category_string(text: str) -> dict[str, float]:
    """Parse 'Name:ratio,Name:ratio' (separators , ; |) into a category dict.

    If the entries sum to a value between 1 and 100 (percent style, e.g. 50,30,20),
    all ratios are divided by 100.
    """
    result: dict[str, float] = {}
    for part in re.split(r"[,;|]", str(text)):
        part = part.strip()
        if not part:
            continue
        pieces = re.split(r"[:=]", part, maxsplit=1)
        if len(pieces) != 2 or not pieces[0].strip():
            raise ValueError(f"invalid category entry '{part}', use name:ratio")
        try:
            value = parse_number(pieces[1])
        except ValueError as exc:
            raise ValueError(f"invalid ratio in category entry '{part}'") from exc
        result[pieces[0].strip()] = value
    if not result:
        raise ValueError("no categories given")
    total = sum(result.values())
    if 1.0 + 1e-6 < total <= 100.5:
        result = {name: value / 100.0 for name, value in result.items()}
    return result


class Project:
    """A chain-store project: location, category mix, cost parameters and forecasting knobs."""

    FIELDS: tuple[str, ...] = REQUIRED_FIELDS + tuple(OPTIONAL_DEFAULTS.keys())

    def __init__(
        self,
        *,
        name: str,
        city: str,
        area: str,
        business_circle_type: str,
        longitude: float,
        latitude: float,
        categories: dict[str, float],
        avg_item_price: float,
        daily_customers: float,
        conversion_rate: float,
        ingredient_cost_ratio: float,
        packaging_cost_ratio: float,
        monthly_rent: float,
        monthly_labor_cost: float,
        monthly_marketing_cost: float,
        commission_rate: float,
        platform_fee_rate: float,
        initial_investment: float,
        platform_subsidy_rate: float = 0.05,
        price_elasticity: float = 1.5,
        category_influence_factor: float = 1.0,
        operating_days_per_month: int = 30,
        depreciation_months: int = 36,
    ) -> None:
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories = {str(k).strip(): float(v) for k, v in dict(categories).items()}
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
        self.platform_subsidy_rate = float(platform_subsidy_rate)
        self.price_elasticity = float(price_elasticity)
        self.category_influence_factor = float(category_influence_factor)
        self.operating_days_per_month = int(float(operating_days_per_month))
        self.depreciation_months = int(float(depreciation_months))
        self.validate()

    # ------------------------------------------------------------------ validation
    def validate(self) -> None:
        """Range checks. Raises ValueError listing every violated rule."""
        errors: list[str] = []
        for field_name in TEXT_FIELDS:
            if not getattr(self, field_name):
                errors.append(f"{field_name} must not be empty")
        if self.name and _INVALID_NAME_CHARS.search(self.name):
            errors.append("name contains characters that are not allowed in file names")
        if not -180.0 <= self.longitude <= 180.0:
            errors.append("longitude must be within [-180, 180]")
        if not -90.0 <= self.latitude <= 90.0:
            errors.append("latitude must be within [-90, 90]")

        if not self.categories:
            errors.append("at least one category is required")
        else:
            for category, ratio in self.categories.items():
                if not category:
                    errors.append("category names must not be empty")
                if not 0.0 <= ratio <= 1.0:
                    errors.append(f"category '{category}' ratio must be within [0, 1]")
            total = sum(self.categories.values())
            if abs(total - 1.0) > 0.01:
                errors.append(f"category ratios must sum to 1 (current sum {total:.3f})")

        if not 0.0 < self.avg_item_price <= 1000.0:
            errors.append("avg_item_price must be within (0, 1000]")
        if self.daily_customers < 0:
            errors.append("daily_customers must be >= 0")
        if not 0.0 <= self.conversion_rate <= 1.0:
            errors.append("conversion_rate must be within [0, 1]")
        for field_name in RATIO_FIELDS:
            value = getattr(self, field_name)
            if not 0.0 <= value < 1.0:
                errors.append(f"{field_name} must be within [0, 1)")
        for field_name in MONEY_FIELDS:
            if getattr(self, field_name) < 0:
                errors.append(f"{field_name} must be >= 0")

        if not 0.0 <= self.platform_subsidy_rate <= 0.5:
            errors.append("platform_subsidy_rate must be within [0, 0.5]")
        if not 0.0 <= self.price_elasticity <= 5.0:
            errors.append("price_elasticity must be within [0, 5]")
        if not 0.0 < self.category_influence_factor <= 3.0:
            errors.append("category_influence_factor must be within (0, 3]")
        if not 1 <= self.operating_days_per_month <= 31:
            errors.append("operating_days_per_month must be within [1, 31]")
        if not 1 <= self.depreciation_months <= 120:
            errors.append("depreciation_months must be within [1, 120]")

        variable_ratio = (
            self.ingredient_cost_ratio
            + self.packaging_cost_ratio
            + self.commission_rate
            + self.platform_fee_rate
        )
        if variable_ratio >= 1.0:
            errors.append(
                "ingredient + packaging + commission + platform fee ratios must be below 100% "
                "(logical consistency)"
            )
        if errors:
            raise ValueError("; ".join(errors))

    def consistency_warnings(self) -> list[str]:
        """Non-fatal logical consistency prompts and benchmark comparisons."""
        warnings: list[str] = []
        variable_ratio = (
            self.ingredient_cost_ratio
            + self.packaging_cost_ratio
            + self.commission_rate
            + self.platform_fee_rate
        )
        if variable_ratio > 0.8:
            warnings.append(
                f"variable cost ratio is {variable_ratio:.1%}, leaving little room for contribution margin"
            )
        for key, (low, high, description) in BENCHMARKS.items():
            value = getattr(self, key)
            if not low <= value <= high:
                warnings.append(
                    f"{key} = {value:.1%} is outside the benchmark {low:.0%}-{high:.0%}: {description}"
                )
        if self.daily_customers == 0:
            warnings.append("daily_customers is 0, so no orders can be forecast")
        dominant = max(self.categories.values()) if self.categories else 0.0
        if dominant > 0.9:
            warnings.append("one category accounts for more than 90% of the menu; consider diversifying")
        if self.platform_subsidy_rate > 0.15:
            warnings.append("platform subsidy rate above 15% is unusually high")
        if self.initial_investment > 0 and self.monthly_rent * 36 > self.initial_investment * 3:
            warnings.append("36 months of rent exceeds three times the initial investment; check the inputs")
        return warnings

    # ------------------------------------------------------------- serialization
    def to_dict(self) -> dict[str, Any]:
        return {field_name: getattr(self, field_name) for field_name in self.FIELDS}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        missing = [key for key in REQUIRED_FIELDS if key not in data]
        if missing:
            raise ValueError(f"missing project fields: {', '.join(missing)}")
        kwargs = {key: data[key] for key in cls.FIELDS if key in data}
        return cls(**kwargs)

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
