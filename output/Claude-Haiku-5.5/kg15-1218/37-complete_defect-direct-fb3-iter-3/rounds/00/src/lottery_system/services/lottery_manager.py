"""Lottery rule engine: eligibility filtering, drawing and fallback protection."""

from __future__ import annotations

import random

from lottery_system.config import CHENG_RU_GROUP, CHEN_QIXIAN, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User

# Lottery persons whose round results feed the Cheng Ru group protection check.
FALLBACK_HISTORY_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
# Lottery person whose prize pool is forcibly limited when the fallback triggers.
FALLBACK_TARGET_DRAWER = MA_JIAQI


class LotteryManager:
    """Runs lottery draws while enforcing all rule engine constraints."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_set: set[User] = set()
        self._winners: list[User] = []
        # Whether each of the last (up to two) Chen Qixian / Jin Duo rounds
        # contained at least one Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.SystemRandom()

    @property
    def winners(self) -> list[User]:
        """All winners drawn so far, in drawing order."""
        return list(self._winners)

    def is_winner(self, user: User) -> bool:
        """True if the user has already won any prize."""
        return user in self._winner_set

    def _is_fallback_active(self, prize: Prize) -> bool:
        return (
            prize.associated_drawer == FALLBACK_TARGET_DRAWER
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Compute candidates eligible for the next draw of the given prize."""
        # Anti-duplication and basic filtering: exclude all previous winners.
        available = [user for user in self._users if user not in self._winner_set]

        # Special rule: Li Bin only filters previous winners.
        if prize.associated_drawer == LI_BIN:
            return available

        # Fallback (Cheng Ru group protection): restrict pool to Cheng Ru members,
        # overriding avoidance groups. If no Cheng Ru member is left, the normal
        # rules apply so the round can still proceed.
        if self._is_fallback_active(prize):
            protected = [user for user in available if user.department == CHENG_RU_GROUP]
            if protected:
                return protected

        # Normal rule: exclude members of avoidance groups.
        avoid = set(prize.avoid_groups)
        return [user for user in available if user.department not in avoid]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the eligible candidate pool of a prize."""
        return self._get_eligible_pool(prize)

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no candidate is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_set.add(winner)
        self._winners.append(winner)
        return winner

    def finish_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Update fallback history after a prize round completes."""
        drawer = prize.associated_drawer
        if drawer in FALLBACK_HISTORY_DRAWERS:
            has_cheng_ru = any(user.department == CHENG_RU_GROUP for user in round_winners)
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == FALLBACK_TARGET_DRAWER:
            # The fallback window is consumed by the next lottery person's round.
            self.last_two_draw_results = []
