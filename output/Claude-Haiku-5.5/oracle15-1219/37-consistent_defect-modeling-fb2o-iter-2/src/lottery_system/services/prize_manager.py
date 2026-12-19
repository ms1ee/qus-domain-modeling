"""Prize library management."""

from __future__ import annotations

from lottery_system.data import DEFAULT_PRIZES
from lottery_system.models import CUSTOM_PRIZE_LEVEL, Prize, normalize


class PrizeManager:
    """Keeps the ordered prize library; starts empty."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def _index_of(self, name: str) -> int | None:
        key = normalize(name)
        for index, prize in enumerate(self._prizes):
            if normalize(prize.name) == key:
                return index
        return None

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, level, quantity, drawer in DEFAULT_PRIZES:
            if self._index_of(name) is not None:
                errors.append(f"Prize '{name}' already exists in the library; skipped")
                continue
            self._prizes.append(
                Prize(
                    name=name,
                    quantity=quantity,
                    avoid_groups=[],
                    associated_drawer=drawer,
                    level=level,
                )
            )
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        """Add a custom prize at the end of the lottery order."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name must not be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Quantity must be a positive integer.")
        if self._index_of(clean_name) is not None:
            raise ValueError(f"Prize '{clean_name}' already exists.")
        groups = [group.strip() for group in (avoid_groups or []) if group and group.strip()]
        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None
        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=groups,
            associated_drawer=drawer,
            level=CUSTOM_PRIZE_LEVEL,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery order."""
        return list(self._prizes)

    def update_prize_rules(
        self,
        index: int,
        avoid_groups: list[str] | None,
        associated_drawer: str | None,
    ) -> bool:
        """Set avoidance groups and associated lottery person for the prize at a 0-based index."""
        if not 0 <= index < len(self._prizes):
            return False
        prize = self._prizes[index]
        prize.avoid_groups = [g.strip() for g in (avoid_groups or []) if g and g.strip()]
        drawer = associated_drawer.strip() if associated_drawer else ""
        prize.associated_drawer = drawer or None
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order contains 1-based current positions in the new order."""
        count = len(self._prizes)
        try:
            values = [int(value) for value in order]
        except (TypeError, ValueError):
            return False
        if sorted(values) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in values]
        return True
