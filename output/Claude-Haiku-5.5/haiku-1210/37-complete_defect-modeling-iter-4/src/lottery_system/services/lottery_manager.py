"""Lottery rule engine: eligibility filtering, fallback protection and draws."""

import random

from lottery_system.constants import (
    CHENG_RU_GROUP,
    FALLBACK_TARGET_DRAWER,
    FALLBACK_TRACKED_DRAWERS,
    LI_BIN,
)
from lottery_system.models import Prize, User


class LotteryManager:
    """Runs draws while enforcing the lottery rules from the PRD."""

    def __init__(self, users):
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self._winners: list[User] = []
        # Results of the most recent draws by tracked lottery persons
        # (True = the round contained Cheng Ru group members). Max length 2.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    # ----- helpers -------------------------------------------------------

    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return user.department == CHENG_RU_GROUP

    def is_winner(self, user: User) -> bool:
        return user.name in self._winner_names

    def winners(self) -> list[User]:
        return list(self._winners)

    def is_fallback_active(self) -> bool:
        """Fallback triggers when the last two tracked draws both had no Cheng Ru winners."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    # ----- rule engine ---------------------------------------------------

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        # Anti-duplication and basic filtering: previous winners are always excluded.
        pool = [user for user in self._users if not self.is_winner(user)]
        drawer = prize.associated_drawer

        # Special rule: Li Bin only filters previous winners.
        if drawer == LI_BIN:
            return pool

        # Fallback: Ma Jiaqi's pool is forced to Cheng Ru group members,
        # overriding avoidance groups.
        if drawer == FALLBACK_TARGET_DRAWER and self.is_fallback_active():
            return [user for user in pool if self._is_cheng_ru(user)]

        # Default: apply avoidance groups.
        if prize.avoid_groups:
            avoided = set(prize.avoid_groups)
            pool = [user for user in pool if user.department not in avoided]
        return pool

    def count_eligible(self, prize: Prize) -> int:
        return len(self._get_eligible_pool(prize))

    def describe_rule(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        parts: list[str] = []
        drawer = prize.associated_drawer
        if drawer:
            parts.append(f"Lottery person: {drawer}")
        if drawer == LI_BIN:
            parts.append("Only previous winners are excluded (avoidance groups not applied)")
        elif drawer == FALLBACK_TARGET_DRAWER and self.is_fallback_active():
            parts.append(
                f"Fallback protection active: only {CHENG_RU_GROUP} members are eligible"
            )
        else:
            parts.append("Previous winners are excluded")
            if prize.avoid_groups:
                parts.append("Avoided groups: " + ", ".join(prize.avoid_groups))
        return "; ".join(parts)

    # ----- draws ---------------------------------------------------------

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_names.add(user.name)
        self._winners.append(user)
        return user

    def finish_round(self, prize: Prize, winners: list[User]) -> None:
        """Update fallback tracking after a round completes."""
        drawer = prize.associated_drawer
        if drawer in FALLBACK_TRACKED_DRAWERS:
            hit = any(self._is_cheng_ru(user) for user in winners)
            self.last_two_draw_results.append(hit)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == FALLBACK_TARGET_DRAWER:
            # The fallback check has been consumed by this round.
            self.last_two_draw_results = []
