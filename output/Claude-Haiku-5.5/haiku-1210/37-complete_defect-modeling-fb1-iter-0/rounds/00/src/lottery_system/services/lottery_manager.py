"""Lottery rule engine: eligibility pool, fallback protection and drawing."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager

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
        # Per-round flags for the last two trigger-person rounds:
        # True if that round's results contained a Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []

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

        # Fallback (Cheng Ru group protection): force pool to Cheng Ru members,
        # even if this group is an avoidance group of the prize.
        if self._fallback_active(prize):
            protected = [user for user in available if user.department == CHENG_RU_GROUP]
            if protected:
                return protected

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
        """Draw one winner for the prize. Returns None if no eligible participant remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = random.choice(pool)
        self.result_manager.add_winner(user, prize)
        return user

    def record_round_result(self, prize: Prize, winners: list[User]) -> None:
        """Update fallback state after a round has finished."""
        drawer = prize.associated_drawer
        if drawer in FALLBACK_TRIGGER_DRAWERS:
            hit = any(user.department == CHENG_RU_GROUP for user in winners)
            self.last_two_draw_results = (self.last_two_draw_results + [hit])[-2:]
        elif drawer == MA_JIAQI:
            # Protection has been applied to this person's round; reset the window.
            self.last_two_draw_results = []
