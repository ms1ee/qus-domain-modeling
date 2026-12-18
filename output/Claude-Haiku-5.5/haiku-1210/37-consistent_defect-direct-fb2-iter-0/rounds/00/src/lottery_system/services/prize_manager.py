"""Prize library management and ordering."""

from __future__ import annotations

from dataclasses import replace

from lottery_system.config import DEFAULT_PRIZES
from lottery_system.models import Prize, normalize


def _clean_groups(groups) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for group in groups or []:
        text = str(group).strip()
        if not text:
            continue
        key = normalize(text)
        if key not in seen:
            seen.add(key)
            cleaned.append(text)
    return cleaned


class PrizeManager:
    """Manages the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Load the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity, groups, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, list(groups), drawer)
            except ValueError as exc:
                errors.append(f"Cannot load preset prize '{name}': {exc}")
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None) -> Prize:
        """Append a prize to the end of the lottery order."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("prize name cannot be empty")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("quantity must be a positive integer")
        if any(normalize(p.name) == normalize(clean_name) for p in self._prizes):
            raise ValueError(f"prize '{clean_name}' already exists")
        drawer = (associated_drawer or "").strip() or None
        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=_clean_groups(avoid_groups),
            associated_drawer=drawer,
        )
        self._prizes.append(prize)
        return prize

    def set_avoid_groups(self, name: str, groups) -> bool:
        """Replace the avoidance groups of the named prize."""
        for prize in self._prizes:
            if normalize(prize.name) == normalize(name):
                prize.avoid_groups = _clean_groups(groups)
                return True
        return False

    def get_prizes(self) -> list[Prize]:
        """Return the prizes in current lottery order (copies)."""
        return [replace(p, avoid_groups=list(p.avoid_groups)) for p in self._prizes]

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes.

        order: 1-based current positions, listed in the new order.
        Returns False if order is not a permutation of 1..n.
        """
        n = len(self._prizes)
        try:
            if sorted(order) != list(range(1, n + 1)):
                return False
        except TypeError:
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True
