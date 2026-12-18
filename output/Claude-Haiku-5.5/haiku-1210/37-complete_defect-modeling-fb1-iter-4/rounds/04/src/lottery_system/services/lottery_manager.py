"""Lottery rule engine: eligible pool computation, drawing and fallback protection."""
import random

from lottery_system.config import (
    CHENG_RU_GROUP,
    FALLBACK_TARGET_DRAWER,
    FALLBACK_WATCHED_DRAWERS,
    SPECIAL_NO_AVOID_DRAWER,
)
from lottery_system.models import Prize, User, normalize


class LotteryManager:
    """Applies lottery rules and tracks winners to prevent duplicate winners."""

    def __init__(self, users):
        self._users: list[User] = list(users)
        self._winner_keys: set[str] = set()
        self.winners: list[User] = []
        # Results (True = contained Cheng Ru Group member) of the last two
        # lottery rounds run by the watched drawers (Chen Qixian, Jin Duo).
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Compute the users who may win the given prize right now."""
        pool = [user for user in self._users if normalize(user.name) not in self._winner_keys]

        drawer = normalize(prize.associated_drawer)
        if drawer == normalize(SPECIAL_NO_AVOID_DRAWER):
            return pool

        if self._fallback_active(prize):
            return [user for user in pool if normalize(user.department) == normalize(CHENG_RU_GROUP)]

        avoided = {normalize(group) for group in prize.avoid_groups}
        return [user for user in pool if normalize(user.department) not in avoided]

    def _fallback_active(self, prize: Prize) -> bool:
        """Cheng Ru group protection: triggers when the last two watched results had no Cheng Ru member."""
        if normalize(prize.associated_drawer) != normalize(FALLBACK_TARGET_DRAWER):
            return False
        if len(self.last_two_draw_results) < 2:
            return False
        return not any(self.last_two_draw_results)

    def count_eligible(self, prize: Prize) -> int:
        """Number of users currently eligible for the prize."""
        return len(self._get_eligible_pool(prize))

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to the prize's round."""
        parts = ["Previous winners are excluded"]
        drawer = normalize(prize.associated_drawer)
        if drawer == normalize(SPECIAL_NO_AVOID_DRAWER):
            parts.append(f"special rule for {SPECIAL_NO_AVOID_DRAWER}: avoidance groups not applied")
        elif self._fallback_active(prize):
            parts.append(
                f"fallback rule active (Cheng Ru group protection): only {CHENG_RU_GROUP} "
                "members are eligible, avoidance groups ignored"
            )
        elif prize.avoid_groups:
            parts.append("avoidance groups: " + ", ".join(prize.avoid_groups))
        else:
            parts.append("no avoidance groups")
        return "; ".join(parts)

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one eligible winner, mark them as a winner and return them."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_keys.add(normalize(winner.name))
        self.winners.append(winner)
        return winner

    def record_round_result(self, prize: Prize, round_winners: list[User]) -> None:
        """Record the outcome of a finished round for fallback tracking."""
        drawer = normalize(prize.associated_drawer)
        if drawer not in {normalize(name) for name in FALLBACK_WATCHED_DRAWERS}:
            return
        contains_cheng_ru = any(
            normalize(user.department) == normalize(CHENG_RU_GROUP) for user in round_winners
        )
        self.last_two_draw_results.append(contains_cheng_ru)
        self.last_two_draw_results = self.last_two_draw_results[-2:]
