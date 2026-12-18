"""Prize library management, avoidance rules and ordering."""

from __future__ import annotations

from lottery_system.models import Prize

DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 10, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 5, [], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 2, [], "Ma Jiaqi"),
    ("Technology Department Exclusive Coupon", 3, ["Product Department"], "Jin Duo"),
]


class PrizeManager:
    """Manages the ordered prize library of the event."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prizes. Returns a list of error messages (may be empty)."""
        errors: list[str] = []
        existing = {prize.name for prize in self._prizes}
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            if name in existing:
                continue
            try:
                self.add_prize(
                    name,
                    quantity,
                    avoid_groups=list(avoid_groups),
                    associated_drawer=drawer,
                    is_preset=True,
                )
            except ValueError as exc:
                errors.append(f"Preset prize '{name}' error: {exc}")
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
        is_preset: bool = False,
    ) -> Prize:
        """Add a prize at the end of the current sequence."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("prize name must not be empty")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("prize quantity must be a positive integer")
        if any(prize.name == clean_name for prize in self._prizes):
            raise ValueError(f"prize '{clean_name}' already exists")

        groups: list[str] = []
        for group in avoid_groups or []:
            cleaned = str(group).strip()
            if cleaned and cleaned not in groups:
                groups.append(cleaned)

        drawer = associated_drawer.strip() if associated_drawer else None
        if not drawer:
            drawer = None

        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=groups,
            associated_drawer=drawer,
            is_preset=is_preset,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return the prizes in the current lottery sequence."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. ``order`` holds 1-based current positions in the new order."""
        n = len(self._prizes)
        try:
            normalized = [int(item) for item in order]
        except (TypeError, ValueError):
            return False
        if len(normalized) != n or sorted(normalized) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in normalized]
        return True
