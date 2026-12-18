"""Lottery rule engine: eligibility pools, fallback protection and draws."""

import random

from lottery_system.constants import CHENG_RU_GROUP, CHEN_QIXIAN, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User

PROTECTION_DRAWERS = (CHEN_QIXIAN, JIN_DUO)


def same_group(a: str, b: str) -> bool:
    """Case-insensitive comparison of group or person names."""
    return a.strip().casefold() == b.strip().casefold()


def is_cheng_ru_member(user: User) -> bool:
    return same_group(user.department, CHENG_RU_GROUP)


class LotteryManager:
    """Runs draws while enforcing all lottery rules."""

    def __init__(self, users) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        # Records whether the most recent rounds drawn by Chen Qixian / Jin Duo
        # contained Cheng Ru group members (True) or not (False). Max length 2.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    def is_winner(self, user: User) -> bool:
        return user.name in self._winner_names

    def cheng_ru_protection_active(self) -> bool:
        """True when the last two protected draws both had no Cheng Ru members."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _is_drawer(self, prize: Prize, drawer_name: str) -> bool:
        return prize.associated_drawer is not None and same_group(
            prize.associated_drawer, drawer_name
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [u for u in self._users if u.name not in self._winner_names]

        # Fallback: Cheng Ru group protection overrides every other rule.
        if self._is_drawer(prize, MA_JIAQI) and self.cheng_ru_protection_active():
            return [u for u in available if is_cheng_ru_member(u)]

        # Special rule: Li Bin's prizes only exclude previous winners.
        if self._is_drawer(prize, LI_BIN):
            return available

        # Default: exclude previous winners and members of avoidance groups.
        return [
            u
            for u in available
            if not any(same_group(u.department, g) for g in prize.avoid_groups)
        ]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one eligible winner for ``prize``; returns None if no candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_names.add(user.name)
        return user

    def record_round_result(self, prize: Prize, winners) -> None:
        """Update protection history after a round for Chen Qixian / Jin Duo."""
        if not winners:
            return
        if not any(self._is_drawer(prize, name) for name in PROTECTION_DRAWERS):
            return
        has_cheng_ru = any(is_cheng_ru_member(w) for w in winners)
        self.last_two_draw_results.append(has_cheng_ru)
        del self.last_two_draw_results[:-2]
