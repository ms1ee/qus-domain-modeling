"""Lottery rule engine: eligibility pools, fallback protection and draws."""

from __future__ import annotations

import random

from lottery_system.models import (
    CHENG_RU_GROUP,
    FALLBACK_DRAWER,
    PROTECTION_DRAWERS,
    SPECIAL_DRAWER,
    Prize,
    User,
)


class LotteryManager:
    """Performs draws while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self.winners: list[User] = []
        # Results (True = contained a Cheng Ru group member) of the most recent
        # draws by Chen Qixian and Jin Duo, at most two entries.
        self.last_two_draw_results: list[bool] = []

    def _fallback_active(self) -> bool:
        """Fallback is active when the last two protection results had no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def has_won(self, user: User) -> bool:
        """Return True if the user has already won any prize."""
        return user.name in self._winner_names

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Compute the users who may win the given prize."""
        # Basic filtering: exclude all previous winners (any prize type).
        pool = [user for user in self._users if user.name not in self._winner_names]

        # Fallback (Cheng Ru group protection): overrides avoidance groups.
        if prize.associated_drawer == FALLBACK_DRAWER and self._fallback_active():
            return [user for user in pool if user.department == CHENG_RU_GROUP]

        # Special rule: Li Bin's prizes only filter previous winners.
        if prize.associated_drawer == SPECIAL_DRAWER:
            return pool

        # Standard avoidance groups.
        if prize.avoid_groups:
            avoided = set(prize.avoid_groups)
            pool = [user for user in pool if user.department not in avoided]
        return pool

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = random.choice(pool)
        self._winner_names.add(winner.name)
        self.winners.append(winner)

        if prize.associated_drawer in PROTECTION_DRAWERS:
            self.last_two_draw_results.append(winner.department == CHENG_RU_GROUP)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner

    def describe_rule(self, prize: Prize) -> str:
        """Human readable rule description for a prize round."""
        drawer = prize.associated_drawer
        drawer_text = f"Lottery person: {drawer}" if drawer else "Lottery person: not specified"
        rules = ["previous winners are excluded"]

        if drawer == SPECIAL_DRAWER:
            rules.append("special rule: avoidance groups are not applied")
        elif prize.avoid_groups:
            rules.append("avoided groups: " + ", ".join(prize.avoid_groups))

        if drawer == FALLBACK_DRAWER:
            status = "ACTIVE" if self._fallback_active() else "inactive"
            rules.append(
                f"Cheng Ru group protection ({status}): if neither of the last two "
                "Chen Qixian/Jin Duo results contained a Cheng Ru group member, "
                "only Cheng Ru group members are eligible"
            )
        return drawer_text + "; " + "; ".join(rules)
