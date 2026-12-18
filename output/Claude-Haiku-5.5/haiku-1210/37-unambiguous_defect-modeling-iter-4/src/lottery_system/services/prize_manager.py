"""Prize library management, avoidance groups and draw sequence."""

from __future__ import annotations

import re

from lottery_system.models import Prize

_LEVEL_PATTERN = re.compile(
    r"^\s*(First|Second|Third|Fourth|Fifth)\s+Prize", re.IGNORECASE
)
_LEVEL_WORDS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}
_CUSTOM_LEVEL_BASE = 100

DEFAULT_PRIZES: list[dict] = [
    {
        "name": "Third Prize - Movie Tickets",
        "quantity": 6,
        "avoid_groups": [],
        "associated_drawer": "Chen Qixian",
    },
    {
        "name": "Second Prize - Shopping Cards",
        "quantity": 4,
        "avoid_groups": [],
        "associated_drawer": "Jin Duo",
    },
    {
        "name": "First Prize - 1 Day Annual Leave",
        "quantity": 2,
        "avoid_groups": [],
        "associated_drawer": "Ma Jiaqi",
    },
]


class PrizeManager:
    """Manages the prize library and the draw sequence. Starts empty."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns error messages, if any."""
        errors: list[str] = []
        for spec in DEFAULT_PRIZES:
            try:
                self.add_prize(
                    spec["name"],
                    spec["quantity"],
                    list(spec["avoid_groups"]),
                    spec["associated_drawer"],
                )
            except ValueError as exc:
                errors.append(f"Preset prize '{spec['name']}': {exc}")
        return errors

    @staticmethod
    def _parse_level(name: str) -> int | None:
        match = _LEVEL_PATTERN.match(name)
        if match:
            return _LEVEL_WORDS[match.group(1).lower()]
        return None

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None) -> Prize:
        """Add a prize to the end of the draw sequence."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if any(p.name.casefold() == name.casefold() for p in self._prizes):
            raise ValueError(f"Prize '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Quantity must be a positive integer.")

        groups: list[str] = []
        for group in avoid_groups or []:
            cleaned = str(group).strip()
            if cleaned and cleaned.casefold() not in {g.casefold() for g in groups}:
                groups.append(cleaned)

        drawer = None
        if associated_drawer is not None:
            drawer = str(associated_drawer).strip() or None

        level = self._parse_level(name)
        if level is None:
            level = _CUSTOM_LEVEL_BASE + len(self._prizes)

        prize = Prize(
            name=name,
            quantity=quantity,
            avoid_groups=groups,
            associated_drawer=drawer,
            level=level,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current draw sequence."""
        return list(self._prizes)

    def set_avoid_groups(self, index: int, groups) -> bool:
        """Set avoidance groups of the prize at 0-based index."""
        if not 0 <= index < len(self._prizes):
            return False
        cleaned: list[str] = []
        for group in groups or []:
            text = str(group).strip()
            if text and text.casefold() not in {g.casefold() for g in cleaned}:
                cleaned.append(text)
        self._prizes[index].avoid_groups = cleaned
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order holds 1-based current positions in the new order."""
        n = len(self._prizes)
        if not isinstance(order, list) or not all(
            isinstance(x, int) and not isinstance(x, bool) for x in order
        ):
            return False
        if sorted(order) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in order]
        return True
