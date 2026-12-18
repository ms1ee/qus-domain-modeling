"""Lottery rule engine."""
from __future__ import annotations

import random

from lottery_system.constants import CHENG_RU_GROUP, CHEN_QIXIAN, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User


def describe_rules(prize: Prize) -> str:
    """Build a human-readable description of the rules applied to a prize round."""
    parts: list[str] = []
    drawer = prize.associated_drawer
    if drawer:
        parts.append(f"Lottery person: {drawer}")
    parts.append("Previous winners are excluded")
    if drawer == LI_BIN:
        parts.append("Special rule: avoidance groups are not applied")
    elif prize.avoid_groups:
        parts.append(f"Avoided groups: {', '.join(prize.avoid_groups)}")
    if drawer == MA_JIAQI:
        parts.append(
            "Fallback: if neither of the last two results of "
            f"{CHEN_QIXIAN}/{JIN_DUO} contained {CHENG_RU_GROUP} members, "
            f"only {CHENG_RU_GROUP} members are eligible"
        )
    return "; ".join(parts)


class LotteryManager:
    """Executes draws while applying the lottery rules."""

    FALLBACK_TRIGGER_DRAWERS = (CHEN_QIXIAN, JIN_DUO)

    def __init__(self, users, rng: random.Random | None = None):
        self.users: list[User] = list(users)
        self._rng = rng or random.Random()
        self._winner_names: set[str] = set()
        self.last_two_draw_results: list[bool] = []

    def has_won(self, user: User) -> bool:
        """Anti-duplication check: whether the person already won any prize."""
        return user.name in self._winner_names

    def is_fallback_active(self, drawer: str | None) -> bool:
        """Cheng Ru group protection: triggers for Ma Jiaqi when the last two
        results of Chen Qixian / Jin Duo both contained no Cheng Ru group member."""
        if drawer != MA_JIAQI:
            return False
        if len(self.last_two_draw_results) < 2:
            return False
        return not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        pool = [u for u in self.users if not self.has_won(u)]
        drawer = prize.associated_drawer

        if drawer == LI_BIN:
            # Special rule: only previous winners are filtered out.
            return pool

        if self.is_fallback_active(drawer):
            # Fallback overrides avoidance groups.
            return [u for u in pool if u.department == CHENG_RU_GROUP]

        return [u for u in pool if u.department not in prize.avoid_groups]

    def eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the current eligible pool of a prize."""
        return self._get_eligible_pool(prize)

    def draw_winner(self, prize: Prize) -> User | None:
        """Draw one winner from the eligible pool. Returns None if pool is empty."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_names.add(winner.name)
        return winner

    def record_round_result(self, prize: Prize, winners: list[User]) -> None:
        """Record whether a round by Chen Qixian / Jin Duo produced Cheng Ru group members."""
        if prize.associated_drawer not in self.FALLBACK_TRIGGER_DRAWERS:
            return
        contains_protected = any(u.department == CHENG_RU_GROUP for u in winners)
        self.last_two_draw_results.append(contains_protected)
        self.last_two_draw_results = self.last_two_draw_results[-2:]
