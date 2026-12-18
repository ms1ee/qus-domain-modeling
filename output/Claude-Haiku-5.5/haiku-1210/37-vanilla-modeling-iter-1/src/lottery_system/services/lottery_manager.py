"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""
from __future__ import annotations

import random

from lottery_system.models import Prize, User

SPECIAL_DRAWER_LI_BIN = "Li Bin"
TRIGGER_DRAWERS = ("Chen Qixian", "Jin Duo")
FALLBACK_DRAWER = "Ma Jiaqi"
PROTECTED_GROUP = "Cheng Ru Group"
FALLBACK_WINDOW = 2


class LotteryManager:
    """Holds lottery state for one whole lottery process.

    Winners are tracked across all rounds so the same person can never win twice.
    """

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self.winners: list[User] = []
        # Results (True = winner was a Cheng Ru group member) of the most recent
        # draws made by the trigger lottery persons (Chen Qixian, Jin Duo).
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    @staticmethod
    def _is_drawer(prize: Prize, drawer_name: str) -> bool:
        return prize.associated_drawer is not None and prize.associated_drawer.strip() == drawer_name

    def is_fallback_active(self, prize: Prize) -> bool:
        """True when the prize is drawn by Ma Jiaqi and the last two trigger-person
        results both contain no Cheng Ru group member."""
        if not self._is_drawer(prize, FALLBACK_DRAWER):
            return False
        return (
            len(self.last_two_draw_results) == FALLBACK_WINDOW
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Compute the list of users who may win the given prize right now."""
        candidates = [user for user in self._users if user.name not in self._winner_names]

        # Special rule: Li Bin only filters previous winners.
        if self._is_drawer(prize, SPECIAL_DRAWER_LI_BIN):
            return candidates

        # Fallback: force the pool to Cheng Ru group members (overrides avoidance).
        if self.is_fallback_active(prize):
            protected = [user for user in candidates if user.department == PROTECTED_GROUP]
            if protected:
                return protected

        # Basic rule: exclude avoidance groups of this prize.
        if prize.avoid_groups:
            avoid = set(prize.avoid_groups)
            candidates = [user for user in candidates if user.department not in avoid]
        return candidates

    def draw(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if nobody is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_names.add(winner.name)
        self.winners.append(winner)

        if any(self._is_drawer(prize, drawer) for drawer in TRIGGER_DRAWERS):
            self.last_two_draw_results.append(winner.department == PROTECTED_GROUP)
            self.last_two_draw_results = self.last_two_draw_results[-FALLBACK_WINDOW:]
        return winner

    def has_won(self, user: User) -> bool:
        """Return True if the user has already won in this lottery process."""
        return user.name in self._winner_names
