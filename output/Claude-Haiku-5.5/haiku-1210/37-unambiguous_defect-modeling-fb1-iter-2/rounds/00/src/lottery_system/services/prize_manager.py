"""Prize library management and ordering."""

from typing import Optional

from lottery_system.models import CHEN_QIXIAN, JIN_DUO, MA_JIAQI, Prize, normalize

DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, [], JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, [], MA_JIAQI),
]


class PrizeManager:
    """Manages the prize list and lottery round order."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self):
        """Add the preset prizes. Returns a list of error messages."""
        errors = []
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, avoid_groups, drawer)
            except ValueError as exc:
                errors.append(f"Cannot add preset prize '{name}': {exc}")
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        """Add a prize to the end of the lottery order. Returns the created Prize."""
        name = (name or "").strip()
        if not name:
            raise ValueError("prize name must not be empty")
        if normalize(name) in {normalize(p.name) for p in self._prizes}:
            raise ValueError(f"prize '{name}' already exists")
        try:
            quantity = int(quantity)
        except (TypeError, ValueError):
            raise ValueError("quantity must be an integer")
        if quantity < 1:
            raise ValueError("quantity must be at least 1")

        groups = [g.strip() for g in (avoid_groups or []) if g and g.strip()]
        drawer: Optional[str] = None
        if associated_drawer and associated_drawer.strip():
            drawer = associated_drawer.strip()

        prize = Prize(name=name, quantity=quantity, avoid_groups=groups,
                      associated_drawer=drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self):
        """Return prizes in current lottery order."""
        return list(self._prizes)

    def reorder_prizes(self, order):
        """Reorder prizes. `order` contains 1-based current positions in the new order."""
        n = len(self._prizes)
        try:
            values = [int(v) for v in order]
        except (TypeError, ValueError):
            return False
        if sorted(values) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in values]
        return True
