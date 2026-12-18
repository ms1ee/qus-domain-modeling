"""Lottery rule engine: filtering, avoidance, special rules and fallback."""

from __future__ import annotations

import random

from lottery_system.config import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
)
from lottery_system.models import Prize, User, normalize


def is_cheng_ru_member(user: User) -> bool:
    """True if the user belongs to the Cheng Ru group."""
    return normalize(user.department) == normalize(CHENG_RU_GROUP)


def _is_person(name: str | None, target: str) -> bool:
    return name is not None and normalize(name) == normalize(target)


class LotteryManager:
    """Runs draws across multiple rounds while applying lottery rules.

    last_two_draw_results: whether the most recent draws made by the
    consecutive lottery persons Chen Qixian and Jin Duo included a Cheng Ru
    group member (at most the last two entries are kept).
    """

    def __init__(self, users, rng: random.Random | None = None) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        self.last_two_draw_results: list[bool] = []
        self._rng = rng if rng is not None else random.Random()
        self._winner_keys: set[str] = set()

    # ----- anti-duplication -------------------------------------------------
    def has_won(self, user: User) -> bool:
        return normalize(user.name) in self._winner_keys

    # ----- rule engine ------------------------------------------------------
    def _protection_active(self) -> bool:
        """Fallback: the last two Chen/Jin draws both had no Cheng Ru member."""
        return len(self.last_two_draw_results) >= 2 and not any(
            self.last_two_draw_results[-2:]
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users that may be drawn for the given prize.

        1. Previous winners are always excluded.
        2. Fallback: if Ma Jiaqi draws and the protection is active, only
           Cheng Ru group members are eligible (ignoring avoidance groups).
        3. Special person Li Bin: only previous winners are filtered out.
        4. Otherwise, members of avoidance groups stay eligible but are only
           drawn once no other eligible member remains.
        """
        candidates = [u for u in self.users if not self.has_won(u)]
        drawer = prize.associated_drawer

        if _is_person(drawer, MA_JIAQI) and self._protection_active():
            protected = [u for u in candidates if is_cheng_ru_member(u)]
            if protected:
                return protected

        if _is_person(drawer, LI_BIN):
            return candidates

        avoid = {normalize(group) for group in prize.avoid_groups}
        primary = [u for u in candidates if normalize(u.department) not in avoid]
        if primary:
            return primary
        return [u for u in candidates if normalize(u.department) in avoid]

    def has_candidates(self, prize: Prize) -> bool:
        return bool(self._get_eligible_pool(prize))

    # ----- draws ------------------------------------------------------------
    def draw(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no candidate exists."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_keys.add(normalize(winner.name))
        self.winners.append(winner)

        drawer = prize.associated_drawer
        if _is_person(drawer, CHEN_QIXIAN) or _is_person(drawer, JIN_DUO):
            self.last_two_draw_results.append(is_cheng_ru_member(winner))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner

    def end_round(self, prize: Prize) -> None:
        """Called when a round finishes. Ma Jiaqi's round consumes the fallback."""
        if _is_person(prize.associated_drawer, MA_JIAQI):
            self.last_two_draw_results = []
