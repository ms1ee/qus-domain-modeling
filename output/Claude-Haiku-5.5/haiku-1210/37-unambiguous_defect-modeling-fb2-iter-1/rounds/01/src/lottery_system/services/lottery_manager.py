"""Lottery rule engine: eligibility filtering and random drawing."""
from __future__ import annotations

import random

from lottery_system.models import Prize, User

RELAXED_DRAWER = "Li Bin"
FALLBACK_DRAWER = "Ma Jiaqi"
FALLBACK_TRIGGER_DRAWERS = ("Chen Qixian", "Jin Duo")
PROTECTED_GROUP = "Cheng Ru Group"


class LotteryManager:
    """Runs draws for a fixed list of users while enforcing lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        self._winner_names: set[str] = set()
        # Protected-group flags of the most recent draws by Chen Qixian / Jin Duo.
        # True means the winner belonged to the Cheng Ru group.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    def is_winner(self, user: User) -> bool:
        return user.name in self._winner_names

    @staticmethod
    def _is_protected(user: User) -> bool:
        return "cheng ru" in (user.department or "").strip().lower()

    def is_fallback_active(self) -> bool:
        """True when the last two trigger-person draws both lacked Cheng Ru members."""
        return (
            len(self.last_two_draw_results) >= 2
            and not any(self.last_two_draw_results[-2:])
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        # Anti-duplication: previous winners are always excluded.
        pool = [user for user in self.users if user.name not in self._winner_names]

        # Special rule: Li Bin's prizes use relaxed filtering (avoid groups ignored).
        if prize.associated_drawer == RELAXED_DRAWER:
            return pool

        # Fallback: Ma Jiaqi's pool is forced to Cheng Ru group members.
        if prize.associated_drawer == FALLBACK_DRAWER and self.is_fallback_active():
            return [user for user in pool if self._is_protected(user)]

        # Basic filtering: exclude the prize's avoidance groups.
        avoid = set(prize.avoid_groups)
        return [user for user in pool if user.department not in avoid]

    def describe_rule(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to this prize."""
        drawer = prize.associated_drawer
        if drawer == RELAXED_DRAWER:
            return (
                "Relaxed rules: previous winners excluded only "
                "(avoid groups ignored)"
            )
        if drawer == FALLBACK_DRAWER and self.is_fallback_active():
            return (
                "Previous winners excluded; Cheng Ru Group fallback active: "
                "only Cheng Ru Group members are eligible (avoid groups ignored)"
            )
        parts = ["previous winners excluded"]
        if prize.avoid_groups:
            parts.append(f"avoid groups: {', '.join(prize.avoid_groups)}")
        return "; ".join(parts)

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_names.add(winner.name)
        self.winners.append(winner)
        if prize.associated_drawer in FALLBACK_TRIGGER_DRAWERS:
            self.last_two_draw_results.append(self._is_protected(winner))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner
