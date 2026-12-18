"""Lottery rule engine and draw execution."""

from __future__ import annotations

import random

from lottery_system.config import (
    CHENG_RU_GROUP,
    FALLBACK_DRAWER,
    FALLBACK_TRIGGER_DRAWERS,
    SPECIAL_DRAWER,
)
from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager, Winner


def _is_cheng_ru(department: str) -> bool:
    """Case-insensitive, whitespace-tolerant check for the Cheng Ru group."""
    return " ".join(department.split()).casefold() == CHENG_RU_GROUP.casefold()


class LotteryManager:
    """Applies lottery rules and performs draws."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.result_manager: ResultManager = ResultManager()
        # Results (True = winner belongs to Cheng Ru group) of the most recent
        # draws performed by the fallback trigger lottery persons, at most 2 entries.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    def _winner_names(self) -> set[str]:
        return {w.user.name for w in self.result_manager.get_all_winners()}

    def fallback_active(self) -> bool:
        """True when the last two trigger draws both had no Cheng Ru group winner."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        won = self._winner_names()
        pool = [u for u in self.users if u.name not in won]

        drawer = prize.associated_drawer
        # Special rule: only previous winners are filtered.
        if drawer == SPECIAL_DRAWER:
            return pool

        # Fallback: force the pool to Cheng Ru group members, overriding avoidance groups.
        if drawer == FALLBACK_DRAWER and self.fallback_active():
            return [u for u in pool if _is_cheng_ru(u.department)]

        # Basic rule: exclude the prize's avoidance groups.
        avoid = set(prize.avoid_groups)
        return [u for u in pool if u.department not in avoid]

    def get_rule_description(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        parts: list[str] = []
        drawer = prize.associated_drawer or "None"
        parts.append(f"Lottery person: {drawer}")
        parts.append("previous winners are excluded")

        if prize.associated_drawer == SPECIAL_DRAWER:
            parts.append("special rule: avoidance groups are not applied")
        else:
            if prize.avoid_groups:
                parts.append("avoided groups: " + ", ".join(prize.avoid_groups))
            else:
                parts.append("no avoided groups")

        if prize.associated_drawer == FALLBACK_DRAWER:
            if self.fallback_active():
                parts.append(
                    f"fallback protection ACTIVE: only {CHENG_RU_GROUP} members are eligible"
                )
            else:
                parts.append(
                    f"fallback protection inactive (triggers if the last two draws by "
                    f"{' and '.join(FALLBACK_TRIGGER_DRAWERS)} had no {CHENG_RU_GROUP} winner)"
                )
        return "; ".join(parts)

    def draw_one(self, prize: Prize) -> Winner | None:
        """Draw a single winner for the prize. Returns None if no eligible participant."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        winner = self.result_manager.add_winner(user, prize)

        if prize.associated_drawer in FALLBACK_TRIGGER_DRAWERS:
            self.last_two_draw_results.append(_is_cheng_ru(user.department))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner
