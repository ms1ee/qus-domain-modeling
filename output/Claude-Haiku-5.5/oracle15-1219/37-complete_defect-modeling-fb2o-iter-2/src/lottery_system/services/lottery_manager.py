"""Lottery rule engine: eligibility filtering, protection and draws."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User


LOTTERY_PERSONS = ("Chen Qixian", "Jin Duo", "Ma Jiaqi", "Li Bin")
SPECIAL_RULE_DRAWER = "Li Bin"
PROTECTED_DRAWER = "Ma Jiaqi"
PROTECTION_TRIGGER_DRAWERS = ("Chen Qixian", "Jin Duo")
PROTECTED_GROUP = "Cheng Ru Group"


def _norm(text: str | None) -> str:
    return " ".join((text or "").split()).casefold()


class LotteryManager:
    """Performs draws while applying the lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        self._winner_names: set[str] = set()
        # Results (True = contained a Cheng Ru Group member) of the most recent
        # draws made by the trigger lottery persons (Chen Qixian, Jin Duo).
        self.last_two_draw_results: list[bool] = []

    def has_won(self, name: str) -> bool:
        """Return True if the participant has already won a prize."""
        return name in self._winner_names

    def is_protection_active(self, prize: Prize) -> bool:
        """Cheng Ru group protection applies to Ma Jiaqi's prize pool when
        the last two trigger draws both contained no Cheng Ru Group member."""
        return (
            prize.associated_drawer == PROTECTED_DRAWER
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        pool = [user for user in self.users if not self.has_won(user.name)]

        # Special rule: Li Bin only excludes previous winners.
        if prize.associated_drawer == SPECIAL_RULE_DRAWER:
            return pool

        # Fallback protection: restrict to Cheng Ru Group members, overriding avoidance.
        if self.is_protection_active(prize):
            protected = [u for u in pool if _norm(u.department) == _norm(PROTECTED_GROUP)]
            if protected:
                return protected

        avoid = {_norm(group) for group in prize.avoid_groups}
        return [user for user in pool if _norm(user.department) not in avoid]

    def count_eligible(self, prize: Prize) -> int:
        """Return how many participants can currently win the prize."""
        return len(self._get_eligible_pool(prize))

    def describe_rules(self, prize: Prize) -> str:
        """Human readable description of the rules applied to a prize round."""
        if prize.associated_drawer == SPECIAL_RULE_DRAWER:
            return "Excludes previous winners only (special rule for Li Bin)."
        parts = ["Excludes previous winners."]
        if self.is_protection_active(prize):
            parts.append(
                f"{PROTECTED_GROUP} protection active: only {PROTECTED_GROUP} members are eligible."
            )
        elif prize.avoid_groups:
            parts.append(f"Avoids groups: {', '.join(prize.avoid_groups)}.")
        if prize.associated_drawer:
            parts.append(f"Lottery person: {prize.associated_drawer}.")
        return " ".join(parts)

    def draw_winner(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._winner_names.add(winner.name)
        self.winners.append(winner)
        if prize.associated_drawer in PROTECTION_TRIGGER_DRAWERS:
            is_protected_member = _norm(winner.department) == _norm(PROTECTED_GROUP)
            self.last_two_draw_results.append(is_protected_member)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner
