"""Lottery rule engine: filtering, special rules, fallback and anti-duplication."""

from __future__ import annotations

import random

from lottery_system.config import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
)
from lottery_system.models import Prize, User


def _norm(text: str | None) -> str:
    return (text or "").strip().lower()


def _is_person(name: str | None, target: str) -> bool:
    return _norm(name) == _norm(target)


class LotteryManager:
    """Draws winners for prizes while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winner_names: set[str] = set()
        # Whether each recent draw by Chen Qixian / Jin Duo contained a Cheng Ru Group winner.
        # Keeps only the last two results.
        self.last_two_draw_results: list[bool] = []
        self._random = random.Random()

    @staticmethod
    def is_cheng_ru_member(user: User) -> bool:
        return _norm(user.department) == _norm(CHENG_RU_GROUP)

    def is_fallback_active(self, prize: Prize) -> bool:
        """Cheng Ru fallback: the prize is drawn by Ma Jiaqi and the last two
        results of Chen Qixian / Jin Duo both lack Cheng Ru Group members."""
        return (
            _is_person(prize.associated_drawer, MA_JIAQI)
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [user for user in self.users if user.name not in self.winner_names]

        # Fallback mechanism: forcibly limit to Cheng Ru Group, ignoring avoidance groups.
        if self.is_fallback_active(prize):
            return [user for user in available if self.is_cheng_ru_member(user)]

        # Special rule: relaxed filtering for Li Bin (avoidance groups not applied).
        if _is_person(prize.associated_drawer, LI_BIN):
            return available

        # Basic filtering: exclude avoidance groups.
        avoid = {_norm(group) for group in prize.avoid_groups}
        return [user for user in available if _norm(user.department) not in avoid]

    def draw(self, prize: Prize) -> User | None:
        """Draw one eligible winner for the prize. Returns None if no candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._random.choice(pool)
        self.winner_names.add(winner.name)
        return winner

    def complete_prize(self, prize: Prize, winners: list[User]) -> None:
        """Update fallback state after a prize round is finished."""
        drawer = prize.associated_drawer
        if _is_person(drawer, CHEN_QIXIAN) or _is_person(drawer, JIN_DUO):
            has_cheng = any(self.is_cheng_ru_member(user) for user in winners)
            self.last_two_draw_results.append(has_cheng)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif _is_person(drawer, MA_JIAQI):
            # The fallback check is consumed once Ma Jiaqi's prize is completed.
            self.last_two_draw_results = []

    def describe_rules(self, prize: Prize) -> str:
        drawer = prize.associated_drawer
        rules = ["previous winners are excluded"]
        if drawer:
            rules.append(f"lottery person: {drawer}")
        if _is_person(drawer, LI_BIN):
            rules.append("relaxed rules: avoidance groups are not applied")
        elif prize.avoid_groups:
            rules.append("avoid groups: " + ", ".join(prize.avoid_groups))
        else:
            rules.append("no avoidance groups")
        if _is_person(drawer, MA_JIAQI):
            if self.is_fallback_active(prize):
                rules.append("fallback ACTIVE: pool limited to Cheng Ru Group members")
            else:
                rules.append(
                    "fallback: if the last two results of Chen Qixian and Jin Duo "
                    "contain no Cheng Ru Group member, pool is limited to Cheng Ru Group"
                )
        return "; ".join(rules)
