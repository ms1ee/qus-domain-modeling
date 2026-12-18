"""Prize library management."""

from lottery_system.default_data import DEFAULT_PRIZES
from lottery_system.models import Prize


class PrizeManager:
    """Manages the prize library and round order."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prizes. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, list(avoid_groups), drawer)
            except ValueError as exc:
                errors.append(f"{name}: {exc}")
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | str | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        """Add a prize to the end of the lottery sequence."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name must not be empty.")
        if any(prize.name == clean_name for prize in self._prizes):
            raise ValueError(f"Prize '{clean_name}' already exists.")

        clean_quantity = self._normalize_quantity(quantity)
        clean_groups = self._normalize_groups(avoid_groups)
        clean_drawer = self._normalize_drawer(associated_drawer)

        prize = Prize(
            name=clean_name,
            quantity=clean_quantity,
            avoid_groups=clean_groups,
            associated_drawer=clean_drawer,
        )
        self._prizes.append(prize)
        return prize

    def set_avoid_groups(self, name: str, avoid_groups: list[str] | str | None) -> bool:
        """Replace the avoidance groups of an existing prize."""
        for prize in self._prizes:
            if prize.name == name:
                prize.avoid_groups = self._normalize_groups(avoid_groups)
                return True
        return False

    def get_prizes(self) -> list[Prize]:
        """Return the prizes in current lottery order."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes.

        `order` contains 1-based current positions in the new order, e.g.
        [2, 1, 3] moves the second prize to the front. Must be a permutation.
        """
        if not isinstance(order, (list, tuple)):
            return False
        count = len(self._prizes)
        if len(order) != count:
            return False
        if any(isinstance(item, bool) or not isinstance(item, int) for item in order):
            return False
        if sorted(order) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True

    @staticmethod
    def _normalize_quantity(quantity: object) -> int:
        try:
            value = int(str(quantity).strip()) if isinstance(quantity, str) else int(quantity)
        except (TypeError, ValueError):
            raise ValueError("Quantity must be an integer.")
        if value < 1:
            raise ValueError("Quantity must be at least 1.")
        return value

    @staticmethod
    def _normalize_groups(avoid_groups: list[str] | str | None) -> list[str]:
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

    @staticmethod
    def _normalize_drawer(associated_drawer: str | None) -> str | None:
        if associated_drawer is None:
            return None
        drawer = str(associated_drawer).strip()
        return drawer or None
