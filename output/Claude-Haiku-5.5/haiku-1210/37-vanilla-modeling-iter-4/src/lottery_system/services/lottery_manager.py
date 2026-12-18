"""Lottery rule engine: eligibility filtering, special rules and fallback protection."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager

CHENG_RU_GROUP = "Cheng Ru group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def _norm(value: str | None) -> str:
    return (value or "").strip().casefold()


class LotteryManager:
    """Runs lottery rounds for a fixed list of users."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        self.last_two_draw_results: list[bool] = []
        self._winner_keys: set[str] = set()

    # ------------------------------------------------------------------
    # Anti-duplication
    # ------------------------------------------------------------------
    def is_winner(self, user: User) -> bool:
        return _norm(user.name) in self._winner_keys

    def _available(self) -> list[User]:
        """Users who have not won any prize yet."""
        return [u for u in self.users if not self.is_winner(u)]

    # ------------------------------------------------------------------
    # Fallback (Cheng Ru group protection)
    # ------------------------------------------------------------------
    def _fallback_active(self) -> bool:
        """True when the last two lottery persons' rounds had no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _protected_pool(self, prize: Prize) -> list[User] | None:
        """Return the forced Cheng Ru pool for Ma Jiaqi's prize, or None if not applicable.

        If no Cheng Ru member is left, the protection cannot be satisfied and
        None is returned so that the normal rules apply.
        """
        if _norm(prize.associated_drawer) != _norm(MA_JIAQI):
            return None
        if not self._fallback_active():
            return None
        cheng = [u for u in self._available() if _norm(u.department) == _norm(CHENG_RU_GROUP)]
        return cheng or None

    # ------------------------------------------------------------------
    # Rule engine
    # ------------------------------------------------------------------
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Compute the users eligible to win the given prize right now."""
        # Special rule: Li Bin only filters previous winners.
        if _norm(prize.associated_drawer) == _norm(LI_BIN):
            return self._available()

        # Fallback: forced Cheng Ru group pool (overrides avoidance groups).
        protected = self._protected_pool(prize)
        if protected is not None:
            return protected

        # Basic rule: exclude previous winners and avoidance groups.
        avoid = {_norm(g) for g in (prize.avoid_groups or [])}
        return [u for u in self._available() if _norm(u.department) not in avoid]

    def eligible_count(self, prize: Prize) -> int:
        return len(self._get_eligible_pool(prize))

    def describe_rule(self, prize: Prize) -> str:
        """Human readable description of the rules applied to this prize."""
        if _norm(prize.associated_drawer) == _norm(LI_BIN):
            return (
                "Special rule (Li Bin): only previous winners are excluded; "
                "avoidance groups are NOT applied."
            )
        if self._protected_pool(prize) is not None:
            return (
                f"Cheng Ru group protection: pool is limited to '{CHENG_RU_GROUP}' members "
                f"(overrides avoidance groups); previous winners are excluded."
            )
        avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
        drawer = prize.associated_drawer or "none"
        return (
            f"Previous winners are excluded; avoidance groups: {avoid}; "
            f"lottery person: {drawer}."
        )

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def draw_next(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if the pool is empty."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = random.choice(pool)
        self._winner_keys.add(_norm(user.name))
        self.result_manager.add_winner(user, prize)
        return user

    def finish_round(self, prize: Prize, winners: list[User]) -> None:
        """Record the outcome of a finished round for the Cheng Ru fallback rule."""
        drawer = _norm(prize.associated_drawer)
        if drawer in (_norm(CHEN_QIXIAN), _norm(JIN_DUO)):
            has_cheng_ru = any(_norm(u.department) == _norm(CHENG_RU_GROUP) for u in winners)
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
