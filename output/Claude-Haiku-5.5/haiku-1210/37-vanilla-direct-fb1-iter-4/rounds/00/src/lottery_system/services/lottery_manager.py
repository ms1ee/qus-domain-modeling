"""Lottery rule engine and draw execution."""

from __future__ import annotations

import random

from lottery_system.constants import (
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    is_cheng_ru_group,
    normalize,
    same_person,
)
from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager


class LotteryManager:
    """Applies lottery rules and draws winners for each prize."""

    def __init__(self, users, rng: random.Random | None = None) -> None:
        self.users: list[User] = list(users)
        self.last_two_draw_results: list[bool] = []
        self.result_manager = ResultManager()
        self._rng = rng if rng is not None else random.Random()
        self._winner_keys: set[str] = set()

    def is_winner(self, user: User) -> bool:
        """Return True if the user has already won a prize."""
        return normalize(user.name) in self._winner_keys

    def fallback_active(self) -> bool:
        """Cheng Ru group protection: last two results (Chen/Jin) have no Cheng Ru winner."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Compute the candidates eligible for the prize at this moment."""
        available = [u for u in self.users if not self.is_winner(u)]
        drawer = prize.associated_drawer

        # Special rule: Li Bin only excludes previous winners.
        if same_person(drawer, LI_BIN):
            return available

        # Fallback rule: Ma Jiaqi's pool is forced to Cheng Ru group members.
        if same_person(drawer, MA_JIAQI) and self.fallback_active():
            return [u for u in available if is_cheng_ru_group(u.department)]

        # Basic rule: exclude previous winners and avoidance groups.
        avoid = {normalize(g) for g in prize.avoid_groups}
        return [u for u in available if normalize(u.department) not in avoid]

    def draw_winner(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None when no candidate is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        user = self._rng.choice(pool)
        self._winner_keys.add(normalize(user.name))
        self.result_manager.add_winner(user, prize)

        drawer = prize.associated_drawer
        if same_person(drawer, CHEN_QIXIAN) or same_person(drawer, JIN_DUO):
            self.last_two_draw_results.append(is_cheng_ru_group(user.department))
            del self.last_two_draw_results[:-2]
        return user

    def complete_round(self, prize: Prize) -> None:
        """Finish a round. Ma Jiaqi's round consumes the Cheng Ru protection state."""
        if same_person(prize.associated_drawer, MA_JIAQI):
            self.last_two_draw_results = []
