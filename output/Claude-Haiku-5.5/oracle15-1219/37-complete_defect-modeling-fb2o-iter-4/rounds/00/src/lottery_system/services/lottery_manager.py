"""Lottery rule engine: eligibility pools, fallback mechanism and drawing."""

import random
from typing import List, Optional

from lottery_system.config import (
    CHENG_RU_GROUP,
    FALLBACK_DRAWER,
    FALLBACK_HISTORY_LENGTH,
    FALLBACK_TRIGGER_DRAWERS,
    SPECIAL_DRAWER,
)
from lottery_system.models import Prize, User


class LotteryManager:
    """Performs draws while enforcing the lottery rules."""

    def __init__(self, users, rng=None):
        self._users: List[User] = list(users)
        self._winner_names = set()
        self._rng = rng if rng is not None else random.Random()
        # Results of recent draws by Chen Qixian / Jin Duo:
        # True if the winner belonged to the Cheng Ru group.
        self.last_two_draw_results: List[bool] = []

    def is_fallback_active(self) -> bool:
        """Fallback is active when the last two results of the trigger persons had no Cheng Ru member."""
        if len(self.last_two_draw_results) < FALLBACK_HISTORY_LENGTH:
            return False
        recent = self.last_two_draw_results[-FALLBACK_HISTORY_LENGTH:]
        return not any(recent)

    def describe_rule(self, prize: Prize) -> str:
        """Human-readable description of the rule applied to this prize."""
        drawer = prize.associated_drawer
        if drawer == FALLBACK_DRAWER and self.is_fallback_active():
            return (f"Cheng Ru group protection active: only '{CHENG_RU_GROUP}' members "
                    f"are eligible; previous winners are excluded.")
        if drawer == SPECIAL_DRAWER:
            return ("Special rule (Li Bin): only previous winners are excluded; "
                    "avoidance groups are not applied.")
        avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
        return f"Previous winners are excluded; avoidance groups: {avoid}."

    def _get_eligible_pool(self, prize: Prize) -> List[User]:
        """Return the users who may win this prize right now."""
        available = [u for u in self._users if u.name not in self._winner_names]
        drawer = prize.associated_drawer

        if drawer == FALLBACK_DRAWER and self.is_fallback_active():
            return [u for u in available if u.department == CHENG_RU_GROUP]

        if drawer == SPECIAL_DRAWER:
            return available

        avoid = set(prize.avoid_groups)
        return [u for u in available if u.department not in avoid]

    def get_eligible_pool(self, prize: Prize) -> List[User]:
        """Public accessor for the eligible pool."""
        return self._get_eligible_pool(prize)

    def draw_one(self, prize: Prize) -> Optional[User]:
        """Draw a single winner for the prize. Returns None if no eligible person remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = self._rng.choice(pool)
        self._winner_names.add(winner.name)

        if prize.associated_drawer in FALLBACK_TRIGGER_DRAWERS:
            self.last_two_draw_results.append(winner.department == CHENG_RU_GROUP)
            self.last_two_draw_results = self.last_two_draw_results[-FALLBACK_HISTORY_LENGTH:]

        return winner

    def has_won(self, user: User) -> bool:
        """Whether the user has already won in this session."""
        return user.name in self._winner_names
