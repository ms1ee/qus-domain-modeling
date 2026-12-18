"""Prize library management and prize ordering."""

import re

from lottery_system.models import DEFAULT_LEVEL, Prize, normalize

_ORDINALS = [
    "First", "Second", "Third", "Fourth", "Fifth",
    "Sixth", "Seventh", "Eighth", "Ninth", "Tenth",
]

# (name, quantity, avoid_groups, associated_drawer) in default addition order
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 6, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, [], "Jin Duo"),
    (
        "Fourth Prize - Technology Department Exclusive Coupon",
        4,
        ["Product Department"],
        "Ma Jiaqi",
    ),
    ("First Prize - 1 Day Annual Leave", 1, [], "Li Bin"),
]


def parse_level(name: str) -> int:
    """Derive a prize level from its ordinal prefix (First=1, Second=2, ...)."""
    match = re.match(r"\s*([A-Za-z]+)\s+Prize", name or "", re.IGNORECASE)
    if match:
        word = match.group(1).capitalize()
        if word in _ORDINALS:
            return _ORDINALS.index(word) + 1
    return DEFAULT_LEVEL


class PrizeManager:
    """Manages the prize library and the lottery round sequence."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Load the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, avoid_groups, drawer)
            except ValueError as exc:
                errors.append(str(exc))
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        """Add a prize to the end of the current sequence."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        if any(normalize(p.name) == normalize(clean_name) for p in self._prizes):
            raise ValueError(f"Prize '{clean_name}' already exists.")

        groups: list[str] = []
        for group in avoid_groups or []:
            cleaned = str(group).strip()
            if cleaned and cleaned not in groups:
                groups.append(cleaned)

        drawer = None
        if associated_drawer and str(associated_drawer).strip():
            drawer = str(associated_drawer).strip()

        self._prizes.append(
            Prize(
                name=clean_name,
                quantity=quantity,
                avoid_groups=groups,
                associated_drawer=drawer,
                level=parse_level(clean_name),
            )
        )

    def get_prizes(self) -> list[Prize]:
        """Return prizes in the current lottery sequence."""
        return list(self._prizes)

    def set_avoid_groups(self, index: int, groups: list[str]) -> None:
        """Replace the avoidance groups of the prize at a 0-based index."""
        if index < 0 or index >= len(self._prizes):
            raise ValueError("Invalid prize index.")
        cleaned: list[str] = []
        for group in groups:
            value = str(group).strip()
            if value and value not in cleaned:
                cleaned.append(value)
        self._prizes[index].avoid_groups = cleaned

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. ``order`` holds 1-based current positions in the new order."""
        count = len(self._prizes)
        try:
            positions = [int(item) for item in order]
        except (TypeError, ValueError):
            return False
        if len(positions) != count or sorted(positions) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in positions]
        return True
