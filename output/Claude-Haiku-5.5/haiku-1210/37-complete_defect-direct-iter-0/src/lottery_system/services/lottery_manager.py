"""Lottery rule engine: eligibility pool computation and winner drawing."""

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    same_name,
)


class LotteryManager:
    """Runs draws while enforcing all lottery rules."""

    def __init__(self, users: list[User], rng: random.Random | None = None):
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self._rng = rng if rng is not None else random.Random()
        # Results (True = a Cheng Ru Group member won) of the most recent
        # draws by Chen Qixian / Jin Duo, keeping at most the last two.
        self.last_two_draw_results: list[bool] = []
        self.winners: list[User] = []

    def _is_cheng_ru_protection_active(self) -> bool:
        """Protection applies when the last two results both had no Cheng Ru Group winner."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Compute the users eligible for the given prize."""
        pool = [u for u in self._users if u.name not in self._winner_names]
        drawer = prize.associated_drawer

        # Fallback: forced restriction to Cheng Ru Group; avoidance groups are ignored.
        if same_name(drawer, MA_JIAQI) and self._is_cheng_ru_protection_active():
            return [u for u in pool if same_name(u.department, CHENG_RU_GROUP)]

        # Special rule: Li Bin only filters previous winners.
        if same_name(drawer, LI_BIN):
            return pool

        avoid = list(prize.avoid_groups)
        return [u for u in pool if not any(same_name(u.department, g) for g in avoid)]

    def draw(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible candidate exists."""
        pool = self._get_eligible_pool(prize)
        winner = self._rng.choice(pool) if pool else None
        drawer = prize.associated_drawer

        if winner is not None:
            self._winner_names.add(winner.name)
            self.winners.append(winner)

        if same_name(drawer, CHEN_QIXIAN) or same_name(drawer, JIN_DUO):
            self.last_two_draw_results.append(
                winner is not None and same_name(winner.department, CHENG_RU_GROUP)
            )
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif same_name(drawer, MA_JIAQI) and winner is not None:
            # Ma Jiaqi's turn consumes the protection window.
            self.last_two_draw_results = []

        return winner
