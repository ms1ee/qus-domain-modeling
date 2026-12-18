"""Lottery rule engine: eligibility pools, special rules and draws."""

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
)
from lottery_system.services.result_manager import ResultManager


class LotteryManager:
    """Runs draws while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winner_names: set[str] = set()
        # Records whether each recent draw by Chen Qixian / Jin Duo hit a Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []
        self.result_manager = ResultManager()

    # ----- helpers -------------------------------------------------------

    @staticmethod
    def _is_drawer(prize: Prize, drawer: str) -> bool:
        return prize.associated_drawer is not None and normalize(prize.associated_drawer) == normalize(drawer)

    @staticmethod
    def _avoid_set(prize: Prize) -> set[str]:
        return {normalize(group) for group in prize.avoid_groups}

    def _available(self) -> list[User]:
        return [user for user in self.users if user.name not in self.winner_names]

    def _is_forced_round(self, prize: Prize) -> bool:
        """Cheng Ru group protection: applies to Ma Jiaqi's prize when the two previous
        Chen Qixian / Jin Duo draws produced no Cheng Ru group winners."""
        if not self._is_drawer(prize, MA_JIAQI):
            return False
        if len(self.last_two_draw_results) != 2 or any(self.last_two_draw_results):
            return False
        return any(is_cheng_ru(user) for user in self._available())

    def is_fallback_active(self, prize: Prize) -> bool:
        return self._is_forced_round(prize)

    # ----- pools ---------------------------------------------------------

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = self._available()

        if self._is_drawer(prize, LI_BIN):
            # Special rule: only previous winners are filtered.
            return available

        if self._is_forced_round(prize):
            return [user for user in available if is_cheng_ru(user)]

        avoid = self._avoid_set(prize)
        return [user for user in available if normalize(user.department) not in avoid]

    def _get_fallback_pool(self, prize: Prize) -> list[User]:
        """Members of avoidance groups: eligible, but drawn only after all other members."""
        if self._is_drawer(prize, LI_BIN) or self._is_forced_round(prize):
            return []
        avoid = self._avoid_set(prize)
        if not avoid:
            return []
        return [user for user in self._available() if normalize(user.department) in avoid]

    # ----- draws ---------------------------------------------------------

    def draw(self, prize: Prize) -> User | None:
        candidates = self._get_eligible_pool(prize)
        if not candidates:
            candidates = self._get_fallback_pool(prize)
        if not candidates:
            return None
        winner = random.choice(candidates)
        self._record_draw(prize, winner)
        return winner

    def _record_draw(self, prize: Prize, winner: User) -> None:
        self.winner_names.add(winner.name)
        self.result_manager.add_winner(winner, prize)
        if self._is_drawer(prize, CHEN_QIXIAN) or self._is_drawer(prize, JIN_DUO):
            self.last_two_draw_results = (self.last_two_draw_results + [is_cheng_ru(winner)])[-2:]
