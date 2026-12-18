"""Prize library management: presets, custom prizes, avoidance groups and ordering."""
from lottery_system.config import DEFAULT_PRIZES
from lottery_system.models import Prize, normalize


class PrizeManager:
    """Manages the ordered list of prizes."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns error messages, if any."""
        errors: list[str] = []
        for item in DEFAULT_PRIZES:
            try:
                self.add_prize(
                    item["name"],
                    item["quantity"],
                    list(item["avoid_groups"]),
                    item["associated_drawer"],
                )
            except ValueError as exc:
                errors.append(str(exc))
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        """Add a prize at the end of the sequence. Raises ValueError on invalid input."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name cannot be empty.")
        if self._find_index(clean_name) is not None:
            raise ValueError(f"Prize '{clean_name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")

        groups = list(dict.fromkeys(
            group.strip() for group in (avoid_groups or []) if group and group.strip()
        ))
        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None
        prize = Prize(name=clean_name, quantity=quantity, avoid_groups=groups,
                      associated_drawer=drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in the current lottery sequence."""
        return list(self._prizes)

    def set_avoid_groups(self, index: int, groups: list[str]) -> bool:
        """Set avoidance groups for the prize at 0-based index."""
        if not 0 <= index < len(self._prizes):
            return False
        self._prizes[index].avoid_groups = list(dict.fromkeys(
            group.strip() for group in groups if group and group.strip()
        ))
        return True

    def set_associated_drawer(self, index: int, drawer: str | None) -> bool:
        """Set the associated lottery person for the prize at 0-based index."""
        if not 0 <= index < len(self._prizes):
            return False
        self._prizes[index].associated_drawer = drawer.strip() if drawer and drawer.strip() else None
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` holds 1-based current positions in the new order."""
        n = len(self._prizes)
        if not isinstance(order, list) or len(order) != n:
            return False
        if not all(isinstance(x, int) and not isinstance(x, bool) for x in order):
            return False
        if sorted(order) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True

    def _find_index(self, name: str) -> int | None:
        target = normalize(name)
        for index, prize in enumerate(self._prizes):
            if normalize(prize.name) == target:
                return index
        return None
