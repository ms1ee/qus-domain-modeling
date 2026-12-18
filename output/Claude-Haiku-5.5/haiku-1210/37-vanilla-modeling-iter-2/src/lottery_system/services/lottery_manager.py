"""Lottery rule engine: eligibility filtering and drawing."""

import random
from typing import List

from lottery_system.models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    names_equal,
)


PROTECTION_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
FALLBACK_DRAWER = MA_JIAQI
HISTORY_LENGTH = 2


class LotteryManager:
    """Applies lottery rules and draws winners.

    Rules:
    - Previous winners are never drawn again (any prize).
    - Normal prizes exclude the prize's avoidance groups.
    - Prizes whose lottery person is Li Bin only exclude previous winners.
    - Cheng Ru Group protection: if the last two draws by Chen Qixian / Jin Duo
      contained no Cheng Ru Group member, a prize drawn by Ma Jiaqi is limited
      to Cheng Ru Group members (overriding avoidance groups).
    """

    def __init__(self, users: List[User]) -> None:
        self._users: List[User] = list(users)
        self._winner_names = set()
        self.last_two_draw_results: List[bool] = []

    @property
    def users(self) -> List[User]:
        return list(self._users)

    def is_previous_winner(self, user: User) -> bool:
        return user.name.strip().casefold() in self._winner_names

    def _is_cheng_fallback_active(self, prize: Prize) -> bool:
        if not names_equal(prize.associated_drawer, FALLBACK_DRAWER):
            return False
        history = self.last_two_draw_results
        return len(history) >= HISTORY_LENGTH and not any(history[-HISTORY_LENGTH:])

    def _get_eligible_pool(self, prize: Prize) -> List[User]:
        available = [u for u in self._users if not self.is_previous_winner(u)]
        if self._is_cheng_fallback_active(prize):
            return [u for u in available if names_equal(u.department, CHENG_RU_GROUP)]
        if names_equal(prize.associated_drawer, LI_BIN):
            return available
        avoid = {g.strip().casefold() for g in prize.avoid_groups}
        return [u for u in available if u.department.strip().casefold() not in avoid]

    def draw_one(self, prize: Prize):
        """Draw a single winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._winner_names.add(winner.name.strip().casefold())
        if any(names_equal(prize.associated_drawer, d) for d in PROTECTION_DRAWERS):
            self.last_two_draw_results.append(names_equal(winner.department, CHENG_RU_GROUP))
            del self.last_two_draw_results[:-HISTORY_LENGTH]
        return winner

    def describe_rules(self, prize: Prize) -> str:
        parts: List[str] = []
        if names_equal(prize.associated_drawer, LI_BIN):
            parts.append("Only previous winners are excluded (avoidance groups not applied).")
        else:
            parts.append("Previous winners are excluded.")
            if prize.avoid_groups:
                parts.append("Avoidance groups excluded: " + ", ".join(prize.avoid_groups) + ".")
        if self._is_cheng_fallback_active(prize):
            parts.append("Cheng Ru Group protection active: only Cheng Ru Group members are eligible.")
        return " ".join(parts)
