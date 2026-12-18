"""Prize library management and lottery order control."""

from typing import List, Optional, Sequence

from lottery_system.default_data import DEFAULT_PRIZES
from lottery_system.models import Prize


class PrizeManager:
    """Maintains the ordered list of prizes for a lottery."""

    def __init__(self) -> None:
        self._prizes: List[Prize] = []

    def _find(self, name: str) -> Optional[Prize]:
        key = name.strip().casefold()
        for prize in self._prizes:
            if prize.name.strip().casefold() == key:
                return prize
        return None

    def load_default_prizes(self) -> List[str]:
        """Load the preset prize library. Returns a list of error messages."""
        errors: List[str] = []
        for name, quantity, avoid, drawer in DEFAULT_PRIZES:
            if self._find(name) is not None:
                errors.append(f"Prize already exists and was skipped: {name}")
                continue
            self._prizes.append(Prize(name, quantity, list(avoid), drawer))
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: Optional[Sequence[str]] = None,
        associated_drawer: Optional[str] = None,
    ) -> Prize:
        """Add a custom prize at the end of the lottery order."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        if self._find(clean_name) is not None:
            raise ValueError(f"A prize named '{clean_name}' already exists.")

        groups: List[str] = []
        for group in avoid_groups or []:
            cleaned = (group or "").strip()
            if cleaned and cleaned not in groups:
                groups.append(cleaned)

        drawer = (associated_drawer or "").strip() or None
        prize = Prize(clean_name, quantity, groups, drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> List[Prize]:
        """Return prizes in the current lottery round order."""
        return list(self._prizes)

    def reorder_prizes(self, order: List[int]) -> bool:
        """Reorder prizes. `order` holds 1-based current positions in the new order."""
        total = len(self._prizes)
        try:
            positions = [int(item) for item in order]
        except (TypeError, ValueError):
            return False
        if sorted(positions) != list(range(1, total + 1)):
            return False
        self._prizes = [self._prizes[pos - 1] for pos in positions]
        return True
