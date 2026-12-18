"""Shared constants and helper functions."""
from __future__ import annotations

PROTECTED_GROUP = "Cheng Ru Group"
FALLBACK_DRAWER = "Ma Jiaqi"
FALLBACK_TRIGGER_DRAWERS = ("Chen Qixian", "Jin Duo")
SPECIAL_RULE_DRAWER = "Li Bin"

# (prize name, quantity, associated lottery person)
PRESET_PRIZES: list[tuple[str, int, str | None]] = [
    ("Third Prize - Movie Tickets", 10, "Chen Qixian"),
    ("Second Prize - Shopping Cards", 5, "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 2, "Ma Jiaqi"),
]


def normalize(text: str | None) -> str:
    """Normalize a text for case-insensitive, whitespace-insensitive comparison."""
    if not text:
        return ""
    return " ".join(text.split()).casefold()
