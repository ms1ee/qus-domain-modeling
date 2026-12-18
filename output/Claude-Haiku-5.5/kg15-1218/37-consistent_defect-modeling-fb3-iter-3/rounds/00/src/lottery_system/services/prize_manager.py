import re

from lottery_system.config import PRESET_PRIZES
from lottery_system.models import Prize

_LEVEL_PATTERN = re.compile(r"^\s*(first|second|third)\b", re.IGNORECASE)
_LEVEL_VALUES = {"first": 1, "second": 2, "third": 3}


class PrizeManager:
    """Manages the prize library and the lottery round order."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def _find(self, name):
        for prize in self._prizes:
            if prize.name == name:
                return prize
        return None

    def load_default_prizes(self):
        errors = []
        for name, quantity, avoid_groups, drawer in PRESET_PRIZES:
            if self._find(name) is not None:
                errors.append(f"Prize already exists: {name}")
                continue
            self.add_prize(name, quantity, list(avoid_groups), drawer)
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")
        if self._find(name) is not None:
            raise ValueError(f"Prize already exists: {name}")

        groups = []
        for group in avoid_groups or []:
            group = (group or "").strip()
            if group and group not in groups:
                groups.append(group)

        drawer = None
        if associated_drawer and associated_drawer.strip():
            drawer = associated_drawer.strip()

        match = _LEVEL_PATTERN.match(name)
        level = _LEVEL_VALUES[match.group(1).lower()] if match else 0

        self._prizes.append(Prize(name, quantity, groups, drawer, level))

    def get_prizes(self):
        return list(self._prizes)

    def update_avoid_groups(self, name, groups):
        prize = self._find(name)
        if prize is None:
            return False
        unique = []
        for group in groups:
            if group not in unique:
                unique.append(group)
        prize.avoid_groups = unique
        return True

    def reorder_prizes(self, order):
        """order: 1-based current positions in the new order."""
        n = len(self._prizes)
        if len(order) != n or sorted(order) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in order]
        return True
