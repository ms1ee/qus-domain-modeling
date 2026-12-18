"""Lottery rule engine and draw execution."""
from __future__ import annotations

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    normalize,
)
from lottery_system.services.result_manager import ResultManager

FALLBACK_TRIGGER_DRAWERS = (CHEN_QIXIAN, JIN_DUO)


class LotteryManager:
    """Runs lottery draws while applying the rule engine.

    last_two_draw_results holds, for the most recent draws made by
    Chen Qixian or Jin Duo, whether the drawn person belonged to the
    Cheng Ru group (True) or not (False). Only the last two entries matter.
    """

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        self.last_two_draw_results: list[bool] = []
        self._rng = rng if rng is not None else random.Random()
        # Name of the Ma Jiaqi prize whose pool is currently under Cheng Ru protection.
        self._protected_prize: str | None = None

    # ----- helpers -------------------------------------------------------
    @staticmethod
    def _drawer_is(prize: Prize, name: str) -> bool:
        return prize.associated_drawer is not None and normalize(
            prize.associated_drawer
        ) == normalize(name)

    @staticmethod
    def _in_cheng_ru(user: User) -> bool:
        return normalize(user.department) == normalize(CHENG_RU_GROUP)

    def _available_users(self) -> list[User]:
        return [u for u in self.users if not self.result_manager.is_winner(u)]

    def _record_draw(self, is_cheng_ru: bool) -> None:
        self.last_two_draw_results.append(is_cheng_ru)
        self.last_two_draw_results = self.last_two_draw_results[-2:]

    def is_fallback_active(self) -> bool:
        """True when the last two Chen/Jin results contain no Cheng Ru member."""
        recent = self.last_two_draw_results[-2:]
        return len(recent) == 2 and not any(recent)

    # ----- rule engine ---------------------------------------------------
    def _fallback_pool(self, prize: Prize) -> list[User] | None:
        """Cheng Ru protection pool for Ma Jiaqi prizes, or None if not applicable."""
        if not self._drawer_is(prize, MA_JIAQI):
            return None
        active = self.is_fallback_active() or self._protected_prize == prize.name
        if not active:
            return None
        protected = [u for u in self._available_users() if self._in_cheng_ru(u)]
        return protected if protected else None

    def _normal_pool(self, prize: Prize) -> list[User]:
        candidates = self._available_users()
        if self._drawer_is(prize, LI_BIN):
            # Special rule: only previous winners are filtered.
            return candidates
        avoid = {normalize(g) for g in (prize.avoid_groups or [])}
        return [u for u in candidates if normalize(u.department) not in avoid]

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        fallback = self._fallback_pool(prize)
        if fallback is not None:
            return fallback
        return self._normal_pool(prize)

    def describe_rule(self, prize: Prize) -> str:
        rules: list[str] = []
        if prize.associated_drawer:
            rules.append(f"Lottery person: {prize.associated_drawer}.")
        rules.append("Previous winners are excluded.")
        if self._drawer_is(prize, LI_BIN):
            rules.append("Special rule for Li Bin: avoidance groups are not applied.")
        elif prize.avoid_groups:
            rules.append("Avoid groups: " + ", ".join(prize.avoid_groups) + ".")
        if self._drawer_is(prize, MA_JIAQI):
            rules.append(
                "Fallback: if the last two results of Chen Qixian/Jin Duo contain "
                "no Cheng Ru Group member, only Cheng Ru Group members are eligible."
            )
        return " ".join(rules)

    # ----- draw ----------------------------------------------------------
    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no one is eligible."""
        # The Cheng Ru protection covers one Ma Jiaqi prize; end it when another prize starts.
        if self._protected_prize is not None and self._protected_prize != prize.name:
            self._protected_prize = None
            self.last_two_draw_results.clear()

        fallback = self._fallback_pool(prize)
        pool = fallback if fallback is not None else self._normal_pool(prize)
        if not pool:
            return None

        winner = self._rng.choice(pool)
        self.result_manager.add_winner(winner, prize)

        if any(self._drawer_is(prize, name) for name in FALLBACK_TRIGGER_DRAWERS):
            self._record_draw(self._in_cheng_ru(winner))
        elif fallback is not None:
            # Protection applies to the whole Ma Jiaqi prize pool for this round.
            self._protected_prize = prize.name
        return winner
