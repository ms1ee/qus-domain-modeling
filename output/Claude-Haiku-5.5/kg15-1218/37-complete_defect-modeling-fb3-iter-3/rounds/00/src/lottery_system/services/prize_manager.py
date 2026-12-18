"""Prize library management: presets, custom prizes, avoidance groups and ordering."""

from __future__ import annotations

from lottery_system.constants import normalize
from lottery_system.models import Prize


DEFAULT_PRIZES: list[tuple[str, int]] = [
    ("Third Prize - Movie Tickets", 10),
    ("Second Prize - Shopping Cards", 5),
    ("First Prize - 1 Day Annual Leave", 2),
]


class PrizeManager:
    """Manages the ordered list of prizes for a lottery session."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity in DEFAULT_PRIZES:
            if any(normalize(p.name) == normalize(name) for p in self._prizes):
                errors.append(f"Preset prize '{name}' already exists; skipped.")
                continue
            self._prizes.append(Prize(name, quantity, [], None, is_preset=True))
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        """Add a custom prize at the end of the sequence.

        Raises ValueError for invalid input.
        """
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        if any(normalize(p.name) == normalize(clean_name) for p in self._prizes):
            raise ValueError(f"Prize '{clean_name}' already exists.")

        groups: list[str] = []
        seen: set[str] = set()
        for group in avoid_groups or []:
            cleaned = group.strip()
            key = normalize(cleaned)
            if cleaned and key not in seen:
                seen.add(key)
                groups.append(cleaned)

        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None

        prize = Prize(clean_name, quantity, groups, drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in the current lottery sequence."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes.

        order: 1-based current positions, listed in the new order.
        Returns True on success, False if the order is not a permutation.
        """
        n = len(self._prizes)
        if not isinstance(order, list) or len(order) != n:
            return False
        if not all(isinstance(x, int) and not isinstance(x, bool) for x in order):
            return False
        if sorted(order) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in order]
        return True
