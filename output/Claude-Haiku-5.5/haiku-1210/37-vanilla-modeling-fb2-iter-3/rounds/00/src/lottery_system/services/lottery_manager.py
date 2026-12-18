"""Lottery rule engine: eligibility filtering, special rules, fallback and draws."""

from __future__ import annotations

import random

from lottery_system.models import (
    CHENG_RU_GROUP,
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
)

FALLBACK_TRIGGER_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
FALLBACK_TARGET_DRAWER = MA_JIAQI


class LotteryManager:
    """Performs lottery draws while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self._winners: list[User] = []
        # True means the draw result contained a Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []

    @property
    def winners(self) -> list[User]:
        """All users drawn so far, in winning order."""
        return list(self._winners)

    def is_winner(self, user: User) -> bool:
        return user.name in self._winner_names

    def is_fallback_active(self) -> bool:
        """Fallback is active when the last two Chen/Jin draws both had no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        drawer = prize.associated_drawer

        # Fallback mechanism: forced to Cheng Ru group, overriding avoidance groups.
        if drawer == FALLBACK_TARGET_DRAWER and self.is_fallback_active():
            return [
                u for u in self._users
                if u.name not in self._winner_names and u.department == CHENG_RU_GROUP
            ]

        # Special rule: Li Bin only excludes previous winners.
        if drawer == LI_BIN:
            avoid: set[str] = set()
        else:
            avoid = set(prize.avoid_groups)

        return [
            u for u in self._users
            if u.name not in self._winner_names and u.department not in avoid
        ]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no eligible person remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._winner_names.add(winner.name)
        self._winners.append(winner)

        if prize.associated_drawer in FALLBACK_TRIGGER_DRAWERS:
            self.last_two_draw_results.append(winner.department == CHENG_RU_GROUP)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to the prize."""
        drawer = prize.associated_drawer
        rules = [f"lottery person: {drawer}" if drawer else "lottery person: not specified"]
        rules.append("previous winners excluded")
        if drawer == LI_BIN:
            rules.append("special rule: avoidance groups not applied")
        elif prize.avoid_groups:
            rules.append("avoidance groups: " + ", ".join(prize.avoid_groups))
        else:
            rules.append("no avoidance groups")
        if drawer == FALLBACK_TARGET_DRAWER:
            state = (
                "ACTIVE, pool limited to Cheng Ru group members"
                if self.is_fallback_active()
                else "inactive"
            )
            rules.append(f"Cheng Ru group protection: {state}")
        return "; ".join(rules)
