"""Prize library management, avoidance configuration and ordering."""

from __future__ import annotations

from lottery_system.models import CHEN_QIXIAN, JIN_DUO, MA_JIAQI, Prize


class PrizeManager:
    """Manages the ordered list of prizes for the lottery."""

    # (name, quantity, avoid_groups, associated_drawer)
    DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
        ("Third Prize - Movie Tickets", 5, [], JIN_DUO),
        ("Second Prize - Shopping Cards", 3, [], CHEN_QIXIAN),
        ("First Prize - 1 Day Annual Leave", 1, [], MA_JIAQI),
    ]

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        existing = {prize.name for prize in self._prizes}
        for name, quantity, avoid_groups, drawer in self.DEFAULT_PRIZES:
            if name in existing:
                errors.append(f"Prize already exists, skipped: '{name}'")
                continue
            self._prizes.append(
                Prize(name, quantity, list(avoid_groups), drawer)
            )
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        """Append a custom prize. Raises ValueError on invalid input."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")
        if any(prize.name == name for prize in self._prizes):
            raise ValueError(f"Prize '{name}' already exists.")
        groups = [g.strip() for g in (avoid_groups or []) if g and g.strip()]
        drawer = associated_drawer.strip() if associated_drawer else None
        if not drawer:
            drawer = None
        self._prizes.append(Prize(name, quantity, groups, drawer))

    def get_prizes(self) -> list[Prize]:
        """Return the prizes in lottery order."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order holds 1-based current positions in the new order."""
        n = len(self._prizes)
        if sorted(order) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True
