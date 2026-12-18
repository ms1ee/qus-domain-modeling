"""Lottery rule engine: eligibility filtering, avoidance groups, special rules,
fallback protection and anti-duplication."""

from __future__ import annotations

import random

from lottery_system.models import (
    CHENG_RU_GROUP,
    FALLBACK_SOURCE_PERSONS,
    FALLBACK_TARGET_PERSON,
    LI_BIN,
    Prize,
    User,
    normalize,
)


class LotteryManager:
    """Runs draws for a list of users while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        # Results (True = contained Cheng Ru Group members) of the two most recent
        # rounds drawn by Chen Qixian / Jin Duo.
        self.last_two_draw_results: list[bool] = []
        self._winner_names: set[str] = set()

    # ------------------------------------------------------------- helpers
    def has_won(self, user: User) -> bool:
        """Anti-duplication check: a person can win at most once overall."""
        return normalize(user.name) in self._winner_names

    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return normalize(user.department) == normalize(CHENG_RU_GROUP)

    def _is_fallback_active(self) -> bool:
        """True when the last two source results both contain no Cheng Ru members."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    # ------------------------------------------------------------ rule engine
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the current tier of candidates for the prize.

        - Previous winners are always excluded.
        - Li Bin special rule: only previous winners are filtered.
        - Fallback: when active and drawer is Ma Jiaqi, the pool is limited to
          Cheng Ru Group members (overriding avoidance groups) if any remain.
        - Avoidance groups: members of avoidance groups remain eligible but are
          only offered after all other remaining members are exhausted.
        """
        candidates = [user for user in self.users if not self.has_won(user)]
        drawer = normalize(prize.associated_drawer)

        if drawer == normalize(LI_BIN):
            return candidates

        if drawer == normalize(FALLBACK_TARGET_PERSON) and self._is_fallback_active():
            protected = [user for user in candidates if self._is_cheng_ru(user)]
            if protected:
                return protected

        avoid = {normalize(group) for group in prize.avoid_groups if normalize(group)}
        if not avoid:
            return candidates

        primary = [user for user in candidates if normalize(user.department) not in avoid]
        if primary:
            return primary
        return candidates

    def get_rule_description(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to this round."""
        drawer = normalize(prize.associated_drawer)
        parts: list[str] = []
        if prize.associated_drawer:
            parts.append(f"Lottery person: {prize.associated_drawer}")
        parts.append("previous winners excluded")

        if drawer == normalize(LI_BIN):
            parts.append("special rule for Li Bin: avoidance groups not applied")
        else:
            if prize.avoid_groups:
                parts.append(
                    "avoidance groups "
                    + ", ".join(prize.avoid_groups)
                    + " drawn only after other members"
                )
            if drawer == normalize(FALLBACK_TARGET_PERSON) and self._is_fallback_active():
                parts.append(
                    "Cheng Ru Group protection active: pool limited to Cheng Ru Group members"
                )
        return "; ".join(parts)

    # ----------------------------------------------------------- draw control
    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible candidate exists."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._winner_names.add(normalize(winner.name))
        return winner

    def record_round(self, prize: Prize, winners: list[User]) -> None:
        """Record the outcome of a finished round for the fallback mechanism."""
        drawer = normalize(prize.associated_drawer)
        if drawer in {normalize(person) for person in FALLBACK_SOURCE_PERSONS}:
            contains_protected = any(self._is_cheng_ru(user) for user in winners)
            self.last_two_draw_results.append(contains_protected)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
