"""Prize library management and prize ordering."""

from __future__ import annotations

from ..models import DRAWERS, Prize

DEFAULT_PRIZES: list[tuple[str, int]] = [
    ("Third Prize - Movie Tickets", 5),
    ("Second Prize - Shopping Cards", 3),
    ("First Prize - 1 Day Annual Leave", 1),
]


class PrizeManager:
    """Manages the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity in DEFAULT_PRIZES:
            if self._find(name) is not None:
                errors.append(f"Duplicate prize skipped: {name}")
                continue
            self._prizes.append(Prize(name, quantity, [], None))
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        """Add a prize to the end of the lottery sequence.

        Raises ValueError for invalid input.
        """
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name cannot be empty.")
        if self._find(clean_name) is not None:
            raise ValueError(f"Prize already exists: {clean_name}")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")

        groups = [group.strip() for group in (avoid_groups or []) if group and group.strip()]
        drawer = self._normalize_drawer(associated_drawer)

        prize = Prize(clean_name, quantity, groups, drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in the current lottery order."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes.

        ``order`` contains 1-based current positions in the desired new order.
        Returns False if ``order`` is not a permutation of all positions.
        """
        count = len(self._prizes)
        try:
            normalized = [int(item) for item in order]
        except (TypeError, ValueError):
            return False
        if sorted(normalized) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in normalized]
        return True

    def _find(self, name: str) -> Prize | None:
        key = name.strip().casefold()
        for prize in self._prizes:
            if prize.name.strip().casefold() == key:
                return prize
        return None

    @staticmethod
    def _normalize_drawer(drawer: str | None) -> str | None:
        if drawer is None:
            return None
        cleaned = drawer.strip()
        if not cleaned:
            return None
        for valid in DRAWERS:
            if valid.casefold() == cleaned.casefold():
                return valid
        raise ValueError(
            f"Unknown lottery person: {cleaned}. Valid options: {', '.join(DRAWERS)}"
        )
