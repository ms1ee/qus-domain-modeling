"""Prize library management, avoidance rules and round ordering."""
from __future__ import annotations

from lottery_system.models import Prize


def _clean_groups(groups) -> list[str]:
    """Strip blanks and duplicates while keeping order."""
    cleaned: list[str] = []
    for group in groups or []:
        if group is None:
            continue
        text = str(group).strip()
        if text and text not in cleaned:
            cleaned.append(text)
    return cleaned


class PrizeManager:
    """Maintains the ordered list of prizes for the lottery."""

    DEFAULT_PRIZES = [
        ("Third Prize - Movie Tickets", 5),
        ("Second Prize - Shopping Cards", 3),
        ("First Prize - 1 Day Annual Leave", 1),
    ]

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity in self.DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity)
            except ValueError as exc:
                errors.append(str(exc))
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        """Append a prize to the lottery sequence."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")
        if any(prize.name == name for prize in self._prizes):
            raise ValueError(f"Prize already exists: {name}")
        drawer = associated_drawer.strip() if associated_drawer else None
        prize = Prize(
            name=name,
            quantity=quantity,
            avoid_groups=_clean_groups(avoid_groups),
            associated_drawer=drawer or None,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery order."""
        return list(self._prizes)

    def update_prize_rules(self, name, avoid_groups=None, associated_drawer=None) -> bool:
        """Update avoidance groups and lottery person for an existing prize."""
        for prize in self._prizes:
            if prize.name == name:
                prize.avoid_groups = _clean_groups(avoid_groups)
                drawer = associated_drawer.strip() if associated_drawer else None
                prize.associated_drawer = drawer or None
                return True
        return False

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes using 1-based current positions in the new order."""
        count = len(self._prizes)
        try:
            valid = sorted(order) == list(range(1, count + 1))
        except TypeError:
            return False
        if not valid:
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True
