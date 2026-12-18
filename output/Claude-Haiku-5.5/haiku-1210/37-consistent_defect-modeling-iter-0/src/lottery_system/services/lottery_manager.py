"""Lottery rule engine: eligible pool calculation and winner drawing."""
from __future__ import annotations

import random
from typing import Optional

from lottery_system.constants import (
    CHENG_RU_GROUP,
    FALLBACK_SOURCE_DRAWERS,
    FALLBACK_TARGET_DRAWER,
    LI_BIN,
    names_match,
)
from lottery_system.models import Prize, User


def is_cheng_ru_member(user: User) -> bool:
    return names_match(user.department, CHENG_RU_GROUP)


class LotteryManager:
    """Applies the lottery rules and keeps track of all winners across rounds."""

    def __init__(self, users: list[User], rng: Optional[random.Random] = None) -> None:
        self.users: list[User] = list(users)
        self._rng = rng or random.Random()
        self._winner_names: set[str] = set()
        self.winners: list[User] = []
        # Cheng Ru fallback: results (True = contained a Cheng Ru member) of the
        # last two draws made by Chen Qixian or Jin Duo.
        self.last_two_draw_results: list[bool] = []

    # ------------------------------------------------------------------ queries
    def is_winner(self, user: User) -> bool:
        return user.name in self._winner_names

    def remaining_count(self) -> int:
        return sum(1 for user in self.users if not self.is_winner(user))

    def _available_users(self) -> list[User]:
        """Users who have not won yet (applies to every prize type)."""
        return [user for user in self.users if not self.is_winner(user)]

    @staticmethod
    def _is_special_drawer(prize: Prize) -> bool:
        return names_match(prize.associated_drawer, LI_BIN)

    @staticmethod
    def _is_fallback_target(prize: Prize) -> bool:
        return names_match(prize.associated_drawer, FALLBACK_TARGET_DRAWER)

    def _cheng_ru_fallback_active(self) -> bool:
        """True when the last two draws by Chen Qixian / Jin Duo had no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users that may be drawn for the given prize.

        - Previous winners are always excluded.
        - Li Bin (special drawer): only previous winners are filtered.
        - Ma Jiaqi under the Cheng Ru fallback: pool limited to Cheng Ru members
          (avoidance groups do not apply); falls back to normal rules if empty.
        - Otherwise: members of avoidance groups are drawn only after all other
          eligible members are exhausted.
        """
        available = self._available_users()

        if self._is_special_drawer(prize):
            return available

        if self._is_fallback_target(prize) and self._cheng_ru_fallback_active():
            forced = [user for user in available if is_cheng_ru_member(user)]
            if forced:
                return forced

        avoid = {group.strip().lower() for group in prize.avoid_groups if group and group.strip()}
        primary = [user for user in available if user.department.strip().lower() not in avoid]
        if primary:
            return primary
        return [user for user in available if user.department.strip().lower() in avoid]

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        if self._is_special_drawer(prize):
            return ("Special rule for Li Bin: only previous winners are excluded; "
                    "avoidance groups do not apply.")

        parts = ["Previous winners are excluded"]
        if prize.avoid_groups:
            parts.append(
                "members of avoidance groups ("
                + ", ".join(prize.avoid_groups)
                + ") remain eligible but are drawn after other members"
            )
        if self._is_fallback_target(prize):
            parts.append(
                "Cheng Ru Group protection: if the last two draws by Chen Qixian and Jin Duo "
                "both had no Cheng Ru Group member, only Cheng Ru Group members are eligible"
            )
        return "; ".join(parts) + "."

    # ------------------------------------------------------------------ actions
    def draw_winner(self, prize: Prize) -> Optional[User]:
        """Draw one winner for the prize. Returns None if nobody is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        chosen = self._rng.choice(pool)
        self._winner_names.add(chosen.name)
        self.winners.append(chosen)

        drawer = prize.associated_drawer
        if any(names_match(drawer, source) for source in FALLBACK_SOURCE_DRAWERS):
            self.last_two_draw_results.append(is_cheng_ru_member(chosen))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return chosen
