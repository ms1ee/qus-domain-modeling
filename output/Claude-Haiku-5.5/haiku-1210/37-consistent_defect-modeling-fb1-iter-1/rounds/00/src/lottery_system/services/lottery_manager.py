"""Lottery rule engine."""

from __future__ import annotations

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
)

_TRACKED_DRAWERS = (CHEN_QIXIAN, JIN_DUO)


class LotteryManager:
    """Draws winners while applying the lottery rules.

    Rules:
    - Previous winners are always excluded (anti-duplication).
    - Members of the prize's avoidance groups stay eligible but are drawn only
      after all other members.
    - Lottery person "Li Bin" only triggers the previous-winner filter; avoidance
      groups are not applied.
    - Cheng Ru group protection: if the last two draws by Chen Qixian and Jin Duo
      both produced no Cheng Ru Group winner, the next draw by Ma Jiaqi is limited
      to Cheng Ru Group members.
    """

    def __init__(self, users) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self.last_two_draw_results: list[bool] = []

    @property
    def winner_names(self) -> frozenset[str]:
        return frozenset(self._winner_names)

    def _is_fallback_active(self, drawer: str | None) -> bool:
        return (
            drawer == MA_JIAQI
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return eligible users ordered as: non-avoidance members, then avoidance members."""
        drawer = prize.associated_drawer
        avoid = set() if drawer == LI_BIN else set(prize.avoid_groups)
        candidates = [user for user in self._users if user.name not in self._winner_names]
        primary = [user for user in candidates if user.department not in avoid]
        secondary = [user for user in candidates if user.department in avoid]
        pool = primary + secondary

        if self._is_fallback_active(drawer):
            protected = [user for user in pool if user.department == CHENG_RU_GROUP]
            if protected:
                pool = protected
        return pool

    def draw_winner(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if nobody is eligible."""
        drawer = prize.associated_drawer
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        avoid = set() if drawer == LI_BIN else set(prize.avoid_groups)
        primary = [user for user in pool if user.department not in avoid]
        chosen = random.choice(primary or pool)

        self._winner_names.add(chosen.name)

        if drawer in _TRACKED_DRAWERS:
            self.last_two_draw_results.append(chosen.department == CHENG_RU_GROUP)
            if len(self.last_two_draw_results) > 2:
                self.last_two_draw_results.pop(0)
        elif drawer == MA_JIAQI:
            # The fallback trigger is consumed by the draw of the next lottery person.
            self.last_two_draw_results = []

        return chosen
