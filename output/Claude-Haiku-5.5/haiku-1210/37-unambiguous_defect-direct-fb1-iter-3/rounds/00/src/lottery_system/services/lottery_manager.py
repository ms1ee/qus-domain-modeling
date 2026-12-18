"""Lottery rule engine."""

import random

from lottery_system.constants import (
    CHENG_RU_GROUP,
    FALLBACK_TARGET_DRAWER,
    FALLBACK_TRIGGER_DRAWERS,
    LI_BIN,
)
from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager


class LotteryManager:
    """Applies lottery rules and draws winners."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        # Per-round result of the Chen Qixian / Jin Duo lottery persons:
        # True if the round contained a Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []
        self._winner_names: set[str] = set()
        self._rng = random.Random()

    @property
    def winners(self) -> list[User]:
        return [w.user for w in self.result_manager.winners]

    def is_fallback_active(self) -> bool:
        """Cheng Ru protection is active when the last two triggering rounds
        both produced no Cheng Ru group winner."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [u for u in self.users if u.name not in self._winner_names]

        if prize.associated_drawer == FALLBACK_TARGET_DRAWER and self.is_fallback_active():
            # Forced restriction; overrides avoidance groups.
            return [u for u in available if u.department == CHENG_RU_GROUP]

        if prize.associated_drawer == LI_BIN:
            # Relaxed rules: avoidance groups are not applied.
            return available

        avoid = {group.strip() for group in prize.avoid_groups}
        return [u for u in available if u.department.strip() not in avoid]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the current eligible pool."""
        return self._get_eligible_pool(prize)

    def draw_next(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_names.add(winner.name)
        self.result_manager.add_winner(winner, prize)
        return winner

    def finish_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Update fallback tracking when a triggering lottery person's round ends."""
        if prize.associated_drawer in FALLBACK_TRIGGER_DRAWERS:
            has_cheng_ru = any(u.department == CHENG_RU_GROUP for u in round_winners)
            self.last_two_draw_results.append(has_cheng_ru)
            del self.last_two_draw_results[:-2]
