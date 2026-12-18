"""Prize library management, avoidance rules and ordering."""

from __future__ import annotations

from lottery_system.models import LI_BIN, MA_JIAQI, JIN_DUO, CHEN_QIXIAN, Prize

DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 5, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, [], JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, [], MA_JIAQI),
]

__all__ = ["PrizeManager", "DEFAULT_PRIZES", "LI_BIN"]


class PrizeManager:
    """Manages the ordered list of prizes for the event."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns error messages for skipped items."""
        errors: list[str] = []
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, list(avoid_groups), drawer)
            except ValueError as exc:
                errors.append(f"Skipped '{name}': {exc}")
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        """Append a new prize to the end of the lottery order."""
        name = (name or "").strip()
        if not name:
            raise ValueError("prize name must not be empty")
        if not isinstance(quantity, int) or quantity < 1:
            raise ValueError("quantity must be a positive integer")
        if any(p.name == name for p in self._prizes):
            raise ValueError(f"prize '{name}' already exists")
        groups = [g.strip() for g in (avoid_groups or []) if g and g.strip()]
        drawer = associated_drawer.strip() if associated_drawer else None
        prize = Prize(name, quantity, groups, drawer or None)
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery order."""
        return list(self._prizes)

    def set_avoid_groups(self, index: int, groups: list[str]) -> bool:
        """Set avoidance groups for the prize at 0-based index."""
        if not 0 <= index < len(self._prizes):
            return False
        self._prizes[index].avoid_groups = [g.strip() for g in groups if g.strip()]
        return True

    def set_associated_drawer(self, index: int, drawer: str | None) -> bool:
        """Set associated lottery person for the prize at 0-based index."""
        if not 0 <= index < len(self._prizes):
            return False
        cleaned = drawer.strip() if drawer else None
        self._prizes[index].associated_drawer = cleaned or None
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` holds 1-based current positions in the new order."""
        n = len(self._prizes)
        if len(order) != n:
            return False
        if sorted(order) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True
