"""Lottery rule engine."""

from __future__ import annotations

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
)


class LotteryManager:
    """Draws winners while applying the lottery rules.

    Rules:
    - Previous winners are always excluded.
    - Members of the prize's avoidance groups are excluded from the eligible pool.
      They are only drawn as a last resort when no other eligible member remains
      (so they stay eligible but come after other members).
    - Lottery person 'Li Bin' only filters previous winners (no avoidance groups).
    - Fallback: if neither of the last two Chen Qixian / Jin Duo rounds produced
      a Cheng Ru Group member, Ma Jiaqi's pool is limited to Cheng Ru Group members
      (even if that group is an avoidance group of the prize).
    """

    PROTECTION_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
    FALLBACK_DRAWER = MA_JIAQI

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self._rng = random.Random()
        self.last_two_draw_results: list[bool] = []

    @property
    def winner_names(self) -> set[str]:
        return set(self._winner_names)

    @staticmethod
    def _is_drawer(prize: Prize, drawer_name: str) -> bool:
        drawer = prize.associated_drawer
        return isinstance(drawer, str) and drawer.strip().lower() == drawer_name.lower()

    def is_fallback_active(self) -> bool:
        """True when the Cheng Ru Group protection must apply."""
        return (
            len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_tiers(self, prize: Prize) -> tuple[list[User], list[User]]:
        """Return (primary_pool, deferred_pool).

        primary_pool: eligible members that are not in an avoidance group.
        deferred_pool: eligible members of avoidance groups (drawn only after
        primary_pool is exhausted).
        """
        available = [u for u in self._users if u.name not in self._winner_names]

        if self._is_drawer(prize, LI_BIN):
            return available, []

        if self._is_drawer(prize, self.FALLBACK_DRAWER) and self.is_fallback_active():
            return [u for u in available if u.department == CHENG_RU_GROUP], []

        avoid = set(prize.avoid_groups)
        primary = [u for u in available if u.department not in avoid]
        deferred = [u for u in available if u.department in avoid]
        return primary, deferred

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Participants eligible under the basic filtering rules.

        Previous winners and avoidance-group members are excluded (except for
        the special Li Bin and fallback rules, which are handled in _get_tiers).
        """
        primary, _deferred = self._get_tiers(prize)
        return primary

    def draw(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if nobody is eligible."""
        primary, deferred = self._get_tiers(prize)
        pool = primary or deferred
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_names.add(winner.name)
        return winner

    def record_round_result(self, prize: Prize, winners: list[User]) -> None:
        """Update fallback tracking after a round finishes (or is terminated)."""
        if any(self._is_drawer(prize, drawer) for drawer in self.PROTECTION_DRAWERS):
            has_cheng_ru = any(u.department == CHENG_RU_GROUP for u in winners)
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif self._is_drawer(prize, self.FALLBACK_DRAWER):
            # The protection applied to this lottery person's round; reset tracking.
            self.last_two_draw_results = []
