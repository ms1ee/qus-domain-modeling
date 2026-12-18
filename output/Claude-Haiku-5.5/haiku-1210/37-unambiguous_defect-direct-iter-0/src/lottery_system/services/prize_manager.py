"""Prize library management: presets, custom prizes, avoidance groups and ordering."""

from __future__ import annotations

from lottery_system.defaults import DEFAULT_PRIZES
from lottery_system.models import Prize


class PrizeManager:
    """Keeps the ordered list of prizes. Starts empty."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        errors: list[str] = []
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, list(avoid_groups), drawer)
            except ValueError as exc:
                errors.append(str(exc))
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name cannot be empty.")
        if any(p.name.casefold() == clean_name.casefold() for p in self._prizes):
            raise ValueError(f"Prize '{clean_name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        groups = self._clean_groups(avoid_groups)
        drawer = (associated_drawer or "").strip() or None
        self._prizes.append(
            Prize(name=clean_name, quantity=quantity, avoid_groups=groups, associated_drawer=drawer)
        )

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def set_avoid_groups(self, position: int, avoid_groups: list[str]) -> bool:
        """Set avoidance groups of the prize at 1-based position."""
        if not self._valid_position(position):
            return False
        self._prizes[position - 1].avoid_groups = self._clean_groups(avoid_groups)
        return True

    def remove_prize(self, position: int) -> bool:
        """Remove the prize at 1-based position."""
        if not self._valid_position(position):
            return False
        del self._prizes[position - 1]
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """order: 1-based current positions in the new order, e.g. [2, 1, 3]."""
        try:
            normalized = [int(item) for item in order]
        except (TypeError, ValueError):
            return False
        expected = list(range(1, len(self._prizes) + 1))
        if sorted(normalized) != expected:
            return False
        self._prizes = [self._prizes[index - 1] for index in normalized]
        return True

    def _valid_position(self, position: int) -> bool:
        return isinstance(position, int) and 1 <= position <= len(self._prizes)

    @staticmethod
    def _clean_groups(groups: list[str] | None) -> list[str]:
        cleaned: list[str] = []
        for group in groups or []:
            text = (group or "").strip()
            if text and text not in cleaned:
                cleaned.append(text)
        return cleaned
