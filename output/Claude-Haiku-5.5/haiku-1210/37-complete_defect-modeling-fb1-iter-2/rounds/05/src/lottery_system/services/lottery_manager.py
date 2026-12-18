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


def _norm(value: str | None) -> str:
    """Normalize names/groups for comparison (case and extra spaces ignored)."""
    return " ".join((value or "").split()).casefold()


_CHENG_RU_KEY = _norm(CHENG_RU_GROUP)
_TRACKED_DRAWERS = (_norm(CHEN_QIXIAN), _norm(JIN_DUO))


def _is_cheng_ru(department: str) -> bool:
    return _norm(department) == _CHENG_RU_KEY


class LotteryManager:
    """Performs lottery draws while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self.winners: list[User] = []
        # Completed rounds of Chen Qixian / Jin Duo: True if the round produced
        # a Cheng Ru group member.
        self._committed_results: list[bool] = []
        # Round currently being drawn by a tracked lottery person.
        self._pending_prize: Prize | None = None
        self._pending_hit: bool = False

    # ----- fallback state -----------------------------------------------
    @property
    def last_two_draw_results(self) -> list[bool]:
        """Most recent (up to two) tracked-person round results, including the open round."""
        results = list(self._committed_results)
        if self._pending_prize is not None:
            results.append(self._pending_hit)
        return results[-FALLBACK_TRIGGER_COUNT:]

    @last_two_draw_results.setter
    def last_two_draw_results(self, value: list[bool]) -> None:
        self._committed_results = [bool(item) for item in value][-FALLBACK_TRIGGER_COUNT:]
        self._pending_prize = None
        self._pending_hit = False

    def is_fallback_active(self) -> bool:
        """Fallback is active when the last two results both lack Cheng Ru group members."""
        results = self.last_two_draw_results
        return len(results) == FALLBACK_TRIGGER_COUNT and not any(results)

    def _commit_pending_round(self) -> None:
        if self._pending_prize is None:
            return
        self._committed_results.append(self._pending_hit)
        self._committed_results = self._committed_results[-FALLBACK_TRIGGER_COUNT:]
        self._pending_prize = None
        self._pending_hit = False

    # ----- rule helpers -------------------------------------------------
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        base = [user for user in self._users if user.name not in self._winner_names]
        drawer = _norm(prize.associated_drawer)

        # Special rule: Li Bin's prizes only exclude previous winners.
        if drawer == _norm(LI_BIN):
            return base

        # Fallback protection: Ma Jiaqi's prize is limited to Cheng Ru group,
        # overriding any avoidance groups.
        if drawer == _norm(MA_JIAQI) and self.is_fallback_active():
            return [user for user in base if _is_cheng_ru(user.department)]

        avoid = {_norm(group) for group in prize.avoid_groups}
        return [user for user in base if _norm(user.department) not in avoid]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the eligible pool of a prize."""
        return self._get_eligible_pool(prize)

    def get_rule_description(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        parts: list[str] = []
        drawer = prize.associated_drawer
        parts.append(f"Lottery person: {drawer or 'not specified'}.")
        if _norm(drawer) == _norm(LI_BIN):
            parts.append(
                "Special rule: only previous winners are excluded; "
                "avoidance groups are not applied."
            )
        else:
            parts.append("Previous winners are excluded.")
            if _norm(drawer) == _norm(MA_JIAQI) and self.is_fallback_active():
                parts.append(
                    "Fallback active: only Cheng Ru group members are eligible "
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
        drawer = _norm(prize.associated_drawer)
        tracked = drawer in _TRACKED_DRAWERS

        # A different prize starts a new round: close any pending tracked round.
        if self._pending_prize is not None and (
            not tracked or self._pending_prize.name != prize.name
        ):
            self._commit_pending_round()

        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._winner_names.add(winner.name)
        self.winners.append(winner)

        if tracked:
            if self._pending_prize is None:
                self._pending_prize = prize
                self._pending_hit = False
            if _is_cheng_ru(winner.department):
                self._pending_hit = True
        return winner

    def finish_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Close the round for fallback tracking if it belongs to a tracked lottery person."""
        if self._pending_prize is not None and self._pending_prize.name == prize.name:
            self._commit_pending_round()
