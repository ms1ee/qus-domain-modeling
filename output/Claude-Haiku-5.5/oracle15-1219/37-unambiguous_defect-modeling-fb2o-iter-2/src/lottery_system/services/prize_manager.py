"""Prize library management."""

from __future__ import annotations

from ..models import LOTTERY_PERSONS, Prize, same_text

DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5),
    ("Second Prize - Shopping Cards", 3),
    ("First Prize - 1 Day Annual Leave", 1),
]


class PrizeManager:
    """Keeps the prize library and the lottery round order. Starts empty."""

    def __init__(self):
        self._prizes: list[Prize] = []
        self._added_order: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prizes. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity)
            except ValueError as exc:
                errors.append(str(exc))
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None) -> Prize:
        """Add a prize at the end of the current sequence.

        Raises ValueError on invalid input.
        """
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if any(same_text(existing.name, name) for existing in self._prizes):
            raise ValueError(f"Prize '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        if associated_drawer is not None and not any(
            same_text(associated_drawer, person) for person in LOTTERY_PERSONS
        ):
            raise ValueError(f"Unknown lottery person: '{associated_drawer}'.")

        groups = self._clean_groups(avoid_groups)
        drawer = None
        if associated_drawer is not None:
            drawer = next(
                person for person in LOTTERY_PERSONS
                if same_text(associated_drawer, person)
            )
        prize = Prize(name=name, quantity=quantity, avoid_groups=groups,
                      associated_drawer=drawer)
        self._prizes.append(prize)
        self._added_order.append(prize)
        return prize

    @staticmethod
    def _clean_groups(groups) -> list[str]:
        cleaned: list[str] = []
        for group in groups or []:
            text = " ".join(str(group).split())
            if text and not any(same_text(text, existing) for existing in cleaned):
                cleaned.append(text)
        return cleaned

    def update_avoid_groups(self, name: str, avoid_groups) -> bool:
        """Replace the avoidance groups of an existing prize."""
        for prize in self._prizes:
            if same_text(prize.name, name):
                prize.avoid_groups = self._clean_groups(avoid_groups)
                return True
        return False

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery sequence."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. ``order`` holds 1-based current positions in the new order."""
        total = len(self._prizes)
        try:
            normalized = [int(item) for item in order]
        except (TypeError, ValueError):
            return False
        if sorted(normalized) != list(range(1, total + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in normalized]
        return True

    def reset_order(self) -> bool:
        """Restore the default sequence (order of addition)."""
        self._prizes = list(self._added_order)
        return True
