"""Prize library management."""

from __future__ import annotations

from lottery_system.models import Prize


class PrizeManager:
    """Manages the ordered prize list used by the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prizes. Returns a list of error messages (empty on success)."""
        presets = [
            Prize("Third Prize - Movie Tickets", 5, [], None),
            Prize("Second Prize - Shopping Cards", 3, [], "Chen Qixian"),
            Prize("First Prize - 1 Day Annual Leave", 1, [], "Li Bin"),
        ]
        errors: list[str] = []
        existing = {p.name.casefold() for p in self._prizes}
        for prize in presets:
            if prize.name.casefold() in existing:
                errors.append(f"Prize already exists, skipped: {prize.name}")
                continue
            self._prizes.append(prize)
            existing.add(prize.name.casefold())
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        """Append a prize to the end of the lottery order."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")
        if any(p.name.casefold() == name.casefold() for p in self._prizes):
            raise ValueError(f"A prize named '{name}' already exists.")
        drawer = associated_drawer.strip() if associated_drawer else None
        prize = Prize(
            name=name,
            quantity=quantity,
            avoid_groups=[g.strip() for g in (avoid_groups or []) if g and g.strip()],
            associated_drawer=drawer or None,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return the prizes in current lottery order."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` holds 1-based current positions in the new order.

        Returns True on success, False if `order` is not a permutation of 1..N.
        """
        n = len(self._prizes)
        if not isinstance(order, list) or len(order) != n:
            return False
        if not all(isinstance(i, int) and not isinstance(i, bool) for i in order):
            return False
        if sorted(order) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in order]
        return True
