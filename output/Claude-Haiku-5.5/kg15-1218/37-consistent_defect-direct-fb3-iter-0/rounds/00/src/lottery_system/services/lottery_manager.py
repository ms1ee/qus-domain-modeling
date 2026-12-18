"""Lottery rule engine: eligibility filtering, avoidance and protection rules."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager, Winner

LI_BIN = "Li Bin"
MA_JIAQI = "Ma Jiaqi"
PROTECTED_GROUP = "Cheng Ru group"
PROTECTION_TRIGGER_DRAWERS = ("Chen Qixian", "Jin Duo")
_HISTORY_LENGTH = 2


class LotteryManager:
    """Applies lottery rules and draws winners."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        # Results (True = contained Cheng Ru group winner) of the most recent
        # rounds run by Chen Qixian / Jin Duo, oldest first.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    def is_winner(self, user: User) -> bool:
        return self.result_manager.has_won(user.name)

    def is_protection_active(self, prize: Prize) -> bool:
        """Cheng Ru group protection applies to Ma Jiaqi's rounds when neither
        of the two most recent results of Chen Qixian / Jin Duo contained a
        Cheng Ru group member."""
        if prize.associated_drawer != MA_JIAQI:
            return False
        return (
            len(self.last_two_draw_results) == _HISTORY_LENGTH
            and not any(self.last_two_draw_results)
        )

    def _get_tiers(self, prize: Prize) -> tuple[list[User], list[User]]:
        """Return (primary tier, avoidance tier). Draws come from primary first."""
        available = [user for user in self.users if not self.is_winner(user)]

        if self.is_protection_active(prize):
            forced = [user for user in available if user.department == PROTECTED_GROUP]
            return forced, []

        if prize.associated_drawer == LI_BIN:
            return available, []

        avoid = set(prize.avoid_groups)
        primary = [user for user in available if user.department not in avoid]
        avoided = [user for user in available if user.department in avoid]
        return primary, avoided

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Eligible users in draw priority order (non-avoided first)."""
        primary, avoided = self._get_tiers(prize)
        return primary + avoided

    def draw_one(self, prize: Prize) -> Winner | None:
        """Draw one winner for the prize, or None if no one is eligible."""
        primary, avoided = self._get_tiers(prize)
        tier = primary or avoided
        if not tier:
            return None
        user = self._rng.choice(tier)
        return self.result_manager.add_winner(user, prize)

    def finish_round(self, prize: Prize, round_winners: list[Winner]) -> None:
        """Record the outcome of a finished round for the protection rule."""
        if prize.associated_drawer not in PROTECTION_TRIGGER_DRAWERS:
            return
        had_protected_member = any(
            winner.user.department == PROTECTED_GROUP for winner in round_winners
        )
        self.last_two_draw_results.append(had_protected_member)
        del self.last_two_draw_results[:-_HISTORY_LENGTH]
