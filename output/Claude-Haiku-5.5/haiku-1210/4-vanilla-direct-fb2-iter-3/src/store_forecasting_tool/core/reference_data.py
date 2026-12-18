"""Reference data shared across modules: business circle aliases and industry benchmarks."""
from __future__ import annotations

from typing import Dict, Optional, Tuple

CIRCLE_TYPE_ALIASES: Dict[str, Tuple[str, ...]] = {
    "core": ("core", "core business district", "核心商圈", "商圈"),
    "office": ("office", "office building", "写字楼", "办公"),
    "community": ("community", "residential", "社区", "住宅"),
    "campus": ("campus", "university", "高校", "校园"),
    "scenic": ("scenic", "tourist", "景区", "旅游"),
    "transport": ("transport", "transit hub", "交通枢纽", "交通"),
}

# name -> (benchmark low, benchmark high, description)
INDUSTRY_BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "ingredient_cost_ratio": (0.28, 0.35, "ingredient cost is usually 28%-35% of revenue"),
    "packaging_cost_ratio": (0.02, 0.05, "packaging is usually 2%-5% of revenue"),
    "conversion_rate": (0.20, 0.40, "in-store conversion is usually 20%-40%"),
    "commission_rate": (0.05, 0.20, "platform commission is usually 5%-20%"),
    "platform_fee_rate": (0.00, 0.06, "payment / platform service fee is usually 0%-6%"),
    "rent_ratio": (0.08, 0.12, "rent is usually 8%-12% of revenue"),
    "labor_ratio": (0.20, 0.30, "labour is usually 20%-30% of revenue"),
    "marketing_ratio": (0.02, 0.06, "marketing is usually 2%-6% of revenue"),
}

PAYBACK_BENCHMARK_MONTHS = 24.0


def canonical_circle_type(text: object) -> Optional[str]:
    """Map a free-text business circle type to a canonical key, or None if unknown."""
    normalized = str(text or "").strip().lower()
    if not normalized:
        return None
    for key, aliases in CIRCLE_TYPE_ALIASES.items():
        if normalized == key or normalized in aliases:
            return key
    return None
