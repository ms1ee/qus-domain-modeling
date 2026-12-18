"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""

from __future__ import annotations

import random

from lottery_system.defaults import CHENG_RU_GROUP
from lottery_system.models import Prize, User

SPECIAL_DRAWER = "Li Bin"
FALLBACK_DRAWER = "Ma Jiaqi"
FALLBACK_HISTORY_DRAWERS = ("Chen Qixian", "Jin Duo")


class LotteryManager:
    """Performs draws while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self.winners: list[User] = []
        # Whether each of the most recent draws by Chen Qixian / Jin Duo
        # included a Cheng Ru group member (True) or not (False).
        self.last_two_draw_results: list[bool] = []

    def is_fallback_active(self, prize: Prize) -> bool:
        """Fallback applies to Ma Jiaqi's draws when the last two Chen/Jin
        results both contain no Cheng Ru group member."""
        return (
            prize.associated_drawer == FALLBACK_DRAWER
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [user for user in self._users if user.name not in self._winner_names]

        if self.is_fallback_active(prize):
            # Fallback overrides avoidance groups.
            return [user for user in available if user.department == CHENG_RU_GROUP]

        if prize.associated_drawer == SPECIAL_DRAWER:
            # Special rule: only previous winners are filtered.
            return available

        return [user for user in available if user.department not in prize.avoid_groups]

    def draw(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        fallback_used = self.is_fallback_active(prize)
        winner = random.choice(pool)

        self._winner_names.add(winner.name)
        self.winners.append(winner)

        if prize.associated_drawer in FALLBACK_HISTORY_DRAWERS:
            self.last_two_draw_results.append(winner.department == CHENG_RU_GROUP)
            self.last_two_draw_results = self.last_two_draw_results[-2:]

        if fallback_used:
            # Protection has been applied; restart the observation window.
            self.last_two_draw_results = []

        return winner

    def has_won(self, name: str) -> bool:
        return name in self._winner_names


def describe_rule(prize: Prize) -> str:
    """Human-readable description of the rules applied to a prize round."""
    drawer = prize.associated_drawer
    if drawer == SPECIAL_DRAWER:
        return (
            f"Special rule for {SPECIAL_DRAWER}: only previous winners are excluded "
            f"(avoidance groups are not applied)."
        )

    parts = ["previous winners are excluded"]
    if prize.avoid_groups:
        parts.append("avoided groups: " + ", ".join(prize.avoid_groups))
    text = "; ".join(parts)
    text = text[0].upper() + text[1:] + "."

    if drawer:
        text = f"Lottery person: {drawer}. {text}"
    if drawer == FALLBACK_DRAWER:
        history = " / ".join(FALLBACK_HISTORY_DRAWERS)
        text += (
            f" Fallback protection: if neither of the last two {history} winners "
            f"is from {CHENG_RU_GROUP}, only {CHENG_RU_GROUP} members are eligible."
        )
    return text
