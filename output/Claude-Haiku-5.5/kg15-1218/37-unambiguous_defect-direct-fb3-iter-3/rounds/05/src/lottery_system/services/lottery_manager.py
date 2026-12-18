import random

from lottery_system.config import (
    CHENG_RU_GROUP,
    FALLBACK_SOURCE_PERSONS,
    FALLBACK_TARGET_PERSON,
    RELAXED_PERSON,
)
from lottery_system.models import Prize, User


def _normalize_group(name: str) -> str:
    return " ".join((name or "").split()).casefold()


_CHENG_RU_KEY = _normalize_group(CHENG_RU_GROUP)


def is_cheng_ru_department(department: str) -> bool:
    """Case-insensitive, whitespace-insensitive check for the Cheng Ru group."""
    return _normalize_group(department) == _CHENG_RU_KEY


class LotteryManager:
    """Lottery rule engine: filtering, fallback protection and anti-duplication."""

    def __init__(self, users):
        self._users: list[User] = list(users)
        self._winners: list[User] = []
        self._winner_names: set[str] = set()
        # Results of the most recent draws by Chen Qixian / Jin Duo.
        # True means the winner belonged to the Cheng Ru group.
        self.last_two_draw_results: list[bool] = []

    @property
    def winners(self) -> list[User]:
        return list(self._winners)

    def is_fallback_active(self) -> bool:
        """Fallback triggers when the last two source draws both had no Cheng Ru group member."""
        return len(self.last_two_draw_results) >= 2 and not any(self.last_two_draw_results[-2:])

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Compute the candidate pool for the given prize."""
        # Anti-duplication: previous winners are always excluded.
        available = [u for u in self._users if u.name not in self._winner_names]

        drawer = prize.associated_drawer
        # Fallback mechanism: force pool to Cheng Ru group, ignoring avoidance groups.
        if drawer == FALLBACK_TARGET_PERSON and self.is_fallback_active():
            return [u for u in available if is_cheng_ru_department(u.department)]

        # Special rule for Li Bin: relaxed filtering (avoidance groups not applied).
        if drawer == RELAXED_PERSON:
            return available

        avoid = {_normalize_group(g) for g in (prize.avoid_groups or [])}
        return [u for u in available if _normalize_group(u.department) not in avoid]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the candidate pool of a prize."""
        return self._get_eligible_pool(prize)

    def draw(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible candidate remains."""
        pool = self._get_eligible_pool(prize)
        winner = random.choice(pool) if pool else None
        if winner is not None:
            self._winners.append(winner)
            self._winner_names.add(winner.name)
        if prize.associated_drawer in FALLBACK_SOURCE_PERSONS:
            self._record_draw(winner is not None and is_cheng_ru_department(winner.department))
        return winner

    def _record_draw(self, hit_cheng_ru: bool) -> None:
        self.last_two_draw_results.append(hit_cheng_ru)
        if len(self.last_two_draw_results) > 2:
            self.last_two_draw_results = self.last_two_draw_results[-2:]
