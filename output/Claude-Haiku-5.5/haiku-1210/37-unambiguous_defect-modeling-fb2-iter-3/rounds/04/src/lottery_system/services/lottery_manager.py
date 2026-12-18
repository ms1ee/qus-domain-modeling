"""Lottery draw engine implementing filtering, special rules and fallback."""
from __future__ import annotations

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    is_cheng_ru_group,
    normalize,
)

FALLBACK_HISTORY_SIZE = 2


class LotteryManager:
    """Draws winners while enforcing lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winner_names: set[str] = set()
        self.last_two_draw_results: list[bool] = []

    @staticmethod
    def _is_drawer(prize: Prize, drawer_name: str) -> bool:
        return normalize(prize.associated_drawer) == normalize(drawer_name)

    def _is_relaxed(self, prize: Prize) -> bool:
        return self._is_drawer(prize, LI_BIN)

    def _fallback_active(self) -> bool:
        """True when the last two Chen/Jin draws had no Cheng Ru group winners."""
        return (
            len(self.last_two_draw_results) >= FALLBACK_HISTORY_SIZE
            and not any(self.last_two_draw_results[-FALLBACK_HISTORY_SIZE:])
        )

    def is_fallback_triggered(self, prize: Prize) -> bool:
        """True when the fallback protection applies to this prize's draw."""
        return self._is_drawer(prize, MA_JIAQI) and self._fallback_active()

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        available = [
            user for user in self.users if normalize(user.name) not in self.winner_names
        ]

        if self.is_fallback_triggered(prize):
            forced = [user for user in available if is_cheng_ru_group(user.department)]
            if forced:
                return forced

        if self._is_relaxed(prize):
            return available

        avoided = {normalize(group) for group in prize.avoid_groups}
        return [user for user in available if normalize(user.department) not in avoided]

    def has_eligible(self, prize: Prize) -> bool:
        """True if at least one user can still win the prize."""
        return bool(self._get_eligible_pool(prize))

    def draw_winner(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        fallback = self.is_fallback_triggered(prize)
        winner = random.choice(pool)
        self.winner_names.add(normalize(winner.name))

        if self._is_drawer(prize, CHEN_QIXIAN) or self._is_drawer(prize, JIN_DUO):
            self.last_two_draw_results.append(is_cheng_ru_group(winner.department))
            self.last_two_draw_results = self.last_two_draw_results[-FALLBACK_HISTORY_SIZE:]

        if fallback:
            self.last_two_draw_results = []

        return winner
