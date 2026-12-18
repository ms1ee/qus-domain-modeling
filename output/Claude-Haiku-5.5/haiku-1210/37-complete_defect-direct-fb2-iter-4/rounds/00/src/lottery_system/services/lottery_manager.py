"""Lottery rule engine and draw execution."""

import random

from lottery_system.constants import (
    CHEN_QIXIAN,
    CHENGRU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    normalize_text,
)
from lottery_system.models import Prize, User


class LotteryManager:
    """Runs lottery rounds while enforcing all eligibility rules.

    Rules:
    - Previous winners are always excluded (anti-duplication).
    - Lottery person "Li Bin": only previous winners are excluded;
      group avoidance is not applied.
    - Fallback (Cheng Ru group protection): the history of the two most recent
      rounds run by Chen Qixian / Jin Duo is kept in last_two_draw_results
      (True if that round produced at least one Cheng Ru Group winner). If both
      entries are False when Ma Jiaqi's round starts, the pool is forced to
      Cheng Ru Group members (ignoring avoid groups). The history is cleared
      after a Ma Jiaqi round has been completed.
    - Otherwise, members of the prize's avoid groups are excluded.
    """

    def __init__(self, users, rng=None):
        self.users: list[User] = list(users)
        self.last_two_draw_results: list[bool] = []
        self._winner_names: set[str] = set()
        self._rng = rng if rng is not None else random.Random()
        self._round_winners: list[User] = []
        self._round_has_chengru = False

    # ----- rule helpers -------------------------------------------------
    def _is_chengru(self, user: User) -> bool:
        return normalize_text(user.department) == normalize_text(CHENGRU_GROUP)

    def _is_avoided(self, user: User, prize: Prize) -> bool:
        dept = normalize_text(user.department)
        return any(dept == normalize_text(g) for g in prize.avoid_groups)

    @staticmethod
    def _is_drawer(prize: Prize, drawer: str) -> bool:
        return (prize.associated_drawer is not None
                and normalize_text(prize.associated_drawer) == normalize_text(drawer))

    def is_fallback_active(self) -> bool:
        """True when the Cheng Ru group protection is currently triggered."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def is_drawn(self, user: User) -> bool:
        return user.name in self._winner_names

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [u for u in self.users if u.name not in self._winner_names]

        if self._is_drawer(prize, LI_BIN):
            return available

        if self._is_drawer(prize, MA_JIAQI) and self.is_fallback_active():
            forced = [u for u in available if self._is_chengru(u)]
            if forced:
                return forced

        return [u for u in available if not self._is_avoided(u, prize)]

    # ----- round control -----------------------------------------------
    def start_round(self, prize: Prize) -> None:
        self._round_winners = []
        self._round_has_chengru = False

    def draw_next(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no candidate is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_names.add(user.name)
        self._round_winners.append(user)
        if self._is_chengru(user):
            self._round_has_chengru = True
        return user

    def finish_round(self, prize: Prize) -> list[User]:
        """Finish the round, update the fallback history, return round winners."""
        winners = list(self._round_winners)
        if winners:
            if self._is_drawer(prize, CHEN_QIXIAN) or self._is_drawer(prize, JIN_DUO):
                self.last_two_draw_results.append(self._round_has_chengru)
                self.last_two_draw_results = self.last_two_draw_results[-2:]
            elif self._is_drawer(prize, MA_JIAQI):
                self.last_two_draw_results = []
        self._round_winners = []
        self._round_has_chengru = False
        return winners
