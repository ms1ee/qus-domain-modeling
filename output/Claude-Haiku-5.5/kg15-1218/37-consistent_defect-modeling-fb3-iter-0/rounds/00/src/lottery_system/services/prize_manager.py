"""Prize library management, avoidance configuration and ordering."""

from typing import Optional

from ..models import Prize

DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5),
    ("Second Prize - Shopping Cards", 3),
    ("First Prize - 1 Day Annual Leave", 1),
]


class PrizeManager:
    """Keeps the ordered list of prizes for the lottery rounds."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity)
            except ValueError as exc:
                errors.append(str(exc))
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        """Append a prize to the end of the round sequence."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")
        if any(p.name == name for p in self._prizes):
            raise ValueError(f"Prize '{name}' already exists.")
        drawer: Optional[str] = associated_drawer.strip() if associated_drawer else None
        groups = [g for g in (avoid_groups or []) if g]
        self._prizes.append(
            Prize(name=name, quantity=quantity, avoid_groups=list(groups),
                  associated_drawer=drawer or None)
        )

    def get_prizes(self) -> list[Prize]:
        """Return prizes in lottery round order."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order contains 1-based current positions in the new order."""
        n = len(self._prizes)
        try:
            values = [int(v) for v in order]
        except (TypeError, ValueError):
            return False
        if sorted(values) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[pos - 1] for pos in values]
        return True
