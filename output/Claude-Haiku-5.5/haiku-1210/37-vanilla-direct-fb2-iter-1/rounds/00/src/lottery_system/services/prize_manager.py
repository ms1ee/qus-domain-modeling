"""Prize library management."""
from lottery_system.constants import DEFAULT_PRIZES
from lottery_system.models import Prize, normalize


class PrizeManager:
    """Manages the ordered list of prizes."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prizes. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity)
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
        """Append a prize. Raises ValueError on invalid input."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name cannot be empty.")
        if self._find_index(clean_name) is not None:
            raise ValueError(f"Prize '{clean_name}' already exists.")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError("Quantity must be a positive integer.")

        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=self._clean_groups(avoid_groups),
            associated_drawer=self._clean_drawer(associated_drawer),
        )
        self._prizes.append(prize)

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery order (a shallow copy of the list)."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` holds 1-based current positions in the new order.

        Returns False if `order` is not a permutation of 1..N.
        """
        n = len(self._prizes)
        try:
            is_permutation = sorted(order) == list(range(1, n + 1))
        except TypeError:
            return False
        if not is_permutation:
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True

    def set_avoid_groups(self, index: int, avoid_groups: list[str]) -> None:
        """Replace the avoidance groups of the prize at 0-based `index`."""
        prize = self._get(index)
        prize.avoid_groups = self._clean_groups(avoid_groups)

    def set_associated_drawer(self, index: int, drawer: str | None) -> None:
        """Set or clear the associated lottery person of the prize at 0-based `index`."""
        prize = self._get(index)
        prize.associated_drawer = self._clean_drawer(drawer)

    def _get(self, index: int) -> Prize:
        if not 0 <= index < len(self._prizes):
            raise IndexError("Prize index out of range.")
        return self._prizes[index]

    def _find_index(self, name: str) -> int | None:
        key = normalize(name)
        for i, prize in enumerate(self._prizes):
            if normalize(prize.name) == key:
                return i
        return None

    @staticmethod
    def _clean_groups(groups: list[str] | None) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for group in groups or []:
            text = " ".join(str(group).split())
            if text and normalize(text) not in seen:
                seen.add(normalize(text))
                cleaned.append(text)
        return cleaned

    @staticmethod
    def _clean_drawer(drawer: str | None) -> str | None:
        if drawer and drawer.strip():
            return drawer.strip()
        return None
