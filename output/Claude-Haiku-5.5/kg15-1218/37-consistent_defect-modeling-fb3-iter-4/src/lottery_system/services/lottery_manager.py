"""Lottery rule engine: eligibility filtering, avoidance deferral, special rules and fallback."""

import random

from lottery_system.constants import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
)
from lottery_system.models import Prize, User


class LotteryManager:
    """Runs draws for prizes while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        # Per-prize results of the last two consecutive Chen Qixian / Jin Duo prizes.
        # True means the prize result contained at least one Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    def is_winner(self, name: str) -> bool:
        return name in self._winner_names

    def _is_fallback_active(self, prize: Prize) -> bool:
        return (
            prize.associated_drawer == MA_JIAQI
            and len(self.last_two_draw_results) == 2
            and self.last_two_draw_results == [False, False]
        )

    def _deferred_groups(self, prize: Prize) -> set[str]:
        """Departments whose members are drawn only after all other eligible members."""
        if prize.associated_drawer == LI_BIN or self._is_fallback_active(prize):
            return set()
        return set(prize.avoid_groups)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return users eligible for the prize's primary draw.

        Previous winners are always excluded. Members of the prize's avoidance groups are
        excluded from this primary pool (they are only drawn after all other members, see
        draw_one). Under the Cheng Ru group fallback, only Cheng Ru members are eligible.
        """
        remaining = [user for user in self._users if user.name not in self._winner_names]

        if self._is_fallback_active(prize):
            return [user for user in remaining if user.department == CHENG_RU_GROUP]

        deferred = self._deferred_groups(prize)
        return [user for user in remaining if user.department not in deferred]

    def _get_deferred_pool(self, prize: Prize) -> list[User]:
        """Avoidance-group members who remain eligible but are drawn after other members."""
        deferred = self._deferred_groups(prize)
        if not deferred:
            return []
        return [
            user for user in self._users
            if user.name not in self._winner_names and user.department in deferred
        ]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if nobody is eligible."""
        candidates = self._get_eligible_pool(prize)
        if not candidates:
            candidates = self._get_deferred_pool(prize)
        if not candidates:
            return None
        winner = self._rng.choice(candidates)
        self._winner_names.add(winner.name)
        return winner

    def record_prize_result(self, prize: Prize, winners: list[User]) -> None:
        """Update fallback tracking after a prize round finishes."""
        if not winners:
            return
        drawer = prize.associated_drawer
        if drawer in (CHEN_QIXIAN, JIN_DUO):
            hit = any(user.department == CHENG_RU_GROUP for user in winners)
            self.last_two_draw_results.append(hit)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == MA_JIAQI:
            self.last_two_draw_results = []

    def describe_rule(self, prize: Prize) -> str:
        if self._is_fallback_active(prize):
            return (
                "Previous winners are excluded. Cheng Ru group protection is active: "
                f"only {CHENG_RU_GROUP} members are eligible."
            )
        parts = ["Previous winners are excluded."]
        if prize.associated_drawer == LI_BIN:
            parts.append("Special rule for Li Bin: avoidance groups do not apply.")
        elif prize.avoid_groups:
            parts.append(
                "Avoidance groups (" + ", ".join(prize.avoid_groups)
                + ") are drawn after other members."
            )
        if prize.associated_drawer:
            parts.append(f"Associated lottery person: {prize.associated_drawer}.")
        return " ".join(parts)
