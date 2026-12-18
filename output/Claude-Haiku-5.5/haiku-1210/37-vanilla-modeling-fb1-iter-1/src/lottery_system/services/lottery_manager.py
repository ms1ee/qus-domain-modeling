"""Lottery rule engine."""

import random

from lottery_system.constants import (
    CHENG_RU_GROUP,
    FALLBACK_TARGET_PERSON,
    FALLBACK_TRIGGER_PERSONS,
    LI_BIN,
    normalize_group,
)
from lottery_system.models import Prize, User


_CHENG_RU_KEY = normalize_group(CHENG_RU_GROUP)


def _is_cheng_ru(user: User) -> bool:
    return normalize_group(user.department) == _CHENG_RU_KEY


class LotteryManager:
    """Applies lottery rules and performs draws for each prize."""

    def __init__(self, users):
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        self._winner_names: set[str] = set()
        # Results of recent draws by Chen Qixian / Jin Duo: True if the winner
        # belongs to the Cheng Ru group. Only the last two are kept.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.SystemRandom()

    def is_winner(self, user: User) -> bool:
        return user.name in self._winner_names

    def _available_users(self) -> list[User]:
        return [u for u in self.users if u.name not in self._winner_names]

    def _is_fallback_active(self, prize: Prize) -> bool:
        if prize.associated_drawer != FALLBACK_TARGET_PERSON:
            return False
        if len(self.last_two_draw_results) != 2:
            return False
        return not any(self.last_two_draw_results)

    def _fallback_applies(self, prize: Prize, available: list[User]) -> bool:
        return self._is_fallback_active(prize) and any(
            _is_cheng_ru(u) for u in available
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = self._available_users()
        if self._fallback_applies(prize, available):
            return [u for u in available if _is_cheng_ru(u)]
        if prize.associated_drawer == LI_BIN:
            return available
        avoid = {normalize_group(g) for g in (prize.avoid_groups or [])}
        return [u for u in available if normalize_group(u.department) not in avoid]

    def draw(self, prize: Prize):
        """Draw one winner for the prize. Returns the User or None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = self._rng.choice(pool)

        # Only draws by Chen Qixian / Jin Duo feed the fallback condition.
        # Ma Jiaqi's draws do not change those results, so the fallback stays
        # in effect while the condition holds.
        if prize.associated_drawer in FALLBACK_TRIGGER_PERSONS:
            self.last_two_draw_results = (
                self.last_two_draw_results + [_is_cheng_ru(winner)]
            )[-2:]

        self.winners.append(winner)
        self._winner_names.add(winner.name)
        return winner
