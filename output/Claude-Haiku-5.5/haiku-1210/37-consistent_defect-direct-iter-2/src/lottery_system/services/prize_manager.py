"""Prize library management and ordering."""
from __future__ import annotations

from lottery_system.defaults import DEFAULT_PRIZES
from lottery_system.models import Prize, normalize


class PrizeManager:
    """Maintains the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for spec in DEFAULT_PRIZES:
            try:
                self.add_prize(
                    spec["name"],
                    spec["quantity"],
                    list(spec.get("avoid_groups", [])),
                    spec.get("associated_drawer"),
                )
            except ValueError as exc:
                errors.append(f"{spec['name']}: {exc}")
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        """Add a prize to the end of the sequence. Raises ValueError on bad input."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Quantity must be a positive integer.")
        key = normalize(clean_name)
        if any(normalize(prize.name) == key for prize in self._prizes):
            raise ValueError(f"A prize named '{clean_name}' already exists.")

        if isinstance(avoid_groups, str):
            avoid_groups = avoid_groups.split(",")
        groups: list[str] = []
        seen_groups: set[str] = set()
        for group in avoid_groups or []:
            text = str(group).strip()
            if text and normalize(text) not in seen_groups:
                seen_groups.add(normalize(text))
                groups.append(text)

        drawer = None
        if associated_drawer and str(associated_drawer).strip():
            drawer = str(associated_drawer).strip()

        self._prizes.append(
            Prize(
                name=clean_name,
                quantity=quantity,
                avoid_groups=groups,
                associated_drawer=drawer,
            )
        )

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery round order."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` contains 1-based current positions in the new order."""
        count = len(self._prizes)
        try:
            valid = sorted(order) == list(range(1, count + 1))
        except TypeError:
            return False
        if not valid:
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True
