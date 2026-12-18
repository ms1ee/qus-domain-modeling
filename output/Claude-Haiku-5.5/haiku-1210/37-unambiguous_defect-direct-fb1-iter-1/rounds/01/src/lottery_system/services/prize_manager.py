"""Prize library management, avoidance rules and ordering."""

from __future__ import annotations

from lottery_system.default_data import DEFAULT_PRIZES
from lottery_system.models import Prize


def _clean_groups(groups) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for group in groups or []:
        text = " ".join(str(group).split())
        key = text.casefold()
        if text and key not in seen:
            seen.add(key)
            cleaned.append(text)
    return cleaned


class PrizeManager:
    """Keeps the ordered list of prizes for the lottery."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Load the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity)
            except ValueError as exc:
                errors.append(f"Prize Error: '{name}': {exc}")
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        """Append a prize. Raises ValueError on invalid input."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("quantity must be a positive integer.")
        if any(p.name.casefold() == clean_name.casefold() for p in self._prizes):
            raise ValueError(f"a prize named '{clean_name}' already exists.")
        drawer = (associated_drawer or "").strip() or None
        self._prizes.append(
            Prize(
                name=clean_name,
                quantity=quantity,
                avoid_groups=_clean_groups(avoid_groups),
                associated_drawer=drawer,
            )
        )

    def get_prizes(self) -> list[Prize]:
        """Return the prizes in lottery order (copies)."""
        return [
            Prize(
                name=p.name,
                quantity=p.quantity,
                avoid_groups=list(p.avoid_groups),
                associated_drawer=p.associated_drawer,
            )
            for p in self._prizes
        ]

    def update_prize_rules(self, position: int, avoid_groups=None, associated_drawer=None) -> bool:
        """Replace avoidance groups and lottery person of the prize at 1-based position."""
        if not 1 <= position <= len(self._prizes):
            return False
        prize = self._prizes[position - 1]
        prize.avoid_groups = _clean_groups(avoid_groups)
        prize.associated_drawer = (associated_drawer or "").strip() or None
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order holds 1-based current positions in the new order."""
        count = len(self._prizes)
        try:
            if len(order) != count or sorted(order) != list(range(1, count + 1)):
                return False
        except TypeError:
            return False
        self._prizes = [self._prizes[index - 1] for index in order]
        return True
