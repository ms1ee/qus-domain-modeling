"""Lottery rule engine: eligibility filtering, avoidance, special rules and fallback."""
from __future__ import annotations

import random

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru Group"
SPECIAL_DRAWER = "Li Bin"
FALLBACK_SOURCE_DRAWERS = ("Chen Qixian", "Jin Duo")
FALLBACK_TARGET_DRAWER = "Ma Jiaqi"


def _key(text: str | None) -> str:
    return (text or "").strip().casefold()


class LotteryManager:
    """Performs draws while enforcing all lottery rules."""

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        # Whether each of the most recent draws by Chen Qixian / Jin Duo contained a Cheng Ru Group member
        self.last_two_draw_results: list[bool] = []
        self._winner_keys: set[str] = set()
        self._rng = rng if rng is not None else random.Random()

    def has_won(self, user: User) -> bool:
        """Anti-duplication check: a person can win at most once regardless of prize."""
        return _key(user.name) in self._winner_keys

    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return _key(user.department) == _key(CHENG_RU_GROUP)

    def _fallback_active(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _is_forced_cheng_ru(self, prize: Prize) -> bool:
        return _key(prize.associated_drawer) == _key(FALLBACK_TARGET_DRAWER) and self._fallback_active()

    def _is_special(self, prize: Prize) -> bool:
        return _key(prize.associated_drawer) == _key(SPECIAL_DRAWER)

    def _avoided_members(self, prize: Prize) -> list[User]:
        """Available members of avoidance groups (drawn only after all other members)."""
        if self._is_special(prize) or self._is_forced_cheng_ru(prize):
            return []
        avoid = {_key(g) for g in prize.avoid_groups}
        return [u for u in self.users if not self.has_won(u) and _key(u.department) in avoid]

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return users eligible for the prize's next draw.

        - Previous winners are always excluded.
        - Fallback: when Ma Jiaqi's pool is forced, only Cheng Ru Group members are eligible.
        - Special rule (Li Bin): only previous winners are filtered; avoidance groups are not applied.
        - Otherwise members of the prize's avoidance groups are excluded from the pool.
        """
        available = [u for u in self.users if not self.has_won(u)]

        if self._is_forced_cheng_ru(prize):
            protected = [u for u in available if self._is_cheng_ru(u)]
            if protected:
                return protected

        if self._is_special(prize):
            return available

        avoid = {_key(g) for g in prize.avoid_groups}
        return [u for u in available if _key(u.department) not in avoid]

    def draw(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None when no eligible person remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            # Last resort: avoidance-group members are drawn after all other members
            pool = self._avoided_members(prize)
        if not pool:
            return None

        winner = self._rng.choice(pool)
        self._winner_keys.add(_key(winner.name))
        self.winners.append(winner)

        drawer = _key(prize.associated_drawer)
        if drawer in {_key(name) for name in FALLBACK_SOURCE_DRAWERS}:
            self.last_two_draw_results.append(self._is_cheng_ru(winner))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner
