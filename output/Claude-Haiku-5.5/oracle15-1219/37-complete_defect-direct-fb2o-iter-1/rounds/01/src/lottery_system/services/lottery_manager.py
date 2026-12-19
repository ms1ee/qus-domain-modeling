"""Lottery rule engine: eligibility filtering, drawing and fallback protection."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
TRACKED_DRAWERS = (CHEN_QIXIAN, JIN_DUO)


def _norm(text) -> str:
    """Normalize names for comparison: collapse whitespace, ignore case."""
    return " ".join(str(text or "").split()).casefold()


class LotteryManager:
    """Runs lottery rounds over a fixed list of users."""

    def __init__(self, users) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self._round_prize: Prize | None = None
        self._round_winners: list[User] = []
        # For each completed round of Chen Qixian / Jin Duo: True if the round
        # produced at least one Cheng Ru group member. Only the latest two are kept.
        self.last_two_draw_results: list[bool] = []

    # ----- rule helpers -------------------------------------------------
    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return _norm(user.department) == _norm(CHENG_RU_GROUP)

    @staticmethod
    def _drawer_is(prize: Prize, drawer_name: str) -> bool:
        return prize.associated_drawer is not None and _norm(prize.associated_drawer) == _norm(drawer_name)

    def is_cheng_ru_protection_active(self) -> bool:
        """True if the last two drawers' rounds had no Cheng Ru group member."""
        return len(self.last_two_draw_results) >= 2 and not any(
            self.last_two_draw_results[-2:]
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        candidates = [u for u in self._users if u.name not in self._winner_names]

        # Special rule: Li Bin only filters previous winners.
        if self._drawer_is(prize, LI_BIN):
            return candidates

        # Fallback rule: Ma Jiaqi's pool is forced to Cheng Ru group members,
        # overriding avoidance groups.
        if self._drawer_is(prize, MA_JIAQI) and self.is_cheng_ru_protection_active():
            return [u for u in candidates if self._is_cheng_ru(u)]

        # Default rule: exclude previous winners and avoidance groups.
        excluded = {_norm(g) for g in prize.avoid_groups}
        return [u for u in candidates if _norm(u.department) not in excluded]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        return self._get_eligible_pool(prize)

    def describe_rules(self, prize: Prize) -> list[str]:
        rules = ["Previous winners are excluded."]
        drawer = prize.associated_drawer
        if drawer:
            rules.append(f"Lottery person: {drawer}.")
        if self._drawer_is(prize, LI_BIN):
            rules.append(
                "Special rule: only previous winners are filtered; "
                "avoidance groups do not apply."
            )
        elif self._drawer_is(prize, MA_JIAQI) and self.is_cheng_ru_protection_active():
            rules.append(
                f"Fallback rule active: only '{CHENG_RU_GROUP}' members are "
                "eligible (avoidance groups overridden)."
            )
        elif prize.avoid_groups:
            rules.append("Avoid groups: " + ", ".join(prize.avoid_groups) + ".")
        return rules

    # ----- round bookkeeping -------------------------------------------
    def _apply_round(self, prize: Prize, winners: list[User]) -> None:
        """Update the fallback bookkeeping for one completed round."""
        if self._drawer_is(prize, CHEN_QIXIAN) or self._drawer_is(prize, JIN_DUO):
            had_cheng_ru = any(self._is_cheng_ru(u) for u in winners)
            self.last_two_draw_results.append(had_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif self._drawer_is(prize, MA_JIAQI):
            self.last_two_draw_results.clear()

    def _close_round(self) -> None:
        if self._round_prize is not None:
            self._apply_round(self._round_prize, self._round_winners)
        self._round_prize = None
        self._round_winners = []

    # ----- drawing ------------------------------------------------------
    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible person remains."""
        if self._round_prize is None or self._round_prize.name != prize.name:
            self._close_round()
            self._round_prize = prize
            self._round_winners = []
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = random.choice(pool)
        self._winner_names.add(user.name)
        self._round_winners.append(user)
        return user

    def finish_round(self, prize: Prize) -> None:
        """Close the round for the prize and update the fallback bookkeeping."""
        if self._round_prize is not None and self._round_prize.name == prize.name:
            self._close_round()
        else:
            self._close_round()
            self._apply_round(prize, [])
