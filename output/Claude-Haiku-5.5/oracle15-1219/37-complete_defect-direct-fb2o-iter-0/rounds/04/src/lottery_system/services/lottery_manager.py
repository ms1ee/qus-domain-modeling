"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def _norm(value) -> str:
    return (value or "").strip().casefold()


def describe_rules(prize: Prize) -> str:
    """Human-readable description of the rules applied to a prize round."""
    parts: list[str] = []
    if prize.associated_drawer:
        parts.append(f"Lottery person: {prize.associated_drawer}.")
    parts.append("Previous winners are excluded.")
    drawer = _norm(prize.associated_drawer)
    if drawer == _norm(LI_BIN):
        parts.append("Special rule: avoidance groups are not applied.")
    elif prize.avoid_groups:
        parts.append("Avoidance groups: " + ", ".join(prize.avoid_groups) + ".")
    if drawer == _norm(MA_JIAQI):
        parts.append(
            f"Fallback: if the last draws of {CHEN_QIXIAN} and {JIN_DUO} both had no "
            f"{CHENG_RU_GROUP} winners, only {CHENG_RU_GROUP} members are eligible."
        )
    return " ".join(parts)


class LotteryManager:
    """Runs lottery draws for a set of participants."""

    def __init__(self, users):
        self.users: list[User] = list(users)
        self.results = ResultManager()
        self.last_two_draw_results: list[bool] = []

    def _available_users(self) -> list[User]:
        return [u for u in self.users if not self.results.has_won(u)]

    def _fallback_active(self) -> bool:
        return (
            len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = self._available_users()
        drawer = _norm(prize.associated_drawer)

        # Special rule: Li Bin's prizes only exclude previous winners.
        if drawer == _norm(LI_BIN):
            return available

        # Fallback: force the pool to Cheng Ru Group members, overriding avoidance.
        if drawer == _norm(MA_JIAQI) and self._fallback_active():
            protected = [
                u for u in available if _norm(u.department) == _norm(CHENG_RU_GROUP)
            ]
            if protected:
                return protected

        avoid = {_norm(g) for g in prize.avoid_groups}
        return [u for u in available if _norm(u.department) not in avoid]

    def draw_next(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self.results.add_winner(winner, prize)
        return winner

    def record_round(self, prize: Prize, winners: list[User]) -> None:
        """Update fallback history after a round finished (or was terminated)."""
        if not winners:
            return
        drawer = _norm(prize.associated_drawer)
        if drawer not in (_norm(CHEN_QIXIAN), _norm(JIN_DUO)):
            return
        hit = any(_norm(w.department) == _norm(CHENG_RU_GROUP) for w in winners)
        self.last_two_draw_results.append(hit)
        self.last_two_draw_results = self.last_two_draw_results[-2:]
