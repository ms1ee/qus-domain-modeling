"""Prize library management."""

from __future__ import annotations

from lottery_system.defaults import DEFAULT_PRIZES
from lottery_system.models import Prize
from lottery_system.utils import normalize


class PrizeManager:
    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        errors: list[str] = []
        for item in DEFAULT_PRIZES:
            try:
                self.add_prize(
                    item["name"],
                    item["quantity"],
                    list(item["avoid_groups"]),
                    item["associated_drawer"],
                )
            except ValueError as exc:
                errors.append(str(exc))
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None) -> Prize:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name cannot be empty.")
        if any(normalize(p.name) == normalize(clean_name) for p in self._prizes):
            raise ValueError(f"Prize '{clean_name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")

        groups: list[str] = []
        for group in avoid_groups or []:
            text = " ".join(str(group).split())
            if text and text not in groups:
                groups.append(text)

        drawer = None
        if associated_drawer is not None:
            drawer = " ".join(str(associated_drawer).split()) or None

        prize = Prize(clean_name, quantity, groups, drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` holds 1-based current positions in the new order."""
        n = len(self._prizes)
        if not isinstance(order, (list, tuple)):
            return False
        try:
            if sorted(order) != list(range(1, n + 1)):
                return False
        except TypeError:
            return False
        if any(isinstance(i, bool) or not isinstance(i, int) for i in order):
            return False
        self._prizes = [self._prizes[i - 1] for i in order]
        return True
