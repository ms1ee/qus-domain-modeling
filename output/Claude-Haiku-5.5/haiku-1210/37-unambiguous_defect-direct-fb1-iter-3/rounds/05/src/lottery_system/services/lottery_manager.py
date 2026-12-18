"""Lottery rule engine."""

import random

from lottery_system.constants import (
    CHENG_RU_GROUP,
    FALLBACK_TARGET_DRAWER,
    FALLBACK_TRIGGER_DRAWERS,
    LI_BIN,
)
from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager


def _norm(text: str | None) -> str:
    """Normalize names for comparison: trim, collapse whitespace, case-insensitive."""
    return " ".join((text or "").split()).casefold()


_CHENG_RU_KEY = _norm(CHENG_RU_GROUP)
_LI_BIN_KEY = _norm(LI_BIN)
_TARGET_KEY = _norm(FALLBACK_TARGET_DRAWER)
_TRIGGER_KEYS = {_norm(name) for name in FALLBACK_TRIGGER_DRAWERS}


def _is_cheng_ru(user: User) -> bool:
    return _norm(user.department) == _CHENG_RU_KEY


class LotteryManager:
    """Applies lottery rules and draws winners."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        # Results of the two most recent draws made for the Chen Qixian / Jin Duo
        # lottery persons: True if the drawn winner is a Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []
        # Normalized names of everyone who has already won (anti-duplication).
        self._winner_names: set[str] = set()
        self._rng = random.Random()

    @property
    def winners(self) -> list[User]:
        return [w.user for w in self.result_manager.winners]

    def is_fallback_active(self) -> bool:
        """Cheng Ru protection is active when the last two triggering draws
        both produced no Cheng Ru group member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [u for u in self.users if _norm(u.name) not in self._winner_names]
        drawer = _norm(prize.associated_drawer)

        if drawer == _TARGET_KEY and self.is_fallback_active():
            # Forced restriction; overrides avoidance groups.
            return [u for u in available if _is_cheng_ru(u)]

        if drawer == _LI_BIN_KEY:
            # Relaxed rules: avoidance groups are not applied.
            return available

        avoid = {_norm(group) for group in prize.avoid_groups}
        return [u for u in available if _norm(u.department) not in avoid]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the current eligible pool."""
        return self._get_eligible_pool(prize)

    def draw_next(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_names.add(_norm(winner.name))
        self.result_manager.add_winner(winner, prize)
        if _norm(prize.associated_drawer) in _TRIGGER_KEYS:
            self.last_two_draw_results.append(_is_cheng_ru(winner))
            del self.last_two_draw_results[:-2]
        return winner

    def finish_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Kept for compatibility. Fallback tracking is updated per draw in draw_next()."""
        return None
