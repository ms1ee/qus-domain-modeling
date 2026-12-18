"""Lottery rule engine: eligibility filtering, special rules and fallback."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru Group"
RELAXED_DRAWER = "Li Bin"
FALLBACK_DRAWER = "Ma Jiaqi"
TRACKED_DRAWERS = ("Chen Qixian", "Jin Duo")


def _norm(text: str | None) -> str:
    return (text or "").strip().lower()


class LotteryManager:
    """Draws winners while enforcing the lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        self._winner_names: set[str] = set()
        # Per-round results for the tracked lottery persons (Chen Qixian, Jin Duo):
        # True when that round produced at least one Cheng Ru Group member.
        self.last_two_draw_results: list[bool] = []

    def _is_cheng_ru(self, user: User) -> bool:
        return _norm(user.department) == _norm(CHENG_RU_GROUP)

    def _fallback_active(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        # Anti-duplication: previous winners are always excluded.
        available = [u for u in self.users if u.name not in self._winner_names]

        # Special rule: relaxed filtering for the lottery person "Li Bin".
        if prize.associated_drawer == RELAXED_DRAWER:
            return available

        # Fallback (Cheng Ru group protection): force the pool to Cheng Ru members.
        if prize.associated_drawer == FALLBACK_DRAWER and self._fallback_active():
            protected = [u for u in available if self._is_cheng_ru(u)]
            if protected:
                return protected

        # Basic filtering: exclude members of the prize's avoidance groups.
        avoid = {_norm(group) for group in prize.avoid_groups}
        return [u for u in available if _norm(u.department) not in avoid]

    def draw_one(self, prize: Prize) -> User | None:
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = random.choice(pool)
        self.winners.append(user)
        self._winner_names.add(user.name)
        return user

    def finish_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Record the outcome of a finished (or terminated) round for fallback tracking."""
        if prize.associated_drawer in TRACKED_DRAWERS:
            has_cheng_ru = any(self._is_cheng_ru(user) for user in round_winners)
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]

    def describe_rules(self, prize: Prize) -> str:
        parts = ["previous winners are excluded"]
        if prize.associated_drawer == RELAXED_DRAWER:
            parts.append("relaxed rules for Li Bin: avoidance groups are ignored")
        elif prize.associated_drawer == FALLBACK_DRAWER and self._fallback_active():
            parts.append("Cheng Ru Group protection active: pool limited to Cheng Ru Group members")
        elif prize.avoid_groups:
            parts.append("avoided groups: " + ", ".join(prize.avoid_groups))
        else:
            parts.append("no avoidance groups")
        return "; ".join(parts)
