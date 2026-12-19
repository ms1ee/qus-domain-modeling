"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User

FALLBACK_PROTECTED_GROUP = "Cheng Ru Group"
FALLBACK_SOURCE_DRAWERS = ("Chen Qixian", "Jin Duo")
FALLBACK_TARGET_DRAWER = "Ma Jiaqi"
SPECIAL_DRAWER = "Li Bin"
FALLBACK_HISTORY_SIZE = 2


def _key(text: str | None) -> str:
    return (text or "").strip().casefold()


class LotteryManager:
    """Applies the lottery rules and tracks winners to prevent duplicates."""

    def __init__(self, users: list[User]):
        self.users: list[User] = list(users)
        # Per-round results of the source lottery persons: True if the round
        # produced at least one Cheng Ru group member. Keeps only the last two.
        self.last_two_draw_results: list[bool] = []
        self._winner_keys: set[str] = set()

    # ----- winner tracking -------------------------------------------------
    def is_winner(self, user: User) -> bool:
        return _key(user.name) in self._winner_keys

    @staticmethod
    def _is_protected(user: User) -> bool:
        return _key(user.department) == _key(FALLBACK_PROTECTED_GROUP)

    # ----- rule evaluation -------------------------------------------------
    def is_fallback_active(self, prize: Prize) -> bool:
        """Fallback applies to Ma Jiaqi's prize when the two most recent
        source-drawer rounds (Chen Qixian, Jin Duo) produced no protected members."""
        if _key(prize.associated_drawer) != _key(FALLBACK_TARGET_DRAWER):
            return False
        history = self.last_two_draw_results
        if len(history) < FALLBACK_HISTORY_SIZE:
            return False
        return not any(history[-FALLBACK_HISTORY_SIZE:])

    def is_special(self, prize: Prize) -> bool:
        return _key(prize.associated_drawer) == _key(SPECIAL_DRAWER)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [user for user in self.users if not self.is_winner(user)]

        # Fallback protection overrides avoidance groups.
        if self.is_fallback_active(prize):
            return [user for user in available if self._is_protected(user)]

        # Special rule: only previous winners are filtered.
        if self.is_special(prize):
            return available

        avoided = {_key(group) for group in prize.avoid_groups if _key(group)}
        return [user for user in available if _key(user.department) not in avoided]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        return self._get_eligible_pool(prize)

    def describe_rules(self, prize: Prize) -> str:
        parts = ["previous winners are excluded"]
        if prize.associated_drawer:
            parts.insert(0, f"lottery person: {prize.associated_drawer}")
        if self.is_fallback_active(prize):
            parts.append(
                f"fallback protection: only {FALLBACK_PROTECTED_GROUP} members are eligible"
            )
        elif self.is_special(prize):
            parts.append("special rule: avoidance groups are not applied")
        elif prize.avoid_groups:
            parts.append("avoided groups: " + ", ".join(prize.avoid_groups))
        return "; ".join(parts)

    # ----- drawing ---------------------------------------------------------
    def draw_one(self, prize: Prize) -> User | None:
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._winner_keys.add(_key(winner.name))
        return winner

    def end_round(self, prize: Prize, winners: list[User]) -> None:
        """Update fallback history after a round finishes."""
        source_keys = {_key(name) for name in FALLBACK_SOURCE_DRAWERS}
        if _key(prize.associated_drawer) in source_keys and winners:
            hit = any(self._is_protected(winner) for winner in winners)
            self.last_two_draw_results.append(hit)
            self.last_two_draw_results = self.last_two_draw_results[-FALLBACK_HISTORY_SIZE:]
