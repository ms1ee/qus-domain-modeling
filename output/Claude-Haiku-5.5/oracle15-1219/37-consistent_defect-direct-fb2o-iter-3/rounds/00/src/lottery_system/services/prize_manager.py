"""Prize library management, avoidance configuration and ordering."""

from __future__ import annotations

from lottery_system.models import Prize


DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5),
    ("Second Prize - Shopping Cards", 3),
    ("First Prize - 1 Day Annual Leave", 1),
]


class PrizeManager:
    """Maintains the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity)
            except ValueError as e:
                errors.append(str(e))
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None) -> None:
        """Append a prize to the lottery sequence."""
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Prize name must not be empty.")
        name = name.strip()
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")
        if any(p.name == name for p in self._prizes):
            raise ValueError(f"Prize '{name}' already exists.")

        groups: list[str] = []
        for group in avoid_groups or []:
            group = str(group).strip()
            if group and group not in groups:
                groups.append(group)

        drawer = associated_drawer.strip() if isinstance(associated_drawer, str) else None
        drawer = drawer or None

        self._prizes.append(
            Prize(name=name, quantity=quantity, avoid_groups=groups, associated_drawer=drawer)
        )

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery sequence."""
        return list(self._prizes)

    def set_avoid_groups(self, index: int, groups) -> None:
        """Replace avoidance groups of the prize at 0-based index."""
        prize = self._prizes[index]
        unique: list[str] = []
        for group in groups or []:
            group = str(group).strip()
            if group and group not in unique:
                unique.append(group)
        prize.avoid_groups = unique

    def set_associated_drawer(self, index: int, drawer) -> None:
        """Set associated lottery person of the prize at 0-based index (None clears)."""
        prize = self._prizes[index]
        drawer = drawer.strip() if isinstance(drawer, str) else None
        prize.associated_drawer = drawer or None

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` holds 1-based current positions in the new order."""
        n = len(self._prizes)
        try:
            values = [int(v) for v in order]
        except (TypeError, ValueError):
            return False
        if len(values) != n or sorted(values) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[v - 1] for v in values]
        return True
