"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""

from __future__ import annotations

import random
from typing import Optional

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def _same_person(a: Optional[str], b: str) -> bool:
    return a is not None and a.strip().casefold() == b.strip().casefold()


def is_cheng_ru_member(user: User) -> bool:
    """True if the user belongs to the Cheng Ru group."""
    return "cheng ru" in user.department.strip().casefold()


class LotteryManager:
    """Runs lottery draws while applying the lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_keys: set[str] = set()
        self.winners: list[User] = []
        # Results of the last two draws by Chen Qixian / Jin Duo.
        # True means the draw produced a Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.SystemRandom()

    @staticmethod
    def _key(user: User) -> str:
        return user.name.strip().casefold()

    def _available_users(self) -> list[User]:
        """Users who have not won yet (anti-duplication)."""
        return [u for u in self._users if self._key(u) not in self._winner_keys]

    def _fallback_active(self, prize: Prize) -> bool:
        """Cheng Ru protection applies to Ma Jiaqi's prize when the last two
        Chen Qixian / Jin Duo draws both had no Cheng Ru group member."""
        return (
            _same_person(prize.associated_drawer, MA_JIAQI)
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = self._available_users()
        drawer = prize.associated_drawer

        if _same_person(drawer, LI_BIN):
            # Special rule: only previous winners are filtered out.
            return available

        if self._fallback_active(prize):
            # Fallback: forcibly limit to Cheng Ru group, even if it is avoided.
            return [u for u in available if is_cheng_ru_member(u)]

        avoided = {g.strip().casefold() for g in prize.avoid_groups}
        return [u for u in available if u.department.strip().casefold() not in avoided]

    def describe_rule(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        drawer = prize.associated_drawer
        if _same_person(drawer, LI_BIN):
            return "Special rule (Li Bin): only previous winners are excluded."
        if self._fallback_active(prize):
            return (
                "Cheng Ru group protection: only Cheng Ru Group members are eligible "
                "for this round."
            )
        parts = ["Previous winners are excluded"]
        if prize.avoid_groups:
            parts.append("avoidance groups excluded: " + ", ".join(prize.avoid_groups))
        else:
            parts.append("no avoidance groups")
        if drawer:
            parts.append(f"lottery person: {drawer}")
        return "; ".join(parts) + "."

    def draw_winner(self, prize: Prize) -> Optional[User]:
        """Draw one winner for the prize. Returns None if no eligible person remains."""
        pool = self._get_eligible_pool(prize)
        winner = self._rng.choice(pool) if pool else None

        if winner is not None:
            self._winner_keys.add(self._key(winner))
            self.winners.append(winner)

        drawer = prize.associated_drawer
        if _same_person(drawer, CHEN_QIXIAN) or _same_person(drawer, JIN_DUO):
            hit = winner is not None and is_cheng_ru_member(winner)
            self.last_two_draw_results.append(hit)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif _same_person(drawer, MA_JIAQI):
            # The protection window is consumed by Ma Jiaqi's round.
            self.last_two_draw_results = []

        return winner
