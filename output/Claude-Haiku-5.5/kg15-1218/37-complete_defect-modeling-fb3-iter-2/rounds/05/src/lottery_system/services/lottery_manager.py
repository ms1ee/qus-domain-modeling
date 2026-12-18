"""Lottery rule engine."""

import random

from lottery_system.constants import (
    FALLBACK_DRAWER,
    LI_BIN,
    TRACKED_DRAWERS,
    CHENG_RU_GROUP,
    is_cheng_ru_group,
)
from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager


class LotteryManager:
    """Applies lottery rules and draws winners."""

    def __init__(self, users):
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        # Results (True = contained Cheng Ru group member) of the most recent
        # rounds run by the tracked lottery persons, oldest first.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    def _winner_names(self) -> set[str]:
        return {w.user.name for w in self.result_manager.winners}

    def _is_fallback_active(self) -> bool:
        if len(self.last_two_draw_results) < 2:
            return False
        recent = list(self.last_two_draw_results)[-2:]
        return not any(recent)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        winner_names = self._winner_names()
        available = [u for u in self.users if u.name not in winner_names]

        # Cheng Ru group protection: overrides avoidance groups.
        if prize.associated_drawer == FALLBACK_DRAWER and self._is_fallback_active():
            return [u for u in available if is_cheng_ru_group(u.department)]

        # Special rule: Li Bin's lottery only filters previous winners.
        if prize.associated_drawer == LI_BIN:
            return available

        return [u for u in available if u.department not in prize.avoid_groups]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self.result_manager.add_winner(winner, prize)
        return winner

    def record_round_result(self, prize: Prize, round_winners) -> None:
        """Record the finished round's result for the Cheng Ru group protection check."""
        if prize.associated_drawer not in TRACKED_DRAWERS:
            return
        hit = any(is_cheng_ru_group(u.department) for u in round_winners)
        self.last_two_draw_results.append(hit)
        self.last_two_draw_results = self.last_two_draw_results[-2:]

    def describe_rules(self, prize: Prize) -> str:
        """Human readable description of the rules applied to a prize round."""
        parts: list[str] = []
        drawer = prize.associated_drawer
        if drawer:
            parts.append(f"Lottery person: {drawer}.")
        else:
            parts.append("Lottery person: none (general draw).")
        parts.append("Previous winners are excluded.")
        if drawer == LI_BIN:
            parts.append("Avoidance group rules are not applied for this lottery person.")
        elif drawer == FALLBACK_DRAWER and self._is_fallback_active():
            parts.append(
                f"Cheng Ru group protection active: only {CHENG_RU_GROUP} members are eligible."
            )
        elif prize.avoid_groups:
            parts.append("Avoided groups: " + ", ".join(prize.avoid_groups) + ".")
        return " ".join(parts)
