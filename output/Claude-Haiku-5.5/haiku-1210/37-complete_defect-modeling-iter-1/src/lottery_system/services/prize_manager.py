"""Prize library management and prize ordering."""

from __future__ import annotations

from lottery_system.models import Prize

DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 5, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, [], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, [], "Li Bin"),
]


class PrizeManager:
    """Manages the ordered list of prizes for the event."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        existing = {prize.name for prize in self._prizes}
        for name, quantity, avoid, drawer in DEFAULT_PRIZES:
            if name in existing:
                errors.append(f"Prize already exists, skipped: {name}")
                continue
            self.add_prize(name, quantity, list(avoid), drawer)
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        """Append a prize to the end of the lottery sequence."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name must not be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")

        cleaned_groups: list[str] = []
        for group in avoid_groups or []:
            text = (group or "").strip()
            if text and text not in cleaned_groups:
                cleaned_groups.append(text)

        drawer = (associated_drawer or "").strip() or None

        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=cleaned_groups,
            associated_drawer=drawer,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery order (a copy of the list)."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` holds 1-based current positions in the new order."""
        try:
            positions = [int(item) for item in order]
        except (TypeError, ValueError):
            return False
        size = len(self._prizes)
        if sorted(positions) != list(range(1, size + 1)):
            return False
        self._prizes = [self._prizes[pos - 1] for pos in positions]
        return True
