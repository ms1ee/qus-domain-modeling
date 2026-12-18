"""Lottery execution and rule engine."""

from __future__ import annotations

import random

from lottery_system.constants import (
    CHENG_RU_GROUP,
    FALLBACK_DRAWER,
    FALLBACK_HISTORY_SIZE,
    FALLBACK_WATCHED_DRAWERS,
    SPECIAL_DRAWER,
)
from lottery_system.models import Prize, User


class LotteryManager:
    """Draws winners according to the lottery rules.

    Rules:
    - Previous winners are always excluded (anti-duplication).
    - Special drawer (Li Bin): only previous winners are excluded.
    - Fallback (Cheng Ru group protection): if the last two draws by
      Chen Qixian / Jin Duo contained no Cheng Ru Group winners, the pool
      for Ma Jiaqi is limited to Cheng Ru Group members (overriding avoidance).
    - Otherwise, members of the prize's avoidance groups are excluded.
    """

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self._users: list[User] = list(users)
        self._rng = rng if rng is not None else random.Random()
        self._winner_names: set[str] = set()
        self._winners: list[User] = []
        # Per-draw results (True = round contained a Cheng Ru Group winner) for
        # the most recent Chen Qixian / Jin Duo rounds, oldest first.
        self.last_two_draw_results: list[bool] = []
        self._round_has_cheng_ru = False

    def get_winners(self) -> list[User]:
        """Return all winners drawn so far in order."""
        return list(self._winners)

    def is_fallback_active(self) -> bool:
        """True when the last two watched draws had no Cheng Ru Group winners."""
        return (
            len(self.last_two_draw_results) == FALLBACK_HISTORY_SIZE
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        pool = [u for u in self._users if u.name not in self._winner_names]

        drawer = prize.associated_drawer
        if drawer == SPECIAL_DRAWER:
            return pool

        if drawer == FALLBACK_DRAWER and self.is_fallback_active():
            protected = [u for u in pool if u.department == CHENG_RU_GROUP]
            if protected:
                return protected
            # No Cheng Ru Group members left: fall back to the normal rules.

        avoided = set(prize.avoid_groups or [])
        return [u for u in pool if u.department not in avoided]

    def get_eligible_count(self, prize: Prize) -> int:
        """Number of candidates currently eligible for the prize."""
        return len(self._get_eligible_pool(prize))

    def start_round(self) -> None:
        """Mark the beginning of a lottery round."""
        self._round_has_cheng_ru = False

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if nobody is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_names.add(user.name)
        self._winners.append(user)
        if user.department == CHENG_RU_GROUP:
            self._round_has_cheng_ru = True
        return user

    def finish_round(self, prize: Prize) -> None:
        """Mark the end of a round and record the result for fallback tracking."""
        if prize.associated_drawer in FALLBACK_WATCHED_DRAWERS:
            self.last_two_draw_results.append(self._round_has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-FALLBACK_HISTORY_SIZE:]
        self._round_has_cheng_ru = False


def describe_rule(prize: Prize) -> str:
    """Human-readable rule description for a prize round."""
    parts = ["Previous winners are excluded."]
    drawer = prize.associated_drawer

    if drawer == SPECIAL_DRAWER:
        parts.append(f"Special rule for {drawer}: avoidance groups are not applied.")
    elif prize.avoid_groups:
        parts.append("Avoided groups: " + ", ".join(prize.avoid_groups) + ".")

    if drawer:
        parts.append(f"Associated lottery person: {drawer}.")

    if drawer == FALLBACK_DRAWER:
        watched = " and ".join(FALLBACK_WATCHED_DRAWERS)
        parts.append(
            f"Fallback: if the last two draws of {watched} had no {CHENG_RU_GROUP} "
            f"winners, only {CHENG_RU_GROUP} members are eligible (overrides avoidance)."
        )
    return " ".join(parts)
