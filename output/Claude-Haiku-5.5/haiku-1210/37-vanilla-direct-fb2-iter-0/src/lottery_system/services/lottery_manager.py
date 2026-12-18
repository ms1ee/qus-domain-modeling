"""Lottery rule engine: eligibility filtering, drawing and fallback protection."""
from __future__ import annotations

import random

from lottery_system.constants import (
    CHENG_RU_GROUP,
    FALLBACK_TRIGGER_DRAWERS,
    LI_BIN,
    MA_JIAQI,
)
from lottery_system.models import Prize, User


def _norm(value: str | None) -> str:
    """Normalize names for comparison (case-insensitive, whitespace-tolerant)."""
    return " ".join((value or "").split()).casefold()


_CHENG_RU_KEY = _norm(CHENG_RU_GROUP)
_MA_JIAQI_KEY = _norm(MA_JIAQI)
_LI_BIN_KEY = _norm(LI_BIN)
_TRIGGER_KEYS = {_norm(d) for d in FALLBACK_TRIGGER_DRAWERS}


def _is_cheng_ru(user: User) -> bool:
    return _norm(user.department) == _CHENG_RU_KEY


class LotteryManager:
    """Runs draws while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self.winners: list[User] = []
        # Each entry records whether a draw result of Chen Qixian / Jin Duo
        # contained a Cheng Ru group member. Only the last two entries are kept.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    def _winner_names(self) -> set[str]:
        return {_norm(u.name) for u in self.winners}

    def _fallback_active(self) -> bool:
        """Cheng Ru protection: last two results (Chen Qixian / Jin Duo) both lacked Cheng Ru members."""
        return len(self.last_two_draw_results) >= 2 and not any(
            self.last_two_draw_results[-2:]
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        taken = self._winner_names()
        base = [u for u in self._users if _norm(u.name) not in taken]
        drawer = _norm(prize.associated_drawer)

        if drawer == _MA_JIAQI_KEY and self._fallback_active():
            return [u for u in base if _is_cheng_ru(u)]

        if drawer == _LI_BIN_KEY:
            return base

        avoided = {_norm(g) for g in prize.avoid_groups}
        return [u for u in base if _norm(u.department) not in avoided]

    def available_count(self, prize: Prize) -> int:
        """Number of candidates currently eligible for the prize."""
        return len(self._get_eligible_pool(prize))

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner from the eligible pool; returns None if no candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self.winners.append(winner)
        if _norm(prize.associated_drawer) in _TRIGGER_KEYS:
            self.last_two_draw_results.append(_is_cheng_ru(winner))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner

    def finish_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Finish a round; Ma Jiaqi's round consumes the fallback protection window."""
        if _norm(prize.associated_drawer) == _MA_JIAQI_KEY:
            self.last_two_draw_results = []
