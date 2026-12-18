"""Input validation: range checks, logical consistency prompts and industry benchmarks."""
from __future__ import annotations

import math
from typing import Dict, List

from .project_models import Project

# Hard limits: values outside these ranges are errors.
RANGE_RULES: Dict[str, tuple] = {
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (1.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "monthly_rent": (0.0, 1e7),
    "monthly_labor_cost": (0.0, 1e7),
    "monthly_marketing_cost": (0.0, 1e7),
    "initial_investment": (0.0, 1e8),
    "latitude": (-90.0, 90.0),
    "longitude": (-180.0, 180.0),
}

# Industry benchmark ranges: values outside these produce benchmark notes.
BENCHMARKS: Dict[str, tuple] = {
    "conversion_rate": (0.20, 0.40, "order conversion rate"),
    "ingredient_cost_ratio": (0.28, 0.38, "ingredient cost ratio"),
    "packaging_cost_ratio": (0.02, 0.06, "packaging cost ratio"),
    "commission_rate": (0.05, 0.20, "platform commission rate"),
    "platform_fee_rate": (0.00, 0.06, "payment / platform fee rate"),
}

KNOWN_BUSINESS_CIRCLE_TYPES = (
    "commercial",
    "office",
    "residential",
    "university",
    "tourist",
    "transport hub",
    "mixed",
)

CATEGORY_RATIO_TOLERANCE = 0.01


def benchmark_notes(project: Project) -> List[str]:
    """Return notes for critical metrics that fall outside industry benchmarks."""
    notes: List[str] = []
    for field_name, (lo, hi, label) in BENCHMARKS.items():
        try:
            value = float(getattr(project, field_name))
        except (TypeError, ValueError):
            continue
        if value < lo or value > hi:
            notes.append(
                f"{label} {value:.1%} is outside the industry benchmark "
                f"{lo:.0%} - {hi:.0%}."
            )
    return notes


def validate_project(project: Project) -> Dict[str, List[str]]:
    """Validate a project.

    Returns a dict with keys:
        "errors"          - hard failures (out-of-range values, missing data)
        "warnings"        - logical consistency prompts
        "benchmark_notes" - comparisons against industry benchmarks
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name or "").strip():
        errors.append("Project name must not be empty.")

    for field_name, (lo, hi) in RANGE_RULES.items():
        raw = getattr(project, field_name, None)
        try:
            value = float(raw)
        except (TypeError, ValueError):
            errors.append(f"{field_name} must be a number.")
            continue
        if not math.isfinite(value) or value < lo or value > hi:
            errors.append(f"{field_name}={raw} is outside the allowed range [{lo}, {hi}].")

    categories = project.categories or {}
    if not categories:
        errors.append("At least one category proportion is required.")
    else:
        total = 0.0
        for cat_name, ratio in categories.items():
            try:
                r = float(ratio)
            except (TypeError, ValueError):
                errors.append(f"Category '{cat_name}' ratio must be a number.")
                continue
            if r < 0 or r > 1:
                errors.append(f"Category '{cat_name}' ratio {r} must be between 0 and 1.")
            total += r
        if abs(total - 1.0) > CATEGORY_RATIO_TOLERANCE:
            warnings.append(
                f"Category ratios sum to {total:.2f}; they should sum to 1.00."
            )

    try:
        ingredient = float(project.ingredient_cost_ratio)
        packaging = float(project.packaging_cost_ratio)
        commission = float(project.commission_rate)
        platform = float(project.platform_fee_rate)
        if ingredient + packaging > 0.70:
            warnings.append(
                f"Ingredient + packaging costs are {(ingredient + packaging):.0%} of revenue; "
                "this leaves very little margin."
            )
        if ingredient + packaging + commission + platform >= 0.90:
            warnings.append(
                "Variable cost ratios total at least 90% of revenue; "
                "fixed costs cannot realistically be covered."
            )
        if float(project.daily_customers) * float(project.conversion_rate) < 1.0:
            warnings.append("Expected daily orders are below 1; check traffic and conversion inputs.")
    except (TypeError, ValueError):
        pass

    circle = str(project.business_circle_type or "").strip().lower()
    if circle not in KNOWN_BUSINESS_CIRCLE_TYPES:
        warnings.append(
            f"Business district type '{project.business_circle_type}' is not a standard type "
            f"({', '.join(KNOWN_BUSINESS_CIRCLE_TYPES)})."
        )

    return {
        "errors": errors,
        "warnings": warnings,
        "benchmark_notes": benchmark_notes(project),
    }


def format_validation(result: Dict[str, List[str]]) -> str:
    """Render a validation result as printable text."""
    lines: List[str] = []
    for key, title in (("errors", "Errors"), ("warnings", "Warnings"), ("benchmark_notes", "Benchmarks")):
        items = result.get(key, [])
        lines.append(f"{title}: {len(items)}")
        for item in items:
            lines.append(f"  - {item}")
    if not result.get("errors"):
        lines.append("Validation passed (no blocking errors).")
    return "\n".join(lines)
