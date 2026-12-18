"""Lottery rule engine and draw execution."""

import random

from lottery_system.constants import (
    CHENG_RU_GROUP,
    FALLBACK_TARGET_DRAWER,
    FALLBACK_TRIGGER_DRAWERS,
    FALLBACK_WINDOW,
    LI_BIN,
    MA_JIAQI,
)
from lottery_system.models import Prize, User


def is_cheng_ru_member(user: User) -> bool:
    return user.department.strip().lower() == CHENG_RU_GROUP.lower()


def describe_prize_rules(prize: Prize) -> str:
    """Human readable description of the rules applied to a prize round."""
    parts: list[str] = ["Previous winners are excluded"]
    drawer = prize.associated_drawer

    if drawer:
        parts.append(f"Lottery person: {drawer}")
    else:
        parts.append("No lottery person assigned")

    if drawer == LI_BIN:
        parts.append("Special rule: only previous winners are filtered; avoidance groups are not applied")
    else:
        if prize.avoid_groups:
            parts.append("Avoided groups: " + ", ".join(prize.avoid_groups))
        if drawer == FALLBACK_TARGET_DRAWER:
            parts.append(
                "Cheng Ru Group protection: if neither of the last two draws by "
                f"{' or '.join(FALLBACK_TRIGGER_DRAWERS)} produced a {CHENG_RU_GROUP} member, "
                "only Cheng Ru Group members are eligible (overrides avoidance groups)"
            )
    return "; ".join(parts)


class LotteryManager:
    """Executes draws while enforcing the lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        self._winner_names: set[str] = set()
        self.last_two_draw_results: list[bool] = []

    def is_winner(self, user: User) -> bool:
        return user.name in self._winner_names

    def is_fallback_active(self, prize: Prize) -> bool:
        if prize.associated_drawer != FALLBACK_TARGET_DRAWER:
            return False
        if len(self.last_two_draw_results) < FALLBACK_WINDOW:
            return False
        return not any(self.last_two_draw_results[-FALLBACK_WINDOW:])

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [u for u in self.users if not self.is_winner(u)]

        # Special rule: Li Bin only filters previous winners.
        if prize.associated_drawer == LI_BIN:
            return available

        # Fallback: force the pool to Cheng Ru Group members, ignoring avoidance groups.
        if self.is_fallback_active(prize):
            protected = [u for u in available if is_cheng_ru_member(u)]
            if protected:
                return protected

        avoid = set(prize.avoid_groups)
        return [u for u in available if u.department not in avoid]

    def draw(self, prize: Prize) -> User | None:
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = random.choice(pool)
        self._winner_names.add(winner.name)
        self.winners.append(winner)

        if prize.associated_drawer in FALLBACK_TRIGGER_DRAWERS:
            self.last_two_draw_results.append(is_cheng_ru_member(winner))
            self.last_two_draw_results = self.last_two_draw_results[-FALLBACK_WINDOW:]

        return winner

    def describe_rules(self, prize: Prize) -> str:
        return describe_prize_rules(prize)
