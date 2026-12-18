"""Lottery rule engine."""

from __future__ import annotations

import random

from lottery_system.constants import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
)
from lottery_system.models import Prize, User


_PROTECTED_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
_FALLBACK_DRAWER = MA_JIAQI


def _is_cheng_ru(user: User) -> bool:
    return user.department.strip().lower() == CHENG_RU_GROUP.lower()


class LotteryManager:
    """Executes lottery draws while applying all rule-engine constraints."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self._current_round: list[User] = []
        self._rng = random.SystemRandom()
        # Results (True = round contained a Cheng Ru group member) of the
        # most recent rounds drawn by Chen Qixian / Jin Duo (max 2 kept).
        self.last_two_draw_results: list[bool] = []

    # ------------------------------------------------------------------ queries
    def is_winner(self, user: User) -> bool:
        return user.name in self._winner_names

    def is_fallback_active(self) -> bool:
        """True when Cheng Ru protection must apply to Ma Jiaqi's rounds."""
        return (
            len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def eligible_candidates(self, prize: Prize) -> list[User]:
        """Public accessor for the eligible pool of a prize."""
        return self._get_eligible_pool(prize)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [u for u in self._users if u.name not in self._winner_names]
        drawer = prize.associated_drawer

        # Special rule: Li Bin only filters previous winners.
        if drawer == LI_BIN:
            return available

        # Fallback rule: Ma Jiaqi is forced to Cheng Ru group members.
        if drawer == _FALLBACK_DRAWER and self.is_fallback_active():
            forced = [u for u in available if _is_cheng_ru(u)]
            if forced:
                return forced

        avoid = {g.strip().lower() for g in prize.avoid_groups if g and g.strip()}

        # Avoidance groups: members remain eligible but are drawn only after
        # all other members have been exhausted.
        primary = [u for u in available if u.department.strip().lower() not in avoid]
        if primary:
            return primary
        return [u for u in available if u.department.strip().lower() in avoid]

    # ------------------------------------------------------------------ actions
    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None when no candidates remain."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_names.add(winner.name)
        self._current_round.append(winner)
        return winner

    def end_round(self, prize: Prize) -> list[User]:
        """Close the current round, update fallback state, and return the round's winners."""
        round_winners = list(self._current_round)
        if round_winners and prize.associated_drawer in _PROTECTED_DRAWERS:
            has_cheng_ru = any(_is_cheng_ru(u) for u in round_winners)
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        self._current_round = []
        return round_winners
