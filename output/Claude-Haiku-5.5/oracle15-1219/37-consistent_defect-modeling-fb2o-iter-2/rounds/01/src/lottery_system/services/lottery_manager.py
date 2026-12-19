"""Lottery rule engine: filtering, avoidance groups, special rules and fallback protection."""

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
    normalize,
)


def is_cheng_ru_member(user: User) -> bool:
    """True if the user belongs to the Cheng Ru group."""
    return normalize(user.department) == normalize(CHENG_RU_GROUP)


class LotteryManager:
    """Performs draws for prizes while enforcing the lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        # Results (True = contained a Cheng Ru member) of the most recent draws made by
        # the consecutive lottery persons Chen Qixian / Jin Duo, keeps at most two entries.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    # ----------------------------------------------------------- state helpers
    def _available_users(self) -> list[User]:
        """Anti-duplication: previous winners are never eligible again."""
        return [user for user in self._users if normalize(user.name) not in self._winner_names]

    def is_winner(self, user: User) -> bool:
        return normalize(user.name) in self._winner_names

    def _fallback_active(self, prize: Prize) -> bool:
        """Cheng Ru protection: the last two draw results have no Cheng Ru member."""
        return (
            prize.associated_drawer == MA_JIAQI
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    # ------------------------------------------------------------ rule engine
    def _split_tiers(self, prize: Prize) -> tuple[list[User], list[User]]:
        """Return (eligible users, empty secondary tier).

        Basic filtering (no exceptions): previous winners and members of the prize's
        avoidance groups are excluded. Special rules:
        - Li Bin only filters previous winners (avoidance groups are not applied).
        - Cheng Ru fallback forces the pool to Cheng Ru members, even if Cheng Ru
          is an avoidance group of the prize.
        The secondary tier is kept empty so avoidance members are never drawn.
        """
        available = self._available_users()

        if self._fallback_active(prize):
            cheng_members = [user for user in available if is_cheng_ru_member(user)]
            if cheng_members:
                return cheng_members, []

        if prize.associated_drawer == LI_BIN or not prize.avoid_groups:
            return available, []

        avoid = {normalize(group) for group in prize.avoid_groups}
        eligible = [user for user in available if normalize(user.department) not in avoid]
        return eligible, []

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """All users who may be drawn for the prize."""
        primary, secondary = self._split_tiers(prize)
        return primary + secondary

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if nobody is eligible."""
        primary, secondary = self._split_tiers(prize)
        tier = primary if primary else secondary
        if not tier:
            return None
        winner = self._rng.choice(tier)
        self._winner_names.add(normalize(winner.name))
        self._update_draw_history(prize, winner)
        return winner

    def _update_draw_history(self, prize: Prize, winner: User) -> None:
        if prize.associated_drawer in (CHEN_QIXIAN, JIN_DUO):
            self.last_two_draw_results.append(is_cheng_ru_member(winner))
            del self.last_two_draw_results[:-2]
