"""Lottery rule engine: eligibility filtering, special rules and fallback."""
from __future__ import annotations

import random

from lottery_system.common import (
    FALLBACK_DRAWER,
    FALLBACK_TRIGGER_DRAWERS,
    PROTECTED_GROUP,
    SPECIAL_RULE_DRAWER,
    normalize,
)
from lottery_system.models import Prize, User


class LotteryManager:
    """Draws winners one at a time while enforcing all lottery rules.

    last_two_draw_results holds, for the two most recent rounds run by the
    trigger lottery persons (Chen Qixian, Jin Duo), whether that round produced
    at least one Cheng Ru Group member. When both are False, the next round for
    Ma Jiaqi is forcibly limited to Cheng Ru Group members. The window is reset
    once a Ma Jiaqi round has been completed.
    """

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self._users: list[User] = list(users)
        self._rng = rng or random.Random()
        self._winner_keys: set[str] = set()
        self.last_two_draw_results: list[bool] = []

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _is_protected(user: User) -> bool:
        return normalize(user.department) == normalize(PROTECTED_GROUP)

    def _is_available(self, user: User) -> bool:
        return normalize(user.name) not in self._winner_keys

    def is_fallback_active(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(
            self.last_two_draw_results
        )

    @staticmethod
    def _drawer_key(prize: Prize) -> str:
        return normalize(prize.associated_drawer)

    # ---------------------------------------------------------- eligibility
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        candidates = [user for user in self._users if self._is_available(user)]
        drawer = self._drawer_key(prize)

        if drawer == normalize(FALLBACK_DRAWER) and self.is_fallback_active():
            # Forced to Cheng Ru Group, even if it is an avoidance group.
            return [user for user in candidates if self._is_protected(user)]

        if drawer == normalize(SPECIAL_RULE_DRAWER):
            # Special rule: only previous winners are filtered out.
            return candidates

        avoided = {normalize(group) for group in prize.avoid_groups}
        return [
            user for user in candidates if normalize(user.department) not in avoided
        ]

    def describe_rules(self, prize: Prize) -> str:
        drawer = self._drawer_key(prize)
        if drawer == normalize(SPECIAL_RULE_DRAWER):
            return (
                "Previous winners are excluded only (special rule for Li Bin; "
                "avoidance groups are not applied)"
            )
        if drawer == normalize(FALLBACK_DRAWER) and self.is_fallback_active():
            return (
                f"Cheng Ru Group protection active: only {PROTECTED_GROUP} members "
                "who have not won yet are eligible (avoidance groups ignored)"
            )
        text = "Previous winners are excluded"
        if prize.avoid_groups:
            text += "; avoided groups: " + ", ".join(prize.avoid_groups)
        return text

    # -------------------------------------------------------------- drawing
    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single eligible winner. Returns None if nobody is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_keys.add(normalize(user.name))
        return user

    def finish_round(self, prize: Prize, winners: list[User]) -> None:
        """Update the fallback tracking after a round has completed."""
        drawer = self._drawer_key(prize)
        if drawer in {normalize(name) for name in FALLBACK_TRIGGER_DRAWERS}:
            hit = any(self._is_protected(user) for user in winners)
            self.last_two_draw_results.append(hit)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == normalize(FALLBACK_DRAWER):
            self.last_two_draw_results = []
