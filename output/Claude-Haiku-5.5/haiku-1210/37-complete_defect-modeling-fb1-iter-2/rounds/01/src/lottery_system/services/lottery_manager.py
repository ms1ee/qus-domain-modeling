"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""

from __future__ import annotations

import random

from lottery_system.constants import (
    CHENG_RU_GROUP,
    CHEN_QIXIAN,
    FALLBACK_TRIGGER_COUNT,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
)
from lottery_system.models import Prize, User


class LotteryManager:
    """Performs lottery draws while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self.winners: list[User] = []
        # Results of the most recent draws by Chen Qixian / Jin Duo:
        # True if that draw produced a Cheng Ru Group member.
        self.last_two_draw_results: list[bool] = []

    # ----- rule helpers -------------------------------------------------
    def is_fallback_active(self) -> bool:
        """Fallback is active when the last two results both lack Cheng Ru Group members."""
        return (
            len(self.last_two_draw_results) == FALLBACK_TRIGGER_COUNT
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        base = [user for user in self._users if user.name not in self._winner_names]
        drawer = prize.associated_drawer

        # Special rule: Li Bin's prizes only exclude previous winners.
        if drawer == LI_BIN:
            return base

        # Fallback protection: Ma Jiaqi's prize is limited to Cheng Ru Group,
        # overriding any avoidance groups.
        if drawer == MA_JIAQI and self.is_fallback_active():
            return [user for user in base if user.department == CHENG_RU_GROUP]

        avoid = set(prize.avoid_groups)
        return [user for user in base if user.department not in avoid]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the eligible pool of a prize."""
        return self._get_eligible_pool(prize)

    def get_rule_description(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        parts: list[str] = []
        drawer = prize.associated_drawer
        parts.append(f"Lottery person: {drawer or 'not specified'}.")
        if drawer == LI_BIN:
            parts.append(
                "Special rule: only previous winners are excluded; "
                "avoidance groups are not applied."
            )
        else:
            parts.append("Previous winners are excluded.")
            if drawer == MA_JIAQI and self.is_fallback_active():
                parts.append(
                    "Fallback active: only Cheng Ru Group members are eligible "
                    "(overrides avoidance groups)."
                )
            elif prize.avoid_groups:
                parts.append(
                    "Avoided groups: " + ", ".join(prize.avoid_groups) + "."
                )
        return " ".join(parts)

    # ----- drawing ------------------------------------------------------
    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._winner_names.add(winner.name)
        self.winners.append(winner)

        # Track fallback state for Chen Qixian / Jin Duo draws.
        if prize.associated_drawer in (CHEN_QIXIAN, JIN_DUO):
            hit = winner.department == CHENG_RU_GROUP
            self.last_two_draw_results.append(hit)
            self.last_two_draw_results = self.last_two_draw_results[-FALLBACK_TRIGGER_COUNT:]
        return winner

    def finish_round(self, prize: Prize, round_winners: list[User]) -> None:
        """End-of-round hook. Fallback state is already recorded per draw in draw_one()."""
        return None
