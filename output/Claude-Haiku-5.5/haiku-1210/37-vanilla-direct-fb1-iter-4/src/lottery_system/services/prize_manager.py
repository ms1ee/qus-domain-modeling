"""Prize library management and lottery sequencing."""

from __future__ import annotations

from lottery_system.models import Prize

DEFAULT_PRIZES: list[tuple[str, int]] = [
    ("Third Prize - Movie Tickets", 5),
    ("Second Prize - Shopping Cards", 3),
    ("First Prize - 1 Day Annual Leave", 1),
]


class PrizeManager:
    """Maintains the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Load the preset prize library. Returns error messages (empty when ok)."""
        errors: list[str] = []
        for name, quantity in DEFAULT_PRIZES:
            if any(p.name == name for p in self._prizes):
                errors.append(f"Preset prize already exists and was skipped: {name}")
                continue
            self.add_prize(name, quantity)
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None) -> Prize:
        """Append a prize to the end of the lottery sequence."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        if any(p.name == name for p in self._prizes):
            raise ValueError(f"A prize named '{name}' already exists.")

        groups: list[str] = []
        for group in avoid_groups or []:
            cleaned = str(group).strip()
            if cleaned and cleaned.casefold() not in {g.casefold() for g in groups}:
                groups.append(cleaned)

        drawer = associated_drawer.strip() if associated_drawer else None
        drawer = drawer or None

        prize = Prize(name=name, quantity=quantity, avoid_groups=groups,
                      associated_drawer=drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return the prizes in the current lottery sequence."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` holds 1-based current positions in the new order."""
        n = len(self._prizes)
        try:
            values = [int(v) for v in order]
        except (TypeError, ValueError):
            return False
        if sorted(values) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in values]
        return True
