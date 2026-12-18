"""Prize library management and ordering."""

from __future__ import annotations

from ..models import CHEN_QIXIAN, JIN_DUO, MA_JIAQI, Prize

DEFAULT_PRIZE_SPECS: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 5, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, [], JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, [], MA_JIAQI),
]


class PrizeManager:
    """Maintains the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prizes that are not yet configured."""
        errors: list[str] = []
        existing = {prize.name for prize in self._prizes}
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZE_SPECS:
            if name in existing:
                continue
            try:
                self.add_prize(name, quantity, avoid_groups, drawer)
            except ValueError as exc:
                errors.append(f"Cannot add preset prize '{name}': {exc}")
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        """Append a prize to the end of the lottery sequence."""
        name = (name or "").strip()
        if not name:
            raise ValueError("prize name cannot be empty")
        if not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("quantity must be a positive integer")
        if any(prize.name == name for prize in self._prizes):
            raise ValueError(f"prize '{name}' already exists")
        drawer = associated_drawer.strip() if associated_drawer else None
        groups = [group.strip() for group in avoid_groups or [] if group.strip()]
        self._prizes.append(
            Prize(name=name, quantity=quantity, avoid_groups=groups, associated_drawer=drawer or None)
        )

    def get_prizes(self) -> list[Prize]:
        """Return the prizes in lottery order."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` contains 1-based current positions in the new order."""
        count = len(self._prizes)
        try:
            valid = sorted(order) == list(range(1, count + 1))
        except TypeError:
            valid = False
        if not valid:
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True
