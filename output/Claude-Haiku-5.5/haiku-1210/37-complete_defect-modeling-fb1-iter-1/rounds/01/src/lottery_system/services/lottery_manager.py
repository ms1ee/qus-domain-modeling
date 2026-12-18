"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""

import random

from lottery_system.constants import (
    CHENG_RU_GROUP,
    FALLBACK_TARGET_DRAWER,
    FALLBACK_TRIGGER_DRAWERS,
    FALLBACK_WINDOW_SIZE,
    LI_BIN,
)
from lottery_system.models import Prize, User


def _norm(text: str | None) -> str:
    """Normalise a name for comparison: trim, collapse spaces, ignore case."""
    if text is None:
        return ""
    return " ".join(str(text).split()).casefold()


_CHENG_RU_KEY = _norm(CHENG_RU_GROUP)
_LI_BIN_KEY = _norm(LI_BIN)
_TARGET_KEY = _norm(FALLBACK_TARGET_DRAWER)
_TRIGGER_KEYS = {_norm(name) for name in FALLBACK_TRIGGER_DRAWERS}


def _is_cheng_ru(user: User) -> bool:
    return _norm(user.department) == _CHENG_RU_KEY


class LotteryManager:
    """Performs draws while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self._winner_names: set[str] = set()
        # Results (True = contained a Cheng Ru group member) of the most recent
        # draws made by the trigger lottery persons (Chen Qixian, Jin Duo).
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    def is_winner(self, user: User) -> bool:
        """Return True if the user has already won in any round."""
        return _norm(user.name) in self._winner_names

    def is_fallback_active(self) -> bool:
        """Fallback is active when the last two trigger results both lack Cheng Ru members."""
        return (
            len(self.last_two_draw_results) == FALLBACK_WINDOW_SIZE
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Build the list of users eligible for the given prize."""
        # Anti-duplication and basic filtering: exclude all previous winners.
        base = [user for user in self.users if _norm(user.name) not in self._winner_names]

        drawer_key = _norm(prize.associated_drawer)
        if drawer_key and drawer_key == _LI_BIN_KEY:
            # Special rule: only previous winners are filtered.
            return base

        if drawer_key and drawer_key == _TARGET_KEY and self.is_fallback_active():
            # Cheng Ru group protection overrides avoidance groups.
            return [user for user in base if _is_cheng_ru(user)]

        avoided = {_norm(group) for group in (prize.avoid_groups or [])}
        return [user for user in base if _norm(user.department) not in avoided]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if nobody is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        drawer_key = _norm(prize.associated_drawer)
        fallback_applied = (
            drawer_key == _TARGET_KEY and self.is_fallback_active()
        )

        winner = self._rng.choice(pool)
        self._winner_names.add(_norm(winner.name))

        if drawer_key in _TRIGGER_KEYS:
            self.last_two_draw_results.append(_is_cheng_ru(winner))
            del self.last_two_draw_results[:-FALLBACK_WINDOW_SIZE]
        elif fallback_applied:
            # The protection has been consumed by the target person's draw.
            self.last_two_draw_results.clear()

        return winner
