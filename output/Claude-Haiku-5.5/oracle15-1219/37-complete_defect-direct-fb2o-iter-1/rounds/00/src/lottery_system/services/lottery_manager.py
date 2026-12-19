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


class LotteryManager:
    """Runs lottery rounds over a fixed list of users."""

    def __init__(self, users) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self._round_winners: list[User] = []
        # For each completed round of Chen Qixian / Jin Duo: True if the round
        # produced at least one Cheng Ru group member. Only the latest two are kept.
        self.last_two_draw_results: list[bool] = []

    # ----- rule helpers -------------------------------------------------
    def is_cheng_ru_protection_active(self) -> bool:
        """True if the last two drawers' rounds had no Cheng Ru group member."""
        return len(self.last_two_draw_results) >= 2 and not any(
            self.last_two_draw_results[-2:]
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        candidates = [u for u in self._users if u.name not in self._winner_names]
        drawer = prize.associated_drawer

        # Special rule: Li Bin only filters previous winners.
        if drawer == LI_BIN:
            return candidates

        # Fallback rule: Ma Jiaqi's pool is forced to Cheng Ru group members,
        # overriding avoidance groups.
        if drawer == MA_JIAQI and self.is_cheng_ru_protection_active():
            return [u for u in candidates if u.department == CHENG_RU_GROUP]

        # Default rule: exclude previous winners and avoidance groups.
        return [u for u in candidates if u.department not in prize.avoid_groups]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        return self._get_eligible_pool(prize)

    def describe_rules(self, prize: Prize) -> list[str]:
        rules = ["Previous winners are excluded."]
        drawer = prize.associated_drawer
        if drawer:
            rules.append(f"Lottery person: {drawer}.")
        if drawer == LI_BIN:
            rules.append(
                "Special rule: only previous winners are filtered; "
                "avoidance groups do not apply."
            )
        elif drawer == MA_JIAQI and self.is_cheng_ru_protection_active():
            rules.append(
                f"Fallback rule active: only '{CHENG_RU_GROUP}' members are "
                "eligible (avoidance groups overridden)."
            )
        elif prize.avoid_groups:
            rules.append("Avoid groups: " + ", ".join(prize.avoid_groups) + ".")
        return rules

    # ----- drawing ------------------------------------------------------
    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible person remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = random.choice(pool)
        self._winner_names.add(user.name)
        self._round_winners.append(user)
        return user

    def finish_round(self, prize: Prize) -> None:
        """Close the current round and update the fallback bookkeeping."""
        drawer = prize.associated_drawer
        if drawer in TRACKED_DRAWERS:
            had_cheng_ru = any(u.department == CHENG_RU_GROUP for u in self._round_winners)
            self.last_two_draw_results.append(had_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == MA_JIAQI:
            self.last_two_draw_results.clear()
        self._round_winners = []
