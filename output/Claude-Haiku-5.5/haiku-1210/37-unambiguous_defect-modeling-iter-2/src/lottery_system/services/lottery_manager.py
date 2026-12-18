"""Lottery rule engine: eligibility filtering, special rules and fallback."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
FALLBACK_TARGET_DRAWER = "Ma Jiaqi"
FALLBACK_TRIGGER_DRAWERS = ("Chen Qixian", "Jin Duo")


class LotteryManager:
    """Performs lottery draws while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        # Results (True = contained a Cheng Ru Group member) of the most recent
        # draws by the fallback trigger lottery persons, newest last.
        self.last_two_draw_results: list[bool] = []

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _normalize(value: str) -> str:
        return value.strip().lower()

    def _is_cheng_ru_member(self, user: User) -> bool:
        return self._normalize(user.department) == self._normalize(CHENG_RU_GROUP)

    def _available_users(self) -> list[User]:
        return [u for u in self._users if u.name not in self._winner_names]

    def is_fallback_active(self, prize: Prize) -> bool:
        """True when Cheng Ru Group protection applies to this prize's round."""
        return (
            prize.associated_drawer == FALLBACK_TARGET_DRAWER
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    # ------------------------------------------------------------------ #
    # Rule engine
    # ------------------------------------------------------------------ #
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        available = self._available_users()

        # Special rule: Li Bin's rounds use relaxed filtering (avoidance groups
        # are not applied). Previous winners are still excluded.
        if prize.associated_drawer == LI_BIN:
            return available

        # Fallback rule: force the pool to Cheng Ru Group members, even if the
        # group is in the prize's avoidance groups.
        if self.is_fallback_active(prize):
            forced = [u for u in available if self._is_cheng_ru_member(u)]
            if forced:
                return forced

        # Basic rule: exclude members of avoidance groups.
        avoid = {self._normalize(g) for g in prize.avoid_groups}
        return [u for u in available if self._normalize(u.department) not in avoid]

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        parts: list[str] = []
        if prize.associated_drawer == LI_BIN:
            parts.append("Relaxed rules: avoidance groups are not applied")
        elif prize.avoid_groups:
            parts.append(f"Avoid groups: {', '.join(prize.avoid_groups)}")
        else:
            parts.append("No avoidance groups")
        parts.append("previous winners excluded")
        if self.is_fallback_active(prize):
            parts.append(
                f"Cheng Ru Group protection active: only {CHENG_RU_GROUP} members eligible"
            )
        return "; ".join(parts)

    # ------------------------------------------------------------------ #
    # Drawing
    # ------------------------------------------------------------------ #
    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if pool is empty."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._winner_names.add(winner.name)
        return winner

    def complete_round(self, prize: Prize, winners: list[User]) -> None:
        """Update fallback state after a round has finished (or been terminated)."""
        drawer = prize.associated_drawer
        if drawer in FALLBACK_TRIGGER_DRAWERS:
            contains_cheng_ru = any(self._is_cheng_ru_member(u) for u in winners)
            self.last_two_draw_results.append(contains_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == FALLBACK_TARGET_DRAWER:
            # The protection has been consumed; start counting again.
            self.last_two_draw_results = []
