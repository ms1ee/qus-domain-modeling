"""Lottery rule engine: eligibility pools, fallback protection and drawing."""

import random

from lottery_system.models import (
    CHENG_RU_GROUP,
    DRAWER_CHEN_QIXIAN,
    DRAWER_JIN_DUO,
    DRAWER_LI_BIN,
    DRAWER_MA_JIAQI,
    Prize,
    User,
)
from lottery_system.services.result_manager import ResultManager

_PROTECTION_TRIGGER_DRAWERS = (DRAWER_CHEN_QIXIAN, DRAWER_JIN_DUO)


def _norm(name: str | None) -> str:
    return (name or "").strip().casefold()


class LotteryManager:
    """Applies the lottery rules and performs draws for a set of participants."""

    def __init__(self, users):
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        # Results (True = winner belonged to Cheng Ru group) of the last two
        # draws made by Chen Qixian / Jin Duo.
        self.last_two_draw_results: list[bool] = []
        self._winner_names: set[str] = set()

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def has_won(self, user: User) -> bool:
        """Return True if the user has already won any prize."""
        return user.name in self._winner_names

    def _available_users(self) -> list[User]:
        return [u for u in self.users if not self.has_won(u)]

    def _is_drawer(self, prize: Prize, drawer_name: str) -> bool:
        return _norm(prize.associated_drawer) == _norm(drawer_name)

    def _cheng_ru_protection_active(self) -> bool:
        """Protection triggers when the last two Chen/Jin draws had no Cheng Ru winner."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    # ------------------------------------------------------------------ #
    # Rule engine
    # ------------------------------------------------------------------ #
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users eligible for the next draw of the given prize.

        Rules, in order:
        1. Previous winners are always excluded.
        2. Fallback (Cheng Ru protection): if Ma Jiaqi is the lottery person and the
           last two Chen Qixian / Jin Duo draws had no Cheng Ru group winner, the pool
           is limited to Cheng Ru group members (even if it is an avoidance group).
        3. Special rule: when the lottery person is Li Bin, avoidance groups are ignored.
        4. Otherwise, members of the prize's avoidance groups are excluded from the
           primary pool; they are only drawn once the primary pool is exhausted.
        """
        available = self._available_users()

        if self._is_drawer(prize, DRAWER_MA_JIAQI) and self._cheng_ru_protection_active():
            protected = [u for u in available if u.department == CHENG_RU_GROUP]
            if protected:
                return protected

        if self._is_drawer(prize, DRAWER_LI_BIN):
            return available

        avoid = set(prize.avoid_groups)
        primary = [u for u in available if u.department not in avoid]
        if primary:
            return primary
        return [u for u in available if u.department in avoid]

    def get_eligible_count(self, prize: Prize) -> int:
        """Number of users currently eligible for the prize."""
        return len(self._get_eligible_pool(prize))

    # ------------------------------------------------------------------ #
    # Drawing
    # ------------------------------------------------------------------ #
    def draw_winner(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._record(winner, prize)
        return winner

    def _record(self, winner: User, prize: Prize) -> None:
        self._winner_names.add(winner.name)
        self.result_manager.add_winner(winner, prize)

        if any(self._is_drawer(prize, d) for d in _PROTECTION_TRIGGER_DRAWERS):
            self.last_two_draw_results.append(winner.department == CHENG_RU_GROUP)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif self._is_drawer(prize, DRAWER_MA_JIAQI):
            # Ma Jiaqi's draw ends the protection sequence; reset it.
            self.last_two_draw_results = []
