"""Lottery rule engine: eligibility filtering, drawing and group protection."""

import random

from lottery_system.constants import (
    CHENG_RU_GROUP,
    FALLBACK_DRAWER,
    GROUP_PROTECTION_TRIGGER_DRAWERS,
    SPECIAL_RULE_DRAWER,
)
from lottery_system.models import Prize, User


def _norm(text: str | None) -> str:
    return (text or "").strip().casefold()


def _same(a: str | None, b: str | None) -> bool:
    return _norm(a) == _norm(b)


class LotteryManager:
    """Runs the lottery rules over a fixed list of participants.

    last_two_draw_results holds the Cheng Ru Group flags (True if the round
    contained a Cheng Ru Group member) of the most recent two rounds drawn by
    the trigger lottery persons (Chen Qixian, Jin Duo). When the next round is
    drawn by Ma Jiaqi and both flags are False, Ma Jiaqi's pool is limited to
    Cheng Ru Group members. The record is consumed after Ma Jiaqi's round.
    """

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self._users = list(users)
        self._winner_keys: set[str] = set()
        self._rng = rng or random.Random()
        self.last_two_draw_results: list[bool] = []

    # ----- rule helpers -------------------------------------------------
    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return _same(user.department, CHENG_RU_GROUP)

    @staticmethod
    def _is_drawer(prize: Prize, drawer_name: str) -> bool:
        return _same(prize.associated_drawer, drawer_name)

    def is_fallback_active(self, prize: Prize) -> bool:
        """True if Cheng Ru Group protection applies to this prize's round."""
        if not self._is_drawer(prize, FALLBACK_DRAWER):
            return False
        if len(self.last_two_draw_results) < 2:
            return False
        return not any(self.last_two_draw_results[-2:])

    def is_special_rule(self, prize: Prize) -> bool:
        """True if the special 'Li Bin' rule applies (avoid groups ignored)."""
        return self._is_drawer(prize, SPECIAL_RULE_DRAWER)

    # ----- eligibility and drawing -------------------------------------
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [
            user for user in self._users if _norm(user.name) not in self._winner_keys
        ]

        if self.is_special_rule(prize):
            return available

        if self.is_fallback_active(prize):
            return [user for user in available if self._is_cheng_ru(user)]

        avoid = {_norm(group) for group in prize.avoid_groups}
        return [user for user in available if _norm(user.department) not in avoid]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the current eligible pool of a prize."""
        return self._get_eligible_pool(prize)

    def draw_next(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_keys.add(_norm(user.name))
        return user

    def record_round(self, prize: Prize, winners: list[User]) -> None:
        """Update fallback state after a round has finished."""
        if any(self._is_drawer(prize, name) for name in GROUP_PROTECTION_TRIGGER_DRAWERS):
            flag = any(self._is_cheng_ru(user) for user in winners)
            self.last_two_draw_results = (self.last_two_draw_results + [flag])[-2:]
        elif self._is_drawer(prize, FALLBACK_DRAWER):
            self.last_two_draw_results = []

    def is_winner(self, user: User) -> bool:
        return _norm(user.name) in self._winner_keys
