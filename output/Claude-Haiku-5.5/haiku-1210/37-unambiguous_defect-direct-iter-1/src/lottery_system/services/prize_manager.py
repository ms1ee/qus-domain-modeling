"""Prize library management, avoidance rules and ordering."""
from __future__ import annotations

from lottery_system.models import CHEN_QIXIAN, JIN_DUO, MA_JIAQI, Prize, normalize

DEFAULT_PRIZES: list[tuple[str, int, str | None]] = [
    ("Third Prize - Movie Tickets", 5, CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, MA_JIAQI),
]


class PrizeManager:
    """Maintains the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, [], drawer)
            except ValueError as exc:
                errors.append(str(exc))
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        """Add a prize at the end of the lottery sequence."""
        clean_name = " ".join(str(name or "").split())
        if not clean_name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")
        if any(normalize(prize.name) == normalize(clean_name) for prize in self._prizes):
            raise ValueError(f"Prize '{clean_name}' already exists.")
        groups = self._clean_groups(avoid_groups)
        drawer = " ".join(associated_drawer.split()) if associated_drawer else None
        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=groups,
            associated_drawer=drawer or None,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return the prizes in lottery sequence order (a shallow copy of the list)."""
        return list(self._prizes)

    def set_avoid_groups(self, name: str, avoid_groups: list[str]) -> bool:
        """Replace the avoidance groups of the prize with the given name."""
        for prize in self._prizes:
            if normalize(prize.name) == normalize(name):
                prize.avoid_groups = self._clean_groups(avoid_groups)
                return True
        return False

    def remove_prize(self, name: str) -> bool:
        """Remove the prize with the given name."""
        for index, prize in enumerate(self._prizes):
            if normalize(prize.name) == normalize(name):
                del self._prizes[index]
                return True
        return False

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` contains 1-based current positions in the new order.

        Returns False (and leaves the sequence unchanged) if `order` is not
        a permutation of 1..N.
        """
        try:
            positions = [int(item) for item in order]
        except (TypeError, ValueError):
            return False
        if sorted(positions) != list(range(1, len(self._prizes) + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in positions]
        return True

    @staticmethod
    def _clean_groups(groups: list[str] | None) -> list[str]:
        cleaned: list[str] = []
        for group in groups or []:
            text = " ".join(str(group).split())
            if text and normalize(text) not in {normalize(item) for item in cleaned}:
                cleaned.append(text)
        return cleaned
