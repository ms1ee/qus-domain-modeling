"""Lottery rule engine: eligibility filtering and winner drawing."""

from __future__ import annotations

import random

from ..models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
)


def _norm(text: str) -> str:
    return (text or "").strip().casefold()


class LotteryManager:
    """Applies lottery rules to draw winners from the participant list."""

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        self.last_two_draw_results: list[bool] = []
        self._rng = rng if rng is not None else random.Random()
        self._winner_keys: set[str] = set()

    # ------------------------------------------------------------------ helpers
    def is_winner(self, user: User) -> bool:
        """Return True if the user has already won a prize."""
        return _norm(user.name) in self._winner_keys

    @staticmethod
    def is_cheng_ru(user: User) -> bool:
        """Return True if the user belongs to the Cheng Ru group."""
        return _norm(user.department) == _norm(CHENG_RU_GROUP)

    def _fallback_active(self, prize: Prize) -> bool:
        """Cheng Ru protection: active when the last two Chen/Jin draws had no Cheng Ru winner."""
        if prize.associated_drawer != MA_JIAQI:
            return False
        if len(self.last_two_draw_results) < 2:
            return False
        return not any(self.last_two_draw_results[-2:])

    # --------------------------------------------------------------- filtering
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the pool of users eligible for the next draw of ``prize``.

        Rules:
        - Previous winners are always excluded.
        - Lottery person Li Bin: only previous winners are excluded.
        - Cheng Ru protection: if active for Ma Jiaqi's prize, only Cheng Ru
          members that have not yet won are eligible (even if Cheng Ru is an
          avoidance group).
        - Otherwise, members of avoidance groups are excluded from the primary
          pool. They only become eligible (drawn after other members) once the
          primary pool is exhausted.
        """
        available = [user for user in self.users if not self.is_winner(user)]

        if prize.associated_drawer == LI_BIN:
            return available

        if self._fallback_active(prize):
            forced = [user for user in available if self.is_cheng_ru(user)]
            if forced:
                return forced

        avoid = {_norm(group) for group in prize.avoid_groups if group and group.strip()}
        primary = [user for user in available if _norm(user.department) not in avoid]
        if primary:
            return primary
        return available

    # ----------------------------------------------------------------- drawing
    def draw_winner(self, prize: Prize) -> User | None:
        """Draw one winner for ``prize``. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._record_winner(winner, prize)
        return winner

    def _record_winner(self, user: User, prize: Prize) -> None:
        self.winners.append(user)
        self._winner_keys.add(_norm(user.name))
        if prize.associated_drawer in (CHEN_QIXIAN, JIN_DUO):
            self.last_two_draw_results.append(self.is_cheng_ru(user))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
