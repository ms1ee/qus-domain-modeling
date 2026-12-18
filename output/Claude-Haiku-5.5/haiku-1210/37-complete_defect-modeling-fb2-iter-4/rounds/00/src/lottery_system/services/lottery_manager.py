"""Lottery rule engine: eligibility filtering and winner drawing."""

from __future__ import annotations

import random

from lottery_system.config import CHEN_QIXIAN, CHENG_RU_GROUP, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User, same_text

RESULT_RECORDING_DRAWERS: tuple[str, ...] = (CHEN_QIXIAN, JIN_DUO)


class LotteryManager:
    """Applies lottery rules and draws winners for each prize."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        self._winner_names: set[str] = set()
        # True means the draw by Chen Qixian / Jin Duo produced a Cheng Ru Group member.
        self.last_two_draw_results: list[bool] = []

    def is_previous_winner(self, user: User) -> bool:
        """Anti-duplication check: whether the user has already won."""
        return user.name.strip().casefold() in self._winner_names

    def is_fallback_active(self, prize: Prize) -> bool:
        """Cheng Ru Group protection applies to Ma Jiaqi's draws when the two
        most recent Chen Qixian / Jin Duo results contain no Cheng Ru Group member."""
        drawer = prize.associated_drawer
        if not drawer or not same_text(drawer, MA_JIAQI):
            return False
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        pool = [user for user in self.users if not self.is_previous_winner(user)]

        drawer = prize.associated_drawer
        if drawer and same_text(drawer, LI_BIN):
            # Special rule: only previous winners are filtered.
            return pool

        if self.is_fallback_active(prize):
            protected = [user for user in pool if same_text(user.department, CHENG_RU_GROUP)]
            if protected:
                # Protection overrides avoidance groups.
                return protected

        avoided = {group.strip().casefold() for group in prize.avoid_groups}
        return [user for user in pool if user.department.strip().casefold() not in avoided]

    def draw_winner(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = random.choice(pool)
        self.winners.append(winner)
        self._winner_names.add(winner.name.strip().casefold())

        drawer = prize.associated_drawer
        if drawer and any(same_text(drawer, name) for name in RESULT_RECORDING_DRAWERS):
            self.last_two_draw_results.append(same_text(winner.department, CHENG_RU_GROUP))
            self.last_two_draw_results = self.last_two_draw_results[-2:]

        return winner
