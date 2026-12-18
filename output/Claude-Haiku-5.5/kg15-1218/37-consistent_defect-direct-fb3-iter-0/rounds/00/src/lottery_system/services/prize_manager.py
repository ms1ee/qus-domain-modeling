"""Prize library management, avoidance groups and ordering."""

from __future__ import annotations

from lottery_system.models import Prize

DEFAULT_PRIZES: list[tuple[str, int]] = [
    ("Third Prize - Movie Tickets", 10),
    ("Second Prize - Shopping Cards", 5),
    ("First Prize - 1 Day Annual Leave", 2),
]


def _normalize_groups(avoid_groups) -> list[str]:
    """Normalize avoid groups from a list or a comma-separated string."""
    if avoid_groups is None:
        return []
    if isinstance(avoid_groups, str):
        items = avoid_groups.split(",")
    else:
        items = list(avoid_groups)
    result: list[str] = []
    for item in items:
        group = str(item).strip()
        if group and group not in result:
            result.append(group)
    return result


class PrizeManager:
    """Maintains the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity)
            except ValueError as exc:
                errors.append(f"{name}: {exc}")
        return errors

    def add_prize(
        self,
        name,
        quantity,
        avoid_groups=None,
        associated_drawer=None,
    ) -> Prize:
        """Add a prize to the end of the lottery sequence."""
        prize_name = (name or "").strip()
        if not prize_name:
            raise ValueError("Prize name cannot be empty.")
        if any(prize.name == prize_name for prize in self._prizes):
            raise ValueError(f"Prize '{prize_name}' already exists.")
        try:
            prize_quantity = int(quantity)
        except (TypeError, ValueError):
            raise ValueError("Quantity must be an integer.") from None
        if prize_quantity < 1:
            raise ValueError("Quantity must be at least 1.")

        drawer = None
        if associated_drawer is not None and str(associated_drawer).strip():
            drawer = str(associated_drawer).strip()

        prize = Prize(
            name=prize_name,
            quantity=prize_quantity,
            avoid_groups=_normalize_groups(avoid_groups),
            associated_drawer=drawer,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery sequence."""
        return list(self._prizes)

    def update_avoid_groups(self, prize_name: str, avoid_groups) -> bool:
        """Replace the avoidance groups of the named prize."""
        for prize in self._prizes:
            if prize.name == prize_name:
                prize.avoid_groups = _normalize_groups(avoid_groups)
                return True
        return False

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order holds 1-based current positions in new order."""
        count = len(self._prizes)
        try:
            indices = [int(item) for item in order]
        except (TypeError, ValueError):
            return False
        if sorted(indices) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[index - 1] for index in indices]
        return True
