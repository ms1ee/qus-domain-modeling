"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""

import random

from lottery_system.constants import (
    CHENG_RU_GROUP,
    FALLBACK_TARGET_DRAWER,
    FALLBACK_TRIGGER_DRAWERS,
    SPECIAL_DRAWER_LI_BIN,
)
from lottery_system.models import Prize, User, normalize


class LotteryManager:
    """Runs draws while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_keys: set[str] = set()
        # Results (True = contained Cheng Ru Group member) of the most recent
        # draws made by Chen Qixian or Jin Duo, keeping at most the last two.
        self.last_two_draw_results: list[bool] = []

    # ----- helpers -------------------------------------------------------

    @staticmethod
    def _user_key(user: User) -> str:
        return normalize(user.name)

    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return normalize(user.department) == normalize(CHENG_RU_GROUP)

    @staticmethod
    def _drawer_is(prize: Prize, drawer_name: str) -> bool:
        return prize.associated_drawer is not None and (
            normalize(prize.associated_drawer) == normalize(drawer_name)
        )

    def _available_users(self) -> list[User]:
        """Users who have not won any prize yet (anti-duplication)."""
        return [u for u in self._users if self._user_key(u) not in self._winner_keys]

    def is_fallback_active(self) -> bool:
        """True when the last two Chen Qixian / Jin Duo draws had no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    # ----- rule engine ---------------------------------------------------

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Compute the candidate pool for a prize according to all rules."""
        pool = self._available_users()

        # Special rule: Li Bin only filters previous winners.
        if self._drawer_is(prize, SPECIAL_DRAWER_LI_BIN):
            return pool

        # Fallback (Cheng Ru group protection) for Ma Jiaqi's prize pool.
        if self._drawer_is(prize, FALLBACK_TARGET_DRAWER) and self.is_fallback_active():
            return [u for u in pool if self._is_cheng_ru(u)]

        # Default rule: exclude avoidance groups.
        avoided = {normalize(group) for group in prize.avoid_groups}
        return [u for u in pool if normalize(u.department) not in avoided]

    def eligible_count(self, prize: Prize) -> int:
        """Number of candidates currently eligible for the prize."""
        return len(self._get_eligible_pool(prize))

    def describe_rule(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize."""
        parts: list[str] = []
        if self._drawer_is(prize, SPECIAL_DRAWER_LI_BIN):
            parts.append(
                "Previous winners are excluded (special rule for Li Bin: "
                "avoidance groups are not applied)."
            )
        elif self._drawer_is(prize, FALLBACK_TARGET_DRAWER) and self.is_fallback_active():
            parts.append(
                f"Fallback protection active: only {CHENG_RU_GROUP} members are eligible "
                "(avoidance groups are overridden)."
            )
        else:
            parts.append("Previous winners are excluded.")
            if prize.avoid_groups:
                parts.append("Avoided groups: " + ", ".join(prize.avoid_groups) + ".")
            else:
                parts.append("No avoidance groups.")
        if prize.associated_drawer:
            parts.append(f"Lottery person: {prize.associated_drawer}.")
        return " ".join(parts)

    def draw_winner(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible candidate exists."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = random.choice(pool)
        self._winner_keys.add(self._user_key(winner))

        if prize.associated_drawer and any(
            normalize(prize.associated_drawer) == normalize(name)
            for name in FALLBACK_TRIGGER_DRAWERS
        ):
            self.last_two_draw_results.append(self._is_cheng_ru(winner))
            self.last_two_draw_results = self.last_two_draw_results[-2:]

        return winner
