"""Lottery rule engine: filtering, special rules, fallback and anti-duplication."""

from __future__ import annotations

import random

from lottery_system.constants import (
    CHENG_RU_GROUP,
    FALLBACK_SOURCE_DRAWERS,
    FALLBACK_TARGET_DRAWER,
    LI_BIN,
)
from lottery_system.models import Prize, User


class LotteryManager:
    """Performs draws while enforcing all lottery rules."""

    def __init__(self, users) -> None:
        self.users: list[User] = list(users)
        self.winner_names: set[str] = set()
        # Results of the most recent draws by Chen Qixian / Jin Duo:
        # True means the drawn person belongs to the Cheng Ru group.
        self.last_two_draw_results: list[bool] = []

    # ----------------------------------------------------------------- helpers
    def has_won(self, user: User) -> bool:
        return user.name in self.winner_names

    def _non_winners(self) -> list[User]:
        return [u for u in self.users if u.name not in self.winner_names]

    def _is_fallback_active(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _select_pool(self, prize: Prize) -> tuple[list[User], bool]:
        """Return (eligible pool, whether the Cheng Ru fallback restricted it)."""
        non_winners = self._non_winners()

        # Fallback: Ma Jiaqi's pool is forced to Cheng Ru group members.
        if prize.associated_drawer == FALLBACK_TARGET_DRAWER and self._is_fallback_active():
            restricted = [u for u in non_winners if u.department == CHENG_RU_GROUP]
            if restricted:
                return restricted, True

        # Special rule: Li Bin only filters previous winners.
        if prize.associated_drawer == LI_BIN:
            return non_winners, False

        # Avoidance groups: their members are drawn only after other members.
        avoid = set(prize.avoid_groups)
        primary = [u for u in non_winners if u.department not in avoid]
        if primary:
            return primary, False
        return non_winners, False

    # ------------------------------------------------------------------- public
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users currently eligible to be drawn for the prize."""
        pool, _ = self._select_pool(prize)
        return pool

    def eligible_count(self, prize: Prize) -> int:
        return len(self._get_eligible_pool(prize))

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if nobody is eligible."""
        pool, fallback_used = self._select_pool(prize)
        if not pool:
            return None

        user = random.choice(pool)
        self.winner_names.add(user.name)

        if fallback_used:
            # The protection has been applied and is consumed.
            self.last_two_draw_results.clear()
        elif prize.associated_drawer in FALLBACK_SOURCE_DRAWERS:
            self.last_two_draw_results.append(user.department == CHENG_RU_GROUP)
            del self.last_two_draw_results[:-2]
        return user


def describe_rule(prize: Prize) -> str:
    """Human-readable description of the rules applied to a prize round."""
    parts: list[str] = []
    if prize.associated_drawer == LI_BIN:
        parts.append(
            "Lottery person Li Bin: only previous winners are excluded; "
            "avoidance groups do not apply."
        )
    else:
        parts.append("Previous winners are excluded.")
        if prize.avoid_groups:
            parts.append(
                "Avoidance groups (" + ", ".join(prize.avoid_groups)
                + ") are drawn only after other members."
            )
        else:
            parts.append("No avoidance groups.")
        if prize.associated_drawer == FALLBACK_TARGET_DRAWER:
            parts.append(
                "Cheng Ru group protection: if the last two Chen Qixian/Jin Duo draws "
                "had no Cheng Ru group member, only Cheng Ru group members are eligible."
            )
    return " ".join(parts)
