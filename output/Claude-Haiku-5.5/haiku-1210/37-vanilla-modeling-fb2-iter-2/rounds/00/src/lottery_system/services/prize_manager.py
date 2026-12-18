"""Prize library management and lottery round ordering."""

from __future__ import annotations

from typing import Optional

from lottery_system.models import Prize

DEFAULT_PRIZES: list[tuple[str, int, list[str], Optional[str]]] = [
    ("Third Prize - Movie Tickets", 5, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, [], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, [], "Ma Jiaqi"),
]


class PrizeManager:
    """Manages the ordered list of prizes for the event."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity, avoid, drawer in DEFAULT_PRIZES:
            if self._find(name) is not None:
                errors.append(f"Prize already exists, skipped: {name}")
                continue
            self._prizes.append(Prize(name, quantity, list(avoid), drawer))
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: Optional[list[str]] = None,
        associated_drawer: Optional[str] = None,
    ) -> Prize:
        """Append a custom prize to the end of the lottery sequence."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name must not be empty.")
        if not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")
        if self._find(clean_name) is not None:
            raise ValueError(f"Prize already exists: {clean_name}")
        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=list(avoid_groups or []),
            associated_drawer=(associated_drawer or "").strip() or None,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery sequence."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order holds 1-based current positions in the new order."""
        n = len(self._prizes)
        try:
            if len(order) != n or sorted(order) != list(range(1, n + 1)):
                return False
        except TypeError:
            return False
        self._prizes = [self._prizes[pos - 1] for pos in order]
        return True

    def _find(self, name: str) -> Optional[Prize]:
        key = name.strip().casefold()
        for prize in self._prizes:
            if prize.name.strip().casefold() == key:
                return prize
        return None
