"""Lottery rule engine: eligibility pools, special rules, fallback and anti-duplication."""

from __future__ import annotations

import random

from lottery_system.models import (
    CHENG_RU_GROUP,
    FALLBACK_TRIGGER_DRAWERS,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    normalize,
    same_name,
)
from lottery_system.services.result_manager import ResultManager


class LotteryManager:
    """Runs lottery draws for prizes applying the configured rules."""

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        self.last_two_draw_results: list[bool] = []
        self._winner_keys: set[str] = set()
        self._rng = rng or random.Random()

    # ----- helpers -------------------------------------------------------
    def has_won(self, user: User) -> bool:
        return normalize(user.name) in self._winner_keys

    @staticmethod
    def is_cheng_ru_member(user: User) -> bool:
        return normalize(user.department) == normalize(CHENG_RU_GROUP)

    def _fallback_active(self) -> bool:
        """Fallback triggers when the last two trigger-drawer results both had no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    # ----- rule engine ---------------------------------------------------
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [u for u in self.users if not self.has_won(u)]
        drawer = prize.associated_drawer

        # Special rule: Li Bin's prizes only filter previous winners.
        if same_name(drawer, LI_BIN):
            return available

        # Fallback (Cheng Ru group protection) for Ma Jiaqi's prize pool.
        if same_name(drawer, MA_JIAQI) and self._fallback_active():
            forced = [u for u in available if self.is_cheng_ru_member(u)]
            if forced:
                return forced

        # Basic rule: exclude previous winners and avoidance groups.
        avoided = {normalize(group) for group in prize.avoid_groups}
        return [u for u in available if normalize(u.department) not in avoided]

    def describe_rule(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        drawer = prize.associated_drawer
        rules = ["previous winners are excluded"]
        if same_name(drawer, LI_BIN):
            rules.append("special rule for Li Bin: avoidance groups are not applied")
        else:
            if prize.avoid_groups:
                rules.append("avoidance groups: " + ", ".join(prize.avoid_groups))
            else:
                rules.append("no avoidance groups")
            if same_name(drawer, MA_JIAQI):
                if self._fallback_active():
                    rules.append(
                        "Cheng Ru Group protection ACTIVE: only Cheng Ru Group members are eligible"
                    )
                else:
                    rules.append(
                        "Cheng Ru Group protection applies if the last two Chen Qixian/Jin Duo "
                        "draws had no Cheng Ru Group winner"
                    )
        return "; ".join(rules)

    # ----- drawing -------------------------------------------------------
    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_keys.add(normalize(user.name))
        self.result_manager.add_winner(user, prize)
        return user

    def finish_round(self, prize: Prize, winners: list[User]) -> None:
        """Record the round outcome for the fallback mechanism."""
        if not winners:
            return
        if any(same_name(prize.associated_drawer, d) for d in FALLBACK_TRIGGER_DRAWERS):
            hit = any(self.is_cheng_ru_member(u) for u in winners)
            self.last_two_draw_results = (self.last_two_draw_results + [hit])[-2:]
