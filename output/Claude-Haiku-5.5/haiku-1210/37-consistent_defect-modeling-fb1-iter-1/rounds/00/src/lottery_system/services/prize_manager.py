"""Prize library management."""

from __future__ import annotations

from lottery_system.models import CHEN_QIXIAN, JIN_DUO, MA_JIAQI, Prize


def _preset_prizes() -> list[Prize]:
    return [
        Prize(
            name="Third Prize - Movie Tickets",
            quantity=5,
            avoid_groups=[],
            associated_drawer=CHEN_QIXIAN,
            level=1,
            is_preset=True,
        ),
        Prize(
            name="Second Prize - Shopping Cards",
            quantity=3,
            avoid_groups=["Product Department"],
            associated_drawer=JIN_DUO,
            level=2,
            is_preset=True,
        ),
        Prize(
            name="First Prize - 1 Day Annual Leave",
            quantity=1,
            avoid_groups=[],
            associated_drawer=MA_JIAQI,
            level=3,
            is_preset=True,
        ),
    ]


class PrizeManager:
    """Manages the ordered prize library. Starts with no prizes."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prizes. Returns a list of error messages."""
        errors: list[str] = []
        existing = {prize.name for prize in self._prizes}
        for prize in _preset_prizes():
            if prize.name in existing:
                errors.append(f"Preset prize already exists and was skipped: {prize.name}")
                continue
            self._prizes.append(prize)
            existing.add(prize.name)
        return errors

    def add_prize(
        self,
        name,
        quantity,
        avoid_groups=None,
        associated_drawer=None,
    ) -> Prize:
        """Add a custom prize at the end of the sequence."""
        prize_name = (name or "").strip()
        if not prize_name:
            raise ValueError("prize name must not be empty")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("quantity must be a positive integer")
        if any(existing.name == prize_name for existing in self._prizes):
            raise ValueError(f"a prize named '{prize_name}' already exists")
        groups = [group.strip() for group in (avoid_groups or []) if group and group.strip()]
        drawer = associated_drawer.strip() if associated_drawer else None
        prize = Prize(
            name=prize_name,
            quantity=quantity,
            avoid_groups=groups,
            associated_drawer=drawer or None,
            level=0,
            is_preset=False,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in the current lottery sequence."""
        return list(self._prizes)

    def set_avoid_groups(self, position: int, groups) -> bool:
        """Set avoidance groups of the prize at 1-based position."""
        if not 1 <= position <= len(self._prizes):
            return False
        cleaned = [group.strip() for group in (groups or []) if group and group.strip()]
        self._prizes[position - 1].avoid_groups = cleaned
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order contains 1-based current positions in the new order."""
        n = len(self._prizes)
        try:
            if sorted(order) != list(range(1, n + 1)):
                return False
        except TypeError:
            return False
        self._prizes = [self._prizes[index - 1] for index in order]
        return True
