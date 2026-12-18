"""Prize library management: presets, custom prizes, avoidance groups and ordering."""

from __future__ import annotations

from lottery_system.models import Prize


PRESET_PRIZES: list[tuple[str, int, str]] = [
    ("Third Prize - Movie Tickets", 5, "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, "Ma Jiaqi"),
]


class PrizeManager:
    """Keeps the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity, drawer in PRESET_PRIZES:
            try:
                self.add_prize(name, quantity, associated_drawer=drawer)
            except ValueError as exc:
                errors.append(f"Preset prize '{name}' skipped: {exc}")
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        """Add a prize to the end of the lottery sequence.

        Raises ValueError for an empty name, non-positive quantity or duplicate name.
        """
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name must not be empty.")
        if any(prize.name == clean_name for prize in self._prizes):
            raise ValueError(f"Prize '{clean_name}' already exists.")
        if quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")

        groups: list[str] = []
        for group in avoid_groups or []:
            cleaned = group.strip()
            if cleaned and cleaned not in groups:
                groups.append(cleaned)

        drawer = associated_drawer.strip() if associated_drawer else ""
        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=groups,
            associated_drawer=drawer or None,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return the prizes in current lottery order (a shallow copy of the list)."""
        return list(self._prizes)

    def update_avoid_groups(self, prize_name: str, groups: list[str]) -> bool:
        """Replace the avoidance groups of the named prize. Returns False if not found."""
        for prize in self._prizes:
            if prize.name == prize_name:
                cleaned: list[str] = []
                for group in groups:
                    value = group.strip()
                    if value and value not in cleaned:
                        cleaned.append(value)
                prize.avoid_groups = cleaned
                return True
        return False

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order holds 1-based current positions in the new order.

        Returns False unless order is a permutation of 1..n.
        """
        count = len(self._prizes)
        try:
            if sorted(order) != list(range(1, count + 1)):
                return False
        except TypeError:
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True
