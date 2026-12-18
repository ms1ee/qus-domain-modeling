"""Prize library management and ordering."""

from __future__ import annotations

from lottery_system import data
from lottery_system.models import Prize


class PrizeManager:
    """Manages the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        errors: list[str] = []
        for spec in data.DEFAULT_PRIZES:
            try:
                self.add_prize(
                    name=spec["name"],
                    quantity=spec["quantity"],
                    avoid_groups=list(spec.get("avoid_groups", [])),
                    associated_drawer=spec.get("associated_drawer"),
                )
            except ValueError as exc:
                errors.append(f"Prize '{spec['name']}': {exc}")
        return errors

    def add_prize(
        self,
        name,
        quantity,
        avoid_groups=None,
        associated_drawer=None,
    ) -> Prize:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Quantity must be a positive integer.")
        if any(prize.name == clean_name for prize in self._prizes):
            raise ValueError(f"Prize '{clean_name}' already exists.")

        groups = [g.strip() for g in (avoid_groups or []) if g and g.strip()]
        unique_groups = list(dict.fromkeys(groups))
        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None

        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=unique_groups,
            associated_drawer=drawer,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` holds 1-based current positions in the new order."""
        n = len(self._prizes)
        try:
            indexes = [int(x) for x in order]
        except (TypeError, ValueError):
            return False
        if sorted(indexes) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in indexes]
        return True
