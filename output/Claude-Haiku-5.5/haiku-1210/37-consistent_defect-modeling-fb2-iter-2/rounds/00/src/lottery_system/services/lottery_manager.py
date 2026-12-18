"""Lottery rule engine: eligibility filtering, avoidance and fallback rules."""
from __future__ import annotations

import random

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
FALLBACK_TRIGGER_DRAWERS = (CHEN_QIXIAN, JIN_DUO)


def same_text(first: str, second: str) -> bool:
    """Case-insensitive comparison ignoring surrounding whitespace."""
    return first.strip().casefold() == second.strip().casefold()


def is_cheng_ru_member(user: User) -> bool:
    return same_text(user.department, CHENG_RU_GROUP)


class LotteryManager:
    """Performs draws for a lottery process while enforcing the rules."""

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self._rng = rng or random.Random()
        # Results (True = contains Cheng Ru group member) of the most recent
        # draws by Chen Qixian / Jin Duo; at most the last two are kept.
        self.last_two_draw_results: list[bool] = []

    # ----- eligibility -------------------------------------------------
    def _is_winner(self, user: User) -> bool:
        return user.name in self._winner_names

    def _in_avoid_groups(self, user: User, prize: Prize) -> bool:
        return any(same_text(user.department, group) for group in prize.avoid_groups)

    def _fallback_active(self) -> bool:
        """True when the last two results of Chen Qixian/Jin Duo contain no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may be drawn for `prize` right now.

        - Previous winners are always excluded.
        - Li Bin as lottery person: only previous winners are filtered.
        - Ma Jiaqi with fallback active: limited to Cheng Ru group members.
        - Otherwise avoidance-group members are drawn only after other members,
          i.e. they are returned only when no other eligible member remains.
        """
        non_winners = [user for user in self._users if not self._is_winner(user)]
        drawer = prize.associated_drawer

        if drawer and same_text(drawer, LI_BIN):
            return non_winners

        if drawer and same_text(drawer, MA_JIAQI) and self._fallback_active():
            cheng_ru = [user for user in non_winners if is_cheng_ru_member(user)]
            if cheng_ru:
                return cheng_ru

        preferred = [user for user in non_winners if not self._in_avoid_groups(user, prize)]
        return preferred if preferred else non_winners

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the eligible pool of a prize."""
        return self._get_eligible_pool(prize)

    def is_winner(self, user: User) -> bool:
        return self._is_winner(user)

    # ----- drawing -----------------------------------------------------
    def draw_winner(self, prize: Prize) -> User | None:
        """Draw one winner for `prize`. Returns None if nobody is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_names.add(user.name)

        drawer = prize.associated_drawer
        if drawer and any(same_text(drawer, name) for name in FALLBACK_TRIGGER_DRAWERS):
            self.last_two_draw_results.append(is_cheng_ru_member(user))
            del self.last_two_draw_results[:-2]
        return user
