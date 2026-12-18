"""Lottery rule engine and draw execution."""

from __future__ import annotations

import random

from lottery_system.constants import CHEN_QIXIAN, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager, Winner
from lottery_system.utils import is_cheng_ru_member, normalize


class LotteryManager:
    def __init__(self, users):
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        # Cheng Ru membership flags of the most recent draws made by
        # Chen Qixian / Jin Duo (True = winner was a Cheng Ru group member).
        self.last_two_draw_results: list[bool] = []

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _is_drawer(prize: Prize, person: str) -> bool:
        return (
            prize.associated_drawer is not None
            and normalize(prize.associated_drawer) == normalize(person)
        )

    def _fallback_active(self, prize: Prize) -> bool:
        """Cheng Ru protection: Ma Jiaqi's prize is restricted when the two
        preceding Chen Qixian / Jin Duo draws contained no Cheng Ru member."""
        return (
            self._is_drawer(prize, MA_JIAQI)
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def is_fallback_active(self, prize: Prize) -> bool:
        return self._fallback_active(prize)

    # ---------------------------------------------------------- rule engine
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        # Basic filtering: exclude every previous winner (no exceptions).
        candidates = [u for u in self.users if not self.result_manager.has_won(u)]

        # Fallback mechanism: force the pool to Cheng Ru group members,
        # even if that group is an avoidance group of this prize.
        if self._fallback_active(prize):
            protected = [u for u in candidates if is_cheng_ru_member(u)]
            if protected:
                return protected

        # Special rule: Li Bin only filters previous winners.
        if self._is_drawer(prize, LI_BIN):
            return candidates

        # Avoidance groups: members remain eligible but are drawn after
        # all other members, so they are only returned once others run out.
        avoid = {normalize(g) for g in prize.avoid_groups}
        primary = [u for u in candidates if normalize(u.department) not in avoid]
        if primary:
            return primary
        return candidates

    def _record_draw(self, prize: Prize, user: User) -> None:
        if self._is_drawer(prize, CHEN_QIXIAN) or self._is_drawer(prize, JIN_DUO):
            self.last_two_draw_results.append(is_cheng_ru_member(user))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif self._is_drawer(prize, MA_JIAQI):
            # The fallback protection is consumed by Ma Jiaqi's draw.
            self.last_two_draw_results = []

    # ------------------------------------------------------------- drawing
    def draw_winner(self, prize: Prize) -> Winner | None:
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = random.choice(pool)
        winner = self.result_manager.add_winner(user, prize)
        self._record_draw(prize, user)
        return winner
