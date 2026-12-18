"""Lottery rule engine: eligibility filtering, fallback and anti-duplication."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User, normalize

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


class LotteryManager:
    """Draws winners while applying all lottery rules."""

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self._users: list[User] = list(users)
        self._rng = rng if rng is not None else random.Random()
        self._winner_keys: set[str] = set()
        # Whether each of the most recent Chen Qixian / Jin Duo draws
        # produced a Cheng Ru group member (at most two entries kept).
        self.last_two_draw_results: list[bool] = []

    @property
    def winner_names(self) -> set[str]:
        """Normalized names of everyone who has already won."""
        return set(self._winner_keys)

    @staticmethod
    def _drawer_key(prize: Prize) -> str:
        return normalize(prize.associated_drawer or "")

    @staticmethod
    def _is_cheng_ru_member(user: User) -> bool:
        return normalize(user.department) == normalize(CHENG_RU_GROUP)

    def is_fallback_active(self, prize: Prize) -> bool:
        """True when the Cheng Ru group protection applies to this prize.

        Applies to Ma Jiaqi's prizes when the last two results of Chen Qixian
        and Jin Duo contained no Cheng Ru group member.
        """
        return (
            self._drawer_key(prize) == normalize(MA_JIAQI)
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return users eligible to win the given prize right now."""
        available = [
            user for user in self._users
            if normalize(user.name) not in self._winner_keys
        ]

        # Fallback: forced to Cheng Ru group members, ignoring avoid groups.
        if self.is_fallback_active(prize):
            return [user for user in available if self._is_cheng_ru_member(user)]

        # Special rule: Li Bin's prizes only exclude previous winners.
        if self._drawer_key(prize) == normalize(LI_BIN):
            return available

        # Basic rule: exclude previous winners and the avoidance groups.
        avoid = {normalize(group) for group in prize.avoid_groups}
        return [user for user in available if normalize(user.department) not in avoid]

    def draw(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_keys.add(normalize(winner.name))

        drawer = self._drawer_key(prize)
        if drawer in (normalize(CHEN_QIXIAN), normalize(JIN_DUO)):
            self.last_two_draw_results.append(self._is_cheng_ru_member(winner))
            del self.last_two_draw_results[:-2]
        return winner

    def end_round(self, prize: Prize) -> None:
        """Called when a round finishes. Ends the fallback evaluation
        for Ma Jiaqi's prize so the next Chen/Jin pair is evaluated fresh."""
        if self._drawer_key(prize) == normalize(MA_JIAQI):
            self.last_two_draw_results.clear()
