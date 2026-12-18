"""Lottery rule engine: eligibility pool, special rules and fallback protection."""

from __future__ import annotations

import random

from ..models import Prize, User

SPECIAL_DRAWER_LI_BIN = "Li Bin"
FALLBACK_DRAWER_MA_JIAQI = "Ma Jiaqi"
MONITORED_DRAWERS = ("Chen Qixian", "Jin Duo")
CHENG_RU_GROUP = "Cheng Ru Group"


def _same(a: str | None, b: str) -> bool:
    return a is not None and a.strip().casefold() == b.casefold()


def _is_cheng_ru(user: User) -> bool:
    return _same(user.department, CHENG_RU_GROUP)


class LotteryManager:
    """Performs draws while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        # Cheng Ru group flags for the two most recent draws by Chen Qixian / Jin Duo.
        # True means that draw's winner belonged to the Cheng Ru group.
        self.last_two_draw_results: list[bool] = []

    @property
    def winner_names(self) -> set[str]:
        return set(self._winner_names)

    def _is_fallback_active(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        # Anti-duplication and basic filter: exclude previous winners.
        pool = [u for u in self._users if u.name not in self._winner_names]

        # Special rule: Li Bin only filters previous winners.
        if _same(prize.associated_drawer, SPECIAL_DRAWER_LI_BIN):
            return pool

        # Fallback (Cheng Ru group protection) for Ma Jiaqi, overriding avoid groups.
        if _same(prize.associated_drawer, FALLBACK_DRAWER_MA_JIAQI) and self._is_fallback_active():
            protected = [u for u in pool if _is_cheng_ru(u)]
            if protected:
                return protected

        # Normal rule: exclude avoidance groups.
        avoid = {g.strip().casefold() for g in prize.avoid_groups if g and g.strip()}
        return [u for u in pool if u.department.strip().casefold() not in avoid]

    def describe_rules(self, prize: Prize) -> str:
        """Human readable description of the rules applied to a prize round."""
        parts = ["Previous winners are excluded."]
        if _same(prize.associated_drawer, SPECIAL_DRAWER_LI_BIN):
            parts.append("Special rule: avoidance groups are NOT applied for this round.")
        elif _same(prize.associated_drawer, FALLBACK_DRAWER_MA_JIAQI) and self._is_fallback_active():
            parts.append(
                f"Fallback protection active: only {CHENG_RU_GROUP} members are eligible."
            )
        elif prize.avoid_groups:
            parts.append("Avoided groups: " + ", ".join(prize.avoid_groups) + ".")
        else:
            parts.append("No avoidance groups.")
        return " ".join(parts)

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible candidate exists."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._winner_names.add(winner.name)
        self._record_draw(prize, winner)
        return winner

    def _record_draw(self, prize: Prize, winner: User) -> None:
        drawer = prize.associated_drawer
        if drawer is None:
            return
        if any(_same(drawer, name) for name in MONITORED_DRAWERS):
            self.last_two_draw_results.append(_is_cheng_ru(winner))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif _same(drawer, FALLBACK_DRAWER_MA_JIAQI):
            # A Ma Jiaqi draw starts a new monitoring window.
            self.last_two_draw_results = []
