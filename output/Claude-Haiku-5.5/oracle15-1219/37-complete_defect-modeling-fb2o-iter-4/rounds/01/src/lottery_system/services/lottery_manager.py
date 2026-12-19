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
        # Committed round-level results of Chen Qixian / Jin Duo rounds:
        # True if the round produced at least one Cheng Ru group member.
        self._history: List[bool] = []
        # Round currently in progress for a trigger lottery person.
        self._pending_prize: Optional[Prize] = None
        self._pending_hit: bool = False

    # ------------------------------------------------------------ fallback state
    @property
    def last_two_draw_results(self) -> List[bool]:
        """Most recent round-level results of the trigger lottery persons."""
        return self._effective_history(None)

    @last_two_draw_results.setter
    def last_two_draw_results(self, value) -> None:
        self._history = [bool(v) for v in value][-FALLBACK_HISTORY_LENGTH:]
        self._pending_prize = None
        self._pending_hit = False

    def _effective_history(self, current_prize: Optional[Prize]) -> List[bool]:
        """History including the pending round, unless it belongs to current_prize."""
        history = list(self._history)
        if self._pending_prize is not None and self._pending_prize is not current_prize:
            history.append(self._pending_hit)
        return history[-FALLBACK_HISTORY_LENGTH:]

    def _commit_pending(self) -> None:
        if self._pending_prize is None:
            return
        self._history.append(self._pending_hit)
        self._history = self._history[-FALLBACK_HISTORY_LENGTH:]
        self._pending_prize = None
        self._pending_hit = False

    def is_fallback_active(self, current_prize: Optional[Prize] = None) -> bool:
        """Fallback is active when the last two trigger-person results had no Cheng Ru member."""
        recent = self._effective_history(current_prize)
        if len(recent) < FALLBACK_HISTORY_LENGTH:
            return False
        return not any(recent)

    # ------------------------------------------------------------------ rules
    def describe_rule(self, prize: Prize) -> str:
        """Human-readable description of the rule applied to this prize."""
        drawer = prize.associated_drawer
        if drawer == FALLBACK_DRAWER and self.is_fallback_active(prize):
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

        if drawer == FALLBACK_DRAWER and self.is_fallback_active(prize):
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
            if self._pending_prize is not prize:
                self._commit_pending()
                self._pending_prize = prize
                self._pending_hit = False
            if winner.department == CHENG_RU_GROUP:
                self._pending_hit = True

        return winner

    def has_won(self, user: User) -> bool:
        """Whether the user has already won in this session."""
        return user.name in self._winner_names
