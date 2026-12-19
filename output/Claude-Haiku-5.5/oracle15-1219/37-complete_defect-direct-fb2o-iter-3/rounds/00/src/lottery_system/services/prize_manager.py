"""Prize library management: presets, custom prizes, and ordering."""
from __future__ import annotations

from collections.abc import Iterable

from lottery_system.default_data import DEFAULT_PRIZES
from lottery_system.models import Prize


class PrizeManager:
    """Manages the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Load preset prizes. Presets whose names already exist are skipped.

        Returns a list of error messages (empty when everything loaded).
        """
        errors: list[str] = []
        existing = {prize.name for prize in self._prizes}
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            if name in existing:
                continue
            try:
                self.add_prize(name, quantity, list(avoid_groups), drawer)
            except ValueError as exc:
                errors.append(f"{name}: {exc}")
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: Iterable[str] | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        """Append a prize to the end of the lottery sequence.

        Raises ValueError for an empty name or a non-positive quantity.
        """
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("prize name must not be empty")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("quantity must be a positive integer")

        groups: list[str] = []
        for group in avoid_groups or []:
            text = str(group).strip()
            if text and text not in groups:
                groups.append(text)

        drawer = (associated_drawer or "").strip() or None

        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=groups,
            associated_drawer=drawer,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery order (a shallow copy of the list)."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes.

        order: 1-based current positions in the new order. It must be a
        permutation of 1..N. Returns True on success, False otherwise.
        """
        n = len(self._prizes)
        try:
            if sorted(order) != list(range(1, n + 1)):
                return False
        except TypeError:
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True
