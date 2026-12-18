"""Prize library management."""

from __future__ import annotations

from ..constants import DEFAULT_PRIZES
from ..models import Prize, normalize_text


class PrizeManager:
    """Manages the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def _find_index(self, name: str) -> int | None:
        key = normalize_text(name)
        for index, prize in enumerate(self._prizes):
            if normalize_text(prize.name) == key:
                return index
        return None

    def load_default_prizes(self) -> list[str]:
        errors: list[str] = []
        for name, quantity, groups, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, list(groups), drawer)
            except ValueError as exc:
                errors.append(str(exc))
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if self._find_index(name) is not None:
            raise ValueError(f"Prize '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")

        groups = [g.strip() for g in (avoid_groups or []) if g and g.strip()]
        groups = list(dict.fromkeys(groups))
        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None

        prize = Prize(name=name, quantity=quantity, avoid_groups=groups, associated_drawer=drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def set_avoid_groups(self, name: str, avoid_groups: list[str]) -> bool:
        index = self._find_index(name)
        if index is None:
            return False
        groups = [g.strip() for g in avoid_groups if g and g.strip()]
        self._prizes[index].avoid_groups = list(dict.fromkeys(groups))
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` contains 1-based current positions in the new order."""
        n = len(self._prizes)
        try:
            normalized = [int(value) for value in order]
        except (TypeError, ValueError):
            return False
        if sorted(normalized) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in normalized]
        return True
