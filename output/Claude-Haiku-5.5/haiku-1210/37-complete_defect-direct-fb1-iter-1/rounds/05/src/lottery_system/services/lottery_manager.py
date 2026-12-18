import random

from lottery_system.constants import (
    CHENG_RU_GROUP,
    FALLBACK_PROTECTED_DRAWER,
    FALLBACK_TRACKED_DRAWERS,
    LI_BIN,
)
from lottery_system.models import Prize, User


class LotteryManager:
    """Applies the lottery rule engine and tracks winners."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        # Round results (True = the round produced a Cheng Ru group member) of the
        # most recent rounds run by Chen Qixian and Jin Duo, oldest first, max length 2.
        self.last_two_draw_results: list[bool] = []

    def has_won(self, name: str) -> bool:
        return name in self._winner_names

    def _fallback_active(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [user for user in self._users if user.name not in self._winner_names]

        drawer = prize.associated_drawer
        if drawer == LI_BIN:
            # Special rule: only previous winners are excluded.
            return available

        if drawer == FALLBACK_PROTECTED_DRAWER and self._fallback_active():
            # Cheng Ru group protection overrides avoidance groups.
            return [user for user in available if user.department == CHENG_RU_GROUP]

        avoid = set(prize.avoid_groups)
        return [user for user in available if user.department not in avoid]

    def describe_rule(self, prize: Prize) -> str:
        parts: list[str] = []
        drawer = prize.associated_drawer
        parts.append(f"Lottery person: {drawer}" if drawer else "Lottery person: not specified")

        if drawer == LI_BIN:
            parts.append("Only previous winners are excluded (avoidance groups not applied)")
        elif drawer == FALLBACK_PROTECTED_DRAWER and self._fallback_active():
            parts.append(
                "Cheng Ru Group protection active: only Cheng Ru Group members are eligible "
                "(avoidance groups overridden); previous winners excluded"
            )
        else:
            parts.append("Previous winners excluded")
            if prize.avoid_groups:
                parts.append("Avoidance groups: " + ", ".join(prize.avoid_groups))
            else:
                parts.append("No avoidance groups")
        return "; ".join(parts)

    def draw_one(self, prize: Prize) -> User | None:
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._winner_names.add(winner.name)
        return winner

    def finish_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Record a finished round of Chen Qixian or Jin Duo for the fallback rule."""
        if prize.associated_drawer not in FALLBACK_TRACKED_DRAWERS:
            return
        if not round_winners:
            return
        has_cheng_ru = any(user.department == CHENG_RU_GROUP for user in round_winners)
        self.last_two_draw_results.append(has_cheng_ru)
        self.last_two_draw_results = self.last_two_draw_results[-2:]
