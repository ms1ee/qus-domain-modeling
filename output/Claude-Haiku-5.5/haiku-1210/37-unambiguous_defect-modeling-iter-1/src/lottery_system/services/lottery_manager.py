"""Lottery rule engine: eligibility filtering, special rules and fallback protection."""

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
from lottery_system.services.result_manager import ResultManager, Winner


class LotteryManager:
    """Runs lottery draws while enforcing the configured rules."""

    FALLBACK_DRAWER = MA_JIAQI
    FALLBACK_TRIGGER_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
    RELAXED_RULE_DRAWER = LI_BIN
    HISTORY_LENGTH = 2

    def __init__(self, users: list[User]) -> None:
        self.users = list(users)
        self.result_manager = ResultManager()
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    def _is_fallback_active(self) -> bool:
        """True when the last two trigger-person rounds had no Cheng Ru Group winner."""
        return (
            len(self.last_two_draw_results) == self.HISTORY_LENGTH
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        winner_names = self.result_manager.winner_names()
        available = [user for user in self.users if user.name not in winner_names]

        drawer = prize.associated_drawer
        if drawer == self.FALLBACK_DRAWER and self._is_fallback_active():
            protected = [user for user in available if user.department == CHENG_RU_GROUP]
            if protected:
                return protected

        if drawer == self.RELAXED_RULE_DRAWER:
            return available

        avoided = set(prize.avoid_groups)
        return [user for user in available if user.department not in avoided]

    def describe_rules(self, prize: Prize) -> str:
        parts = ["previous winners are excluded"]
        drawer = prize.associated_drawer
        if drawer == self.RELAXED_RULE_DRAWER:
            parts.append("special rule for Li Bin: group avoidance relaxed")
        elif prize.avoid_groups:
            parts.append("avoided groups: " + ", ".join(prize.avoid_groups))
        else:
            parts.append("no group avoidance")
        if drawer == self.FALLBACK_DRAWER and self._is_fallback_active():
            parts.append(
                "Cheng Ru Group protection active: pool limited to Cheng Ru Group members"
            )
        return "; ".join(parts)

    def draw_winner(self, prize: Prize) -> Winner | None:
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        return self.result_manager.add_winner(user, prize)

    def record_round_result(self, prize: Prize, winners: list[Winner]) -> None:
        """Record the round outcome for the fallback mechanism (trigger persons only)."""
        if prize.associated_drawer not in self.FALLBACK_TRIGGER_DRAWERS:
            return
        has_protected_winner = any(
            winner.user.department == CHENG_RU_GROUP for winner in winners
        )
        self.last_two_draw_results.append(has_protected_winner)
        self.last_two_draw_results = self.last_two_draw_results[-self.HISTORY_LENGTH:]
