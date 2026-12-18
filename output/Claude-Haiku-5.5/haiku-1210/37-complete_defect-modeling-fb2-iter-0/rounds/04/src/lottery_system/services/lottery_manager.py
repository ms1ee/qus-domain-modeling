"""Lottery engine: draws winners while applying the rule set."""

from __future__ import annotations

import random

from ..constants import (
    CHENG_RU_GROUP,
    DRAWER_CHEN_QIXIAN,
    DRAWER_JIN_DUO,
    DRAWER_LI_BIN,
    DRAWER_MA_JIAQI,
)
from ..models import Prize, User, normalize_text


def is_cheng_ru_member(user: User) -> bool:
    return normalize_text(user.department) == normalize_text(CHENG_RU_GROUP)


class LotteryManager:
    """Applies the lottery rule engine.

    Rules:
    - Previous winners are always excluded (anti-duplication).
    - Lottery person 'Li Bin': only previous winners are excluded.
    - Fallback (Cheng Ru Group protection): if the last two results of Chen Qixian / Jin Duo
      contain no Cheng Ru Group member, Ma Jiaqi's pool is restricted to Cheng Ru Group members
      (overriding avoidance groups). Ma Jiaqi's round consumes this protection window.
    - Otherwise: members of the prize's avoidance groups are excluded.
    """

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._drawn_keys: set[str] = set()
        self._winners: list[User] = []
        # Per-round Cheng Ru Group hit flags for Chen Qixian / Jin Duo, newest last (max 2).
        self.last_two_draw_results: list[bool] = []

    # ------------------------------------------------------------ bookkeeping
    def get_winners(self) -> list[User]:
        return list(self._winners)

    def is_drawn(self, user: User) -> bool:
        return normalize_text(user.name) in self._drawn_keys

    @staticmethod
    def _is_person(drawer: str | None, target: str) -> bool:
        return bool(drawer) and normalize_text(drawer) == normalize_text(target)

    def _is_fallback_active(self, drawer: str | None) -> bool:
        if not self._is_person(drawer, DRAWER_MA_JIAQI):
            return False
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    # ----------------------------------------------------------------- rules
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        pool = [user for user in self._users if not self.is_drawn(user)]
        drawer = prize.associated_drawer

        if self._is_person(drawer, DRAWER_LI_BIN):
            return pool

        if self._is_fallback_active(drawer):
            return [user for user in pool if is_cheng_ru_member(user)]

        blocked = {normalize_text(group) for group in prize.avoid_groups}
        return [user for user in pool if normalize_text(user.department) not in blocked]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no eligible person remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._drawn_keys.add(normalize_text(winner.name))
        self._winners.append(winner)
        return winner

    def record_round_result(self, prize: Prize, round_winners: list[User]) -> None:
        """Update the fallback history after a round has finished."""
        drawer = prize.associated_drawer
        if not drawer:
            return
        if self._is_person(drawer, DRAWER_CHEN_QIXIAN) or self._is_person(drawer, DRAWER_JIN_DUO):
            hit = any(is_cheng_ru_member(user) for user in round_winners)
            self.last_two_draw_results.append(hit)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif self._is_person(drawer, DRAWER_MA_JIAQI):
            self.last_two_draw_results.clear()

    def describe_rules(self, prize: Prize) -> str:
        drawer = prize.associated_drawer
        rules = ["Previous winners are excluded"]
        if drawer is None:
            rules.append("No associated lottery person")

        if self._is_person(drawer, DRAWER_LI_BIN):
            rules.append("Lottery person Li Bin: avoidance groups are not applied")
        else:
            if prize.avoid_groups:
                rules.append("Avoided groups: " + ", ".join(prize.avoid_groups))
            else:
                rules.append("No avoidance groups")
            if self._is_fallback_active(drawer):
                rules.append(
                    "Cheng Ru Group protection active: only Cheng Ru Group members are eligible "
                    "(overrides avoidance groups)"
                )
            elif self._is_person(drawer, DRAWER_MA_JIAQI):
                rules.append("Cheng Ru Group protection not triggered")
        return "; ".join(rules)
