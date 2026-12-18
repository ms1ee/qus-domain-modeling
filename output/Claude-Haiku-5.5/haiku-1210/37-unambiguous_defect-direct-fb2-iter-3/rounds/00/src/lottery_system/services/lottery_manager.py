"""Lottery rule engine: eligibility filtering, draws and group protection."""

from __future__ import annotations

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    normalize,
)
from lottery_system.services.result_manager import ResultManager


class LotteryManager:
    """Runs lottery draws for a list of users while enforcing all rules."""

    def __init__(self, users: list[User], result_manager: ResultManager | None = None) -> None:
        self.users: list[User] = list(users)
        self.result_manager = result_manager if result_manager is not None else ResultManager()
        # Per-draw flags for the last two Chen Qixian / Jin Duo rounds:
        # True if that round produced at least one Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []

    def _winner_names(self) -> set[str]:
        return {normalize(winner.user.name) for winner in self.result_manager.all_winners()}

    def is_cheng_ru_protection_active(self) -> bool:
        """True when the last two Chen/Jin rounds both lacked Cheng Ru members."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        winners = self._winner_names()
        drawer = normalize(prize.associated_drawer)
        available = [user for user in self.users if normalize(user.name) not in winners]

        # Fallback protection: force the pool to Cheng Ru members, ignoring avoidance groups.
        if drawer == normalize(MA_JIAQI) and self.is_cheng_ru_protection_active():
            return [user for user in available if user.is_cheng_ru_member()]

        # Special rule: relaxed filtering for Li Bin (avoidance groups not applied).
        if drawer == normalize(LI_BIN):
            return available

        avoid = {normalize(group) for group in prize.avoid_groups if normalize(group)}
        return [user for user in available if normalize(user.department) not in avoid]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible candidate exists."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = random.choice(pool)
        self.result_manager.add_winner(user, prize)
        return user

    def end_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Update fallback-protection state after a prize round finishes."""
        drawer = normalize(prize.associated_drawer)
        if drawer in (normalize(CHEN_QIXIAN), normalize(JIN_DUO)):
            has_cheng_ru = any(user.is_cheng_ru_member() for user in round_winners)
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == normalize(MA_JIAQI):
            self.last_two_draw_results = []
