from lottery_system.default_data import DEFAULT_PRIZES
from lottery_system.models import Prize


def _clean_groups(groups: list[str] | None) -> list[str]:
    cleaned: list[str] = []
    for group in groups or []:
        text = (group or "").strip()
        if text and text.casefold() not in {g.casefold() for g in cleaned}:
            cleaned.append(text)
    return cleaned


class PrizeManager:
    """Manages the prize library and the lottery order of prizes."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Load the preset prize library. Returns a list of error messages."""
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
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        if any(p.name.casefold() == clean_name.casefold() for p in self._prizes):
            raise ValueError(f"Prize '{clean_name}' already exists.")
        drawer = (associated_drawer or "").strip() or None
        self._prizes.append(
            Prize(
                name=clean_name,
                quantity=quantity,
                avoid_groups=_clean_groups(avoid_groups),
                associated_drawer=drawer,
            )
        )

    def get_prizes(self) -> list[Prize]:
        return [
            Prize(
                name=p.name,
                quantity=p.quantity,
                avoid_groups=list(p.avoid_groups),
                associated_drawer=p.associated_drawer,
            )
            for p in self._prizes
        ]

    def set_avoid_groups(self, position: int, groups: list[str]) -> bool:
        """Set avoidance groups of the prize at 1-based position."""
        if not self._valid_position(position):
            return False
        self._prizes[position - 1].avoid_groups = _clean_groups(groups)
        return True

    def remove_prize(self, position: int) -> bool:
        """Remove the prize at 1-based position."""
        if not self._valid_position(position):
            return False
        del self._prizes[position - 1]
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order contains 1-based current positions in new order."""
        count = len(self._prizes)
        if not isinstance(order, list) or len(order) != count:
            return False
        if not all(isinstance(item, int) and not isinstance(item, bool) for item in order):
            return False
        if sorted(order) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[index - 1] for index in order]
        return True

    def _valid_position(self, position: int) -> bool:
        return (
            isinstance(position, int)
            and not isinstance(position, bool)
            and 1 <= position <= len(self._prizes)
        )
