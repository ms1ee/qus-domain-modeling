"""Lottery rule engine: eligibility pool, fallback protection and drawing."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager, Winner

CHENG_RU_GROUP = "Cheng Ru group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
FALLBACK_TRIGGER_DRAWERS = (CHEN_QIXIAN, JIN_DUO)


class LotteryManager:
    def __init__(self, users: list[User]):
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        # Results of the last two trigger-person draws:
        # True if that draw produced a Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []

    def add_winner(self, user: User, prize: Prize) -> Winner:
        """Record a winner; the same person can never win again."""
        return self.result_manager.add_winner(user, prize)

    def get_winners(self) -> list[Winner]:
        return self.result_manager.get_all_winners()

    def _winner_names(self) -> set[str]:
        return {winner.user.name for winner in self.result_manager.get_all_winners()}

    def _fallback_active(self, prize: Prize) -> bool:
        return (
            prize.associated_drawer == MA_JIAQI
            and len(self.last_two_draw_results) >= 2
            and not any(self.last_two_draw_results[-2:])
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        winners = self._winner_names()
        available = [user for user in self.users if user.name not in winners]

        # Special rule: Li Bin only filters previous winners.
        if prize.associated_drawer == LI_BIN:
            return available

        # Fallback (Cheng Ru group protection): the pool is forcibly limited to
        # Cheng Ru group members, even if this group is an avoidance group.
        if self._fallback_active(prize):
            return [user for user in available if user.department == CHENG_RU_GROUP]

        return [user for user in available if user.department not in prize.avoid_groups]

    def describe_rules(self, prize: Prize) -> str:
        rules: list[str] = ["previous winners excluded"]
        if prize.associated_drawer == LI_BIN:
            rules.append("special rule for Li Bin: avoidance groups not applied")
        elif prize.avoid_groups:
            rules.append("avoided groups: " + ", ".join(prize.avoid_groups))
        if self._fallback_active(prize):
            rules.append("Cheng Ru group protection: only Cheng Ru group members eligible")
        if prize.associated_drawer:
            rules.insert(0, f"lottery person: {prize.associated_drawer}")
        return "; ".join(rules)

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible participant remains.

        Also updates the fallback state: each draw by a trigger person records
        whether it produced a Cheng Ru group member; a draw by Ma Jiaqi resets
        the protection window after the draw.
        """
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = random.choice(pool)
        self.add_winner(user, prize)

        drawer = prize.associated_drawer
        if drawer in FALLBACK_TRIGGER_DRAWERS:
            hit = user.department == CHENG_RU_GROUP
            self.last_two_draw_results = (self.last_two_draw_results + [hit])[-2:]
        elif drawer == MA_JIAQI:
            self.last_two_draw_results = []
        return user

    def record_round_result(self, prize: Prize, winners: list[User]) -> None:
        """Kept for compatibility; fallback state is updated in draw_one."""
        return None
