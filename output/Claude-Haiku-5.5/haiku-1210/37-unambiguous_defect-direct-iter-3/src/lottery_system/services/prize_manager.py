"""Prize library management."""

from __future__ import annotations

from lottery_system.models import Prize, normalize_text


class PrizeManager:
    """Maintains the ordered list of prizes for the lottery."""

    PRESET_PRIZES: list[tuple[str, int]] = [
        ("Third Prize - Movie Tickets", 5),
        ("Second Prize - Shopping Cards", 3),
        ("First Prize - 1 Day Annual Leave", 1),
    ]

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity in self.PRESET_PRIZES:
            try:
                self.add_prize(name, quantity)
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
        """Append a prize to the end of the lottery sequence.

        Raises ValueError for an empty name, a non-positive quantity or a duplicate name.
        """
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name must not be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError(f"Prize '{clean_name}': quantity must be a positive integer.")
        key = normalize_text(clean_name)
        if any(normalize_text(prize.name) == key for prize in self._prizes):
            raise ValueError(f"Prize '{clean_name}' already exists.")
        groups = [group.strip() for group in (avoid_groups or []) if group and group.strip()]
        drawer = (associated_drawer or "").strip() or None
        self._prizes.append(
            Prize(
                name=clean_name,
                quantity=quantity,
                avoid_groups=groups,
                associated_drawer=drawer,
            )
        )

    def get_prizes(self) -> list[Prize]:
        """Return prizes in the current lottery order."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes using 1-based current positions in the new order.

        Returns False if the order is not a permutation of 1..N.
        """
        count = len(self._prizes)
        try:
            is_permutation = sorted(order) == list(range(1, count + 1))
        except TypeError:
            return False
        if not is_permutation:
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True
