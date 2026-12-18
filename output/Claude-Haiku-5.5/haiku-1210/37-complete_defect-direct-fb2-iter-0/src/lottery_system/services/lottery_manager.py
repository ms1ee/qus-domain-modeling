"""Lottery rule engine."""

from __future__ import annotations

import random

from lottery_system.defaults import (
    CHENG_RU_GROUP,
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
)
from lottery_system.models import Prize, User


def _norm(value: str | None) -> str:
    return (value or "").strip().casefold()


def _is_cheng_ru(user: User) -> bool:
    return _norm(user.department) == _norm(CHENG_RU_GROUP)


def _is_drawer(prize: Prize, drawer: str) -> bool:
    return _norm(prize.associated_drawer) == _norm(drawer)


class LotteryManager:
    """Runs draws while applying the lottery rules.

    Rules:
    - Previous winners are always excluded (anti-duplication).
    - Special person Li Bin: only previous winners are filtered.
    - Otherwise, members of the prize's avoid_groups are excluded.
    - Cheng Ru protection: if the two most recent results of the lottery persons
      Chen Qixian / Jin Duo contain no Cheng Ru Group winner, the next lottery
      person's (Ma Jiaqi) prize pool is forced to Cheng Ru Group members only
      (overriding avoid_groups).
    """

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        # True means the draw produced a Cheng Ru Group winner. Keeps at most two entries.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    def _winner_names(self) -> set[str]:
        return {winner.name for winner in self.winners}

    def _is_fallback_active(self, prize: Prize) -> bool:
        results = self.last_two_draw_results[-2:]
        return (
            _is_drawer(prize, MA_JIAQI)
            and len(results) == 2
            and not any(results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        taken = self._winner_names()
        available = [user for user in self.users if user.name not in taken]

        if self._is_fallback_active(prize):
            return [user for user in available if _is_cheng_ru(user)]

        if _is_drawer(prize, LI_BIN):
            return available

        avoid = {_norm(group) for group in prize.avoid_groups}
        return [user for user in available if _norm(user.department) not in avoid]

    def eligible_count(self, prize: Prize) -> int:
        return len(self._get_eligible_pool(prize))

    def describe_rule(self, prize: Prize) -> str:
        rules = ["previous winners are excluded"]
        if _is_drawer(prize, LI_BIN):
            rules.append("special rule for Li Bin: avoidance groups are not applied")
        elif prize.avoid_groups:
            rules.append("avoid groups: " + ", ".join(prize.avoid_groups))
        if self._is_fallback_active(prize):
            rules.append(
                "Cheng Ru group protection active: only Cheng Ru Group members are eligible"
            )
        if prize.associated_drawer:
            rules.append(f"lottery person: {prize.associated_drawer}")
        return "; ".join(rules)

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no candidate."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self.winners.append(winner)
        self._update_history(prize, winner)
        return winner

    def _update_history(self, prize: Prize, winner: User) -> None:
        """Track Chen Qixian / Jin Duo results and consume the window on Ma Jiaqi's draw."""
        if _is_drawer(prize, CHEN_QIXIAN) or _is_drawer(prize, JIN_DUO):
            self.last_two_draw_results.append(_is_cheng_ru(winner))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif _is_drawer(prize, MA_JIAQI):
            self.last_two_draw_results = []

    def record_round_result(self, prize: Prize, round_winners: list[User]) -> None:
        """Kept for compatibility; history is updated per draw in draw_one."""
        return None
