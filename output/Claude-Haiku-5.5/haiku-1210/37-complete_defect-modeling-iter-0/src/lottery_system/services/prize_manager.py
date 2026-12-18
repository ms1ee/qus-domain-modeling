"""Prize library management and ordering."""
from __future__ import annotations

from lottery_system.common import PRESET_PRIZES, normalize
from lottery_system.models import Prize


class PrizeManager:
    """Maintains the ordered list of prizes for the event."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        errors: list[str] = []
        for name, quantity, drawer in PRESET_PRIZES:
            try:
                self.add_prize(name, quantity, None, drawer)
            except ValueError as exc:
                errors.append(f"{name}: {exc}")
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        clean_name = " ".join((name or "").split())
        if not clean_name:
            raise ValueError("Prize name cannot be empty")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Quantity must be a positive integer")
        if any(normalize(p.name) == normalize(clean_name) for p in self._prizes):
            raise ValueError(f"Prize '{clean_name}' already exists")

        groups = [" ".join(g.split()) for g in (avoid_groups or []) if g and g.strip()]
        drawer = None
        if associated_drawer and associated_drawer.strip():
            drawer = " ".join(associated_drawer.split())

        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=groups,
            associated_drawer=drawer,
        )
        self._prizes.append(prize)
        return prize

    def update_avoid_groups(self, name: str, avoid_groups: list[str]) -> bool:
        """Replace the avoidance groups of the prize with the given name."""
        for prize in self._prizes:
            if normalize(prize.name) == normalize(name):
                prize.avoid_groups = [
                    " ".join(g.split()) for g in avoid_groups if g and g.strip()
                ]
                return True
        return False

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order[k] is the 1-based current position of the prize
        that should be placed at position k+1."""
        total = len(self._prizes)
        try:
            if sorted(order) != list(range(1, total + 1)):
                return False
        except TypeError:
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True
