"""Lottery rule engine: eligibility filtering, special rules and fallback protection."""
from __future__ import annotations

import random

from lottery_system.models import Prize, User

PROTECTED_GROUP = "Cheng Ru Group"
RELAXED_DRAWER = "Li Bin"
FALLBACK_DRAWER = "Ma Jiaqi"
WATCHED_DRAWERS = ("Chen Qixian", "Jin Duo")


def _same(a: str | None, b: str | None) -> bool:
    if a is None or b is None:
        return False
    return a.strip().casefold() == b.strip().casefold()


class LotteryManager:
    """Draws winners while enforcing the lottery rules."""

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self._rng: random.Random = rng or random.Random()
        # Results of the last two draws by watched lottery persons:
        # True if that draw contained at least one Cheng Ru Group member.
        self.last_two_draw_results: list[bool] = []

    @property
    def users(self) -> list[User]:
        return list(self._users)

    def has_won(self, user: User) -> bool:
        return user.name in self._winner_names

    def is_fallback_active(self, prize: Prize) -> bool:
        """Fallback applies when the drawer is Ma Jiaqi and the two most recent
        watched draw results both contain no Cheng Ru Group member."""
        if not _same(prize.associated_drawer, FALLBACK_DRAWER):
            return False
        if len(self.last_two_draw_results) < 2:
            return False
        last_two = self.last_two_draw_results[-2:]
        return not any(last_two)

    def has_eligible(self, prize: Prize) -> bool:
        return bool(self._get_eligible_pool(prize))

    def _is_protected(self, user: User) -> bool:
        return _same(user.department, PROTECTED_GROUP)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return users who may win the prize in the current round."""
        pool = [user for user in self._users if user.name not in self._winner_names]
        if _same(prize.associated_drawer, RELAXED_DRAWER):
            # Special rule: relaxed filtering, avoidance groups are waived.
            return pool
        if self.is_fallback_active(prize):
            # Fallback: only Cheng Ru Group members, even if it is an avoidance group.
            return [user for user in pool if self._is_protected(user)]
        avoided = {group.strip().casefold() for group in prize.avoid_groups}
        return [
            user for user in pool
            if user.department.strip().casefold() not in avoided
        ]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_names.add(winner.name)
        return winner

    def record_round_result(self, prize: Prize, winners: list[User]) -> None:
        """Update fallback tracking after a round finishes."""
        drawer = prize.associated_drawer
        if any(_same(drawer, watched) for watched in WATCHED_DRAWERS):
            hit = any(self._is_protected(user) for user in winners)
            self.last_two_draw_results.append(hit)
            del self.last_two_draw_results[:-2]
        elif _same(drawer, FALLBACK_DRAWER):
            # The fallback window has been consumed by this round.
            self.last_two_draw_results.clear()

    def describe_rules(self, prize: Prize) -> list[str]:
        """Human-readable rule description for a round."""
        rules = ["Previous winners are excluded (anti-duplication)."]
        if _same(prize.associated_drawer, RELAXED_DRAWER):
            rules.append("Special rule for Li Bin: relaxed filtering, avoidance groups are waived.")
        elif self.is_fallback_active(prize):
            rules.append(
                f"Fallback rule: only {PROTECTED_GROUP} members are eligible this round "
                "(avoidance groups are waived)."
            )
        elif prize.avoid_groups:
            rules.append("Avoided groups: " + ", ".join(prize.avoid_groups) + ".")
        else:
            rules.append("No avoidance groups.")
        rules.append(f"Currently eligible participants: {len(self._get_eligible_pool(prize))}.")
        return rules
