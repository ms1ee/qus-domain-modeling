"""Prize library management."""
from __future__ import annotations

from lottery_system.default_data import DEFAULT_PRIZES
from lottery_system.models import Prize, normalize


class PrizeManager:
    """Keeps the ordered prize list. Starts empty."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        errors: list[str] = []
        for name, quantity, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, None, drawer)
            except ValueError as exc:
                errors.append(f"Cannot load default prize '{name}': {exc}")
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        name = (name or "").strip()
        if not name:
            raise ValueError("prize name must not be empty")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("quantity must be a positive integer")
        if self._find(name) is not None:
            raise ValueError(f"prize '{name}' already exists")
        groups = self._clean_groups(avoid_groups)
        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None
        self._prizes.append(
            Prize(name=name, quantity=quantity, avoid_groups=groups, associated_drawer=drawer)
        )

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def update_avoid_groups(self, index: int, avoid_groups: list[str]) -> bool:
        """Set avoidance groups for the prize at 0-based index. Returns False if index invalid."""
        if not 0 <= index < len(self._prizes):
            return False
        self._prizes[index].avoid_groups = self._clean_groups(avoid_groups)
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """order: 1-based current positions, listed in the new order.
        E.g. [3, 1, 2] makes the old 3rd prize first, old 1st second, old 2nd third."""
        n = len(self._prizes)
        if len(order) != n:
            return False
        if sorted(order) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True

    def _find(self, name: str) -> Prize | None:
        key = normalize(name)
        for prize in self._prizes:
            if normalize(prize.name) == key:
                return prize
        return None

    @staticmethod
    def _clean_groups(groups: list[str] | None) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for group in groups or []:
            text = " ".join(str(group).split())
            if not text:
                continue
            key = normalize(text)
            if key not in seen:
                seen.add(key)
                cleaned.append(text)
        return cleaned
