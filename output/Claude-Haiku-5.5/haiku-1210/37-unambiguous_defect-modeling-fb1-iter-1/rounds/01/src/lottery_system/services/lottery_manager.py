"""Lottery rule engine: eligibility filtering, special rules and drawing."""
from __future__ import annotations

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
)


class LotteryManager:
    """Performs draws for prizes according to the lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winner_names: set[str] = set()
        # Results (True = contained a Cheng Ru group member) of the last draws
        # made by Chen Qixian or Jin Duo, at most two entries are kept.
        self.last_two_draw_results: list[bool] = []

    def is_winner(self, user: User) -> bool:
        """Return True if the user has already won in this lottery."""
        return user.name in self.winner_names

    def _is_protection_active(self, prize: Prize) -> bool:
        """Cheng Ru group protection applies to Ma Jiaqi's prize pool."""
        return (
            prize.associated_drawer == MA_JIAQI
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _build_pool(self, prize: Prize) -> tuple[list[User], bool]:
        """Build the eligible pool. Returns (pool, forced_by_protection)."""
        if self._is_protection_active(prize):
            # Forcibly limited to Cheng Ru group members, ignoring avoidance groups.
            forced = [
                user
                for user in self.users
                if not self.is_winner(user) and user.department == CHENG_RU_GROUP
            ]
            return forced, True

        relaxed = prize.associated_drawer == LI_BIN
        avoid = set(prize.avoid_groups)
        pool = [
            user
            for user in self.users
            if not self.is_winner(user)
            and (relaxed or user.department not in avoid)
        ]
        return pool, False

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        pool, _ = self._build_pool(prize)
        return pool

    def draw(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no candidate is eligible."""
        pool, forced = self._build_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self.winner_names.add(winner.name)

        if forced:
            # The protection has been applied; start a fresh observation window.
            self.last_two_draw_results.clear()
        elif prize.associated_drawer in (CHEN_QIXIAN, JIN_DUO):
            self.last_two_draw_results.append(winner.department == CHENG_RU_GROUP)
            del self.last_two_draw_results[:-2]
        return winner


def describe_rules(prize: Prize) -> list[str]:
    """Return human-readable rule descriptions for a prize round."""
    rules = ["Previous winners are excluded (no one can win twice)."]
    drawer = prize.associated_drawer
    if drawer == LI_BIN:
        rules.append("Special rule (Li Bin): group avoidance is relaxed for this prize.")
    elif prize.avoid_groups:
        rules.append(f"Avoidance groups excluded: {', '.join(prize.avoid_groups)}.")
    if drawer == MA_JIAQI:
        rules.append(
            "Cheng Ru group protection: if the last two draws by Chen Qixian and Jin Duo "
            "contained no Cheng Ru group member, winners are limited to the Cheng Ru group."
        )
    if drawer:
        rules.append(f"Lottery person: {drawer}.")
    else:
        rules.append("No lottery person specified.")
    return rules
