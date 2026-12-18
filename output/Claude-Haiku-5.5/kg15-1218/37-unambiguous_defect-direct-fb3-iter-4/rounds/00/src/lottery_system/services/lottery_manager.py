"""Lottery rule engine: eligibility filtering and winner drawing."""

import random

from lottery_system.constants import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
)
from lottery_system.models import Prize, User


class LotteryManager:
    """Applies lottery rules and draws winners."""

    FALLBACK_DRAWER = MA_JIAQI
    RELAXED_DRAWER = LI_BIN
    TRACKED_DRAWERS = (CHEN_QIXIAN, JIN_DUO)

    def __init__(self, users):
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        # Whether each of the most recent draws by Chen Qixian / Jin Duo
        # produced a Cheng Ru group member (at most the last two entries kept).
        self.last_two_draw_results: list[bool] = []
        self._winner_names: set[str] = set()

    def _remaining_users(self) -> list[User]:
        """Users who have not won any prize yet (anti-duplication)."""
        return [u for u in self.users if u.name not in self._winner_names]

    def _fallback_active(self, prize: Prize) -> bool:
        """Cheng Ru group protection: triggered when the last two results have no Cheng Ru member."""
        return (
            prize.associated_drawer == self.FALLBACK_DRAWER
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Compute the list of users eligible to win the given prize."""
        candidates = self._remaining_users()

        # Special rule: relaxed filtering for Li Bin (avoidance groups not applied).
        if prize.associated_drawer == self.RELAXED_DRAWER:
            return candidates

        # Fallback: force Cheng Ru group members, even if it is an avoidance group.
        if self._fallback_active(prize):
            cheng_ru = [u for u in candidates if u.department == CHENG_RU_GROUP]
            if cheng_ru:
                return cheng_ru

        # Basic rule: exclude previous winners and avoidance groups.
        return [u for u in candidates if u.department not in prize.avoid_groups]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the eligible pool."""
        return self._get_eligible_pool(prize)

    def is_winner(self, user: User) -> bool:
        return user.name in self._winner_names

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self.winners.append(winner)
        self._winner_names.add(winner.name)

        if prize.associated_drawer in self.TRACKED_DRAWERS:
            self.last_two_draw_results.append(winner.department == CHENG_RU_GROUP)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner
