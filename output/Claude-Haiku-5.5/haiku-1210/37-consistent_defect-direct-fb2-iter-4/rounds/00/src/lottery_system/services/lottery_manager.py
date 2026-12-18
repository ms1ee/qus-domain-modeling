"""Lottery rule engine: eligibility filtering, avoidance groups, fallback protection."""
from __future__ import annotations

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    is_cheng_ru,
    normalize,
    same_name,
)
from lottery_system.services.result_manager import ResultManager


class LotteryManager:
    def __init__(self, users: list[User], seed: int | None = None) -> None:
        self._users = list(users)
        self.result_manager = ResultManager()
        # Results (True = contained a Cheng Ru group member) of the two most recent
        # rounds run by Chen Qixian / Jin Duo.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random(seed)

    @property
    def users(self) -> list[User]:
        return list(self._users)

    def _winner_names(self) -> set[str]:
        return {w.user.name for w in self.result_manager.get_all_winners()}

    def _candidates(self) -> list[User]:
        """Basic filter: exclude all previous winners regardless of prize type."""
        winners = self._winner_names()
        return [u for u in self._users if u.name not in winners]

    def _cheng_ru_protection_active(self, prize: Prize) -> bool:
        return (
            same_name(prize.associated_drawer, MA_JIAQI)
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        candidates = self._candidates()
        if same_name(prize.associated_drawer, LI_BIN):
            return candidates
        if self._cheng_ru_protection_active(prize):
            return [u for u in candidates if is_cheng_ru(u)]
        avoid = {normalize(g) for g in prize.avoid_groups}
        return [u for u in candidates if normalize(u.department) not in avoid]

    def _get_deferred_pool(self, prize: Prize) -> list[User]:
        """Avoidance-group members: drawn only after all other members are exhausted."""
        if same_name(prize.associated_drawer, LI_BIN) or self._cheng_ru_protection_active(prize):
            return []
        avoid = {normalize(g) for g in prize.avoid_groups}
        if not avoid:
            return []
        return [u for u in self._candidates() if normalize(u.department) in avoid]

    def draw_one(self, prize: Prize) -> User | None:
        pool = self._get_eligible_pool(prize)
        if not pool:
            pool = self._get_deferred_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self.result_manager.add_winner(user, prize)
        return user

    def finish_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Record fallback-tracking data after a round completes."""
        if same_name(prize.associated_drawer, CHEN_QIXIAN) or same_name(
            prize.associated_drawer, JIN_DUO
        ):
            hit = any(is_cheng_ru(u) for u in round_winners)
            self.last_two_draw_results = (self.last_two_draw_results + [hit])[-2:]
