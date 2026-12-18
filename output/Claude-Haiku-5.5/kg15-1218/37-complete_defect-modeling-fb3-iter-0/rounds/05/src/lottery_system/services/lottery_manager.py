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


def _normalize_group(name: str | None) -> str:
    return " ".join((name or "").split()).casefold()


_CHENG_RU_KEY = _normalize_group(CHENG_RU_GROUP)


def is_cheng_ru_group(department: str | None) -> bool:
    """True if the department is the Cheng Ru group (case/spacing insensitive)."""
    return _normalize_group(department) == _CHENG_RU_KEY


class LotteryManager:
    """Draws winners according to the lottery rules.

    Rules:
    - Previous winners are always excluded (anti-duplication).
    - Special drawer (Li Bin): only previous winners are excluded.
    - Fallback (Cheng Ru group protection): if the last two draws of
      Chen Qixian / Jin Duo contained no Cheng Ru group winners, the pool
      for Ma Jiaqi is limited to Cheng Ru group members (overriding avoidance).
    - Otherwise, members of the prize's avoidance groups are excluded.
    """

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self._users: list[User] = list(users)
        self._rng = rng if rng is not None else random.Random()
        self._winner_names: set[str] = set()
        self._winners: list[User] = []
        # Results (True = round contained a Cheng Ru group winner) of the most
        # recently completed Chen Qixian / Jin Duo rounds, oldest first.
        self.last_two_draw_results: list[bool] = []
        # Currently open watched round (prize name) and whether it contains Cheng Ru members.
        self._open_key: str | None = None
        self._open_flag = False

    def get_winners(self) -> list[User]:
        """Return all winners drawn so far in order."""
        return list(self._winners)

    def _effective_history(self) -> list[bool]:
        """Completed watched rounds plus the currently open watched round, if any."""
        history = list(self.last_two_draw_results)
        if self._open_key is not None:
            history.append(self._open_flag)
        return history[-FALLBACK_HISTORY_SIZE:]

    def is_fallback_active(self) -> bool:
        """True when the last two watched draws had no Cheng Ru group winners."""
        history = self._effective_history()
        return len(history) == FALLBACK_HISTORY_SIZE and not any(history)

    def _ensure_open_round(self, prize: Prize) -> None:
        if self._open_key != prize.name:
            self._close_open_round()
            self._open_key = prize.name
            self._open_flag = False

    def _close_open_round(self) -> None:
        if self._open_key is not None:
            self.last_two_draw_results.append(self._open_flag)
            self.last_two_draw_results = self.last_two_draw_results[-FALLBACK_HISTORY_SIZE:]
        self._open_key = None
        self._open_flag = False

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        pool = [u for u in self._users if u.name not in self._winner_names]

        drawer = prize.associated_drawer
        if drawer == SPECIAL_DRAWER:
            return pool

        if drawer == FALLBACK_DRAWER and self.is_fallback_active():
            protected = [u for u in pool if is_cheng_ru_group(u.department)]
            if protected:
                return protected
            # No Cheng Ru group members left: fall back to the normal rules.

        avoided = set(prize.avoid_groups or [])
        return [u for u in pool if u.department not in avoided]

    def get_eligible_count(self, prize: Prize) -> int:
        """Number of candidates currently eligible for the prize."""
        return len(self._get_eligible_pool(prize))

    def start_round(self) -> None:
        """Mark the beginning of a lottery round (kept for compatibility)."""
        return None

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if nobody is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_names.add(user.name)
        self._winners.append(user)

        if prize.associated_drawer in FALLBACK_WATCHED_DRAWERS:
            self._ensure_open_round(prize)
            if is_cheng_ru_group(user.department):
                self._open_flag = True
        return user

    def finish_round(self, prize: Prize) -> None:
        """Mark the end of a round and record its result for fallback tracking."""
        if prize.associated_drawer in FALLBACK_WATCHED_DRAWERS:
            self._ensure_open_round(prize)
            self._close_open_round()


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
