"""Shared constants: location factors, cost intensities and industry benchmarks."""

# Location exposure multipliers by business district type.
BUSINESS_CIRCLE_TYPES = {
    "commercial": 1.20,
    "office": 1.10,
    "tourist": 1.15,
    "university": 1.05,
    "transit": 1.10,
    "residential": 0.90,
    "other": 1.00,
}
DEFAULT_LOCATION_FACTOR = 1.0

# Relative ingredient cost intensity of product categories (keyword -> multiplier).
CATEGORY_COST_INTENSITY = {
    "seafood": 1.35,
    "beef": 1.30,
    "meat": 1.25,
    "chicken": 1.10,
    "soup": 0.90,
    "snack": 0.75,
    "dessert": 0.70,
    "vegetable": 0.70,
    "staple": 0.80,
    "noodle": 0.80,
    "rice": 0.80,
    "drink": 0.50,
    "beverage": 0.50,
}

# Industry benchmark values used for consistency prompts and suggestions.
BENCHMARKS = {
    "food_cost_ratio": 0.35,     # ingredients + packaging, share of revenue (upper bound)
    "labor_cost_ratio": 0.30,    # labor, share of revenue (upper bound)
    "rent_cost_ratio": 0.12,     # rent, share of revenue (upper bound)
    "gross_margin": 0.60,        # gross profit margin (lower bound)
    "payback_months": 24.0,      # target payback period (upper bound)
}
