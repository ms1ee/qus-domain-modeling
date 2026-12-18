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


class LotteryManager:
    """Runs draws while applying the lottery rules.

    Rules:
    - Previous winners are always excluded (anti-duplication).
    - Special person Li Bin: only previous winners are filtered.
    - Otherwise, members of the prize's avoid_groups are excluded.
    - Cheng Ru protection: if the last two lottery persons (Chen Qixian,
      Jin Duo) produced no Cheng Ru Group winner, the next person's (Ma Jiaqi)
      prize pool is forced to Cheng Ru Group members only.
    """

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        # One entry per completed round of Chen Qixian / Jin Duo:
        # True if that round produced a Cheng Ru Group winner.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    def _winner_names(self) -> set[str]:
        return {winner.name for winner in self.winners}

    def _is_fallback_active(self, prize: Prize) -> bool:
        return (
            prize.associated_drawer == MA_JIAQI
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        taken = self._winner_names()
        available = [user for user in self.users if user.name not in taken]

        if self._is_fallback_active(prize):
            return [user for user in available if user.department == CHENG_RU_GROUP]

        if prize.associated_drawer == LI_BIN:
            return available

        return [user for user in available if user.department not in prize.avoid_groups]

    def eligible_count(self, prize: Prize) -> int:
        return len(self._get_eligible_pool(prize))

    def describe_rule(self, prize: Prize) -> str:
        rules = ["previous winners are excluded"]
        if prize.associated_drawer == LI_BIN:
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
        return winner

    def record_round_result(self, prize: Prize, round_winners: list[User]) -> None:
        """Update fallback history after a prize round has finished."""
        if prize.associated_drawer in (CHEN_QIXIAN, JIN_DUO):
            has_cheng_ru = any(w.department == CHENG_RU_GROUP for w in round_winners)
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        else:
            # The protection applies only to the lottery person immediately
            # following the two tracked persons; any other round consumes it.
            self.last_two_draw_results = []
