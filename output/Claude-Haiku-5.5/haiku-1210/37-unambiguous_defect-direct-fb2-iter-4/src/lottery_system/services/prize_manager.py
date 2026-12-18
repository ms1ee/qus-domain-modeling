"""Prize library management and prize ordering."""

from lottery_system.models import Prize, normalize_text

DEFAULT_PRIZES = [
    Prize("Third Prize - Movie Tickets", 5, [], "Chen Qixian"),
    Prize("Second Prize - Shopping Cards", 3, [], "Jin Duo"),
    Prize("First Prize - 1 Day Annual Leave", 2, [], "Ma Jiaqi"),
]


class PrizeManager:
    """Manages the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns error messages for skipped prizes."""
        errors: list[str] = []
        for template in DEFAULT_PRIZES:
            if self._find_index(template.name) is not None:
                errors.append(f"Prize already exists, skipped: {template.name}")
                continue
            self.add_prize(
                template.name,
                template.quantity,
                list(template.avoid_groups),
                template.associated_drawer,
            )
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        """Append a new prize. Raises ValueError on invalid input."""
        name = (name or "").strip()
        if not name:
            raise ValueError("prize name cannot be empty")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("quantity must be a positive integer")
        if self._find_index(name) is not None:
            raise ValueError(f"prize '{name}' already exists")

        groups: list[str] = []
        for group in avoid_groups or []:
            cleaned = str(group).strip()
            if cleaned and cleaned not in groups:
                groups.append(cleaned)

        drawer = (associated_drawer or "").strip() or None
        self._prizes.append(Prize(name, quantity, groups, drawer))

    def get_prizes(self) -> list[Prize]:
        """Return the prizes in current lottery order."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` contains 1-based current positions in the new order."""
        count = len(self._prizes)
        try:
            if sorted(order) != list(range(1, count + 1)):
                return False
        except TypeError:
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True

    def _find_index(self, name: str) -> int | None:
        target = normalize_text(name)
        for index, prize in enumerate(self._prizes):
            if normalize_text(prize.name) == target:
                return index
        return None
