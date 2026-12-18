"""Prize library management."""

from __future__ import annotations

from lottery_system.models import Prize


class PrizeManager:
    """Manages the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns error messages (if any)."""
        defaults = [
            Prize("Third Prize - Movie Tickets", 5, [], "Chen Qixian"),
            Prize("Second Prize - Shopping Cards", 3, [], "Jin Duo"),
            Prize("First Prize - 1 Day Annual Leave", 1, [], "Ma Jiaqi"),
        ]
        errors: list[str] = []
        for prize in defaults:
            try:
                self.add_prize(
                    prize.name,
                    prize.quantity,
                    list(prize.avoid_groups),
                    prize.associated_drawer,
                )
            except ValueError as exc:
                errors.append(str(exc))
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        """Append a new prize. Raises ValueError on invalid input."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Quantity must be a positive integer.")
        if any(p.name.casefold() == name.casefold() for p in self._prizes):
            raise ValueError(f"Duplicate prize name: '{name}'")

        groups: list[str] = []
        for group in avoid_groups or []:
            group = group.strip()
            if group and group not in groups:
                groups.append(group)

        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None
        self._prizes.append(Prize(name=name, quantity=quantity, avoid_groups=groups, associated_drawer=drawer))

    def get_prizes(self) -> list[Prize]:
        """Return prizes in the current lottery sequence."""
        return list(self._prizes)

    def set_avoid_groups(self, index: int, groups: list[str]) -> bool:
        """Set avoidance groups of the prize at 0-based index."""
        if not 0 <= index < len(self._prizes):
            return False
        cleaned: list[str] = []
        for group in groups:
            group = group.strip()
            if group and group not in cleaned:
                cleaned.append(group)
        self._prizes[index].avoid_groups = cleaned
        return True

    def set_associated_drawer(self, index: int, drawer: str | None) -> bool:
        """Set the associated lottery person of the prize at 0-based index."""
        if not 0 <= index < len(self._prizes):
            return False
        cleaned = drawer.strip() if drawer and drawer.strip() else None
        self._prizes[index].associated_drawer = cleaned
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. ``order`` holds 1-based current positions in the new order."""
        count = len(self._prizes)
        if not isinstance(order, list) or len(order) != count:
            return False
        if not all(isinstance(item, int) and not isinstance(item, bool) for item in order):
            return False
        if sorted(order) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True
