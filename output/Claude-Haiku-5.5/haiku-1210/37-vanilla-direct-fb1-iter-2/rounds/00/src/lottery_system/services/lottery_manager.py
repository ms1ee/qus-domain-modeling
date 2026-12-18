"""Lottery rule engine: eligibility filtering, special rules and fallback protection."""
from __future__ import annotations

import random
from collections.abc import Iterable

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def _norm(text: str | None) -> str:
    return (text or "").strip().casefold()


def is_cheng_ru_member(user: User) -> bool:
    """True if the user belongs to the Cheng Ru group."""
    return _norm(user.department) == _norm(CHENG_RU_GROUP)


def _is_person(drawer: str | None, person: str) -> bool:
    return _norm(drawer) == _norm(person)


def describe_rules(prize: Prize) -> str:
    """Human-readable description of the rules applied to a prize round."""
    parts = ["Previous winners are excluded."]
    if _is_person(prize.associated_drawer, LI_BIN):
        parts.append("Special rule (Li Bin): avoidance groups are NOT applied.")
    elif prize.avoid_groups:
        parts.append(f"Avoidance groups: {', '.join(prize.avoid_groups)}.")
    else:
        parts.append("No avoidance groups.")
    if _is_person(prize.associated_drawer, MA_JIAQI):
        parts.append(
            "Cheng Ru Group protection: if the last two rounds drawn by "
            "Chen Qixian and Jin Duo both had no Cheng Ru Group winners, "
            "candidates are limited to Cheng Ru Group members."
        )
    return " ".join(parts)


class LotteryManager:
    """Maintains lottery state (winners, fallback history) and draws winners."""

    def __init__(self, users: Iterable[User], rng: random.Random | None = None) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        # Results of the most recent rounds drawn by Chen Qixian / Jin Duo.
        # True means that round produced at least one Cheng Ru Group winner.
        self.last_two_draw_results: list[bool] = []
        self._rng = rng or random.Random()

    def has_won(self, user: User) -> bool:
        return user.name in self._winner_names

    def _fallback_active(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Compute the users who may win the given prize right now."""
        pool = [user for user in self._users if user.name not in self._winner_names]

        # Fallback: Ma Jiaqi's prize is limited to Cheng Ru Group members.
        # If no Cheng Ru member is left, the fallback cannot be satisfied and
        # the normal rules apply instead.
        if _is_person(prize.associated_drawer, MA_JIAQI) and self._fallback_active():
            forced = [user for user in pool if is_cheng_ru_member(user)]
            if forced:
                return forced

        # Special rule: Li Bin's prizes only exclude previous winners.
        if _is_person(prize.associated_drawer, LI_BIN):
            return pool

        avoid = {_norm(group) for group in prize.avoid_groups}
        return [user for user in pool if _norm(user.department) not in avoid]

    def draw_one(self, prize: Prize) -> User | None:
        """Randomly draw one eligible winner. Returns None if no candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_names.add(winner.name)
        return winner

    def finish_round(self, prize: Prize, winners: Iterable[User]) -> None:
        """Update fallback history after a round has completed."""
        winners = list(winners)
        if _is_person(prize.associated_drawer, CHEN_QIXIAN) or _is_person(
            prize.associated_drawer, JIN_DUO
        ):
            has_cheng_ru = any(is_cheng_ru_member(user) for user in winners)
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif _is_person(prize.associated_drawer, MA_JIAQI):
            # Ma Jiaqi's round has been processed; start a fresh history.
            self.last_two_draw_results.clear()
