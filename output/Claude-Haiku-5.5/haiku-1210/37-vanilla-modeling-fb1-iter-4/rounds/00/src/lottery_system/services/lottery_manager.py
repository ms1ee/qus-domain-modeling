"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""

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
)
from lottery_system.services.result_manager import ResultManager

FALLBACK_TRIGGER_PERSONS = (CHEN_QIXIAN, JIN_DUO)
FALLBACK_TARGET_PERSON = MA_JIAQI
FALLBACK_WINDOW = 2


def _norm(text: str) -> str:
    return text.strip().casefold()


def is_cheng_ru_member(user: User) -> bool:
    return _norm(user.department) == _norm(CHENG_RU_GROUP)


class LotteryManager:
    """Applies the lottery rules and performs draws."""

    def __init__(self, users) -> None:
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        # Cheng Ru membership of the latest draws by Chen Qixian and Jin Duo (max 2).
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    def is_winner(self, user: User) -> bool:
        return self.result_manager.has_winner(user)

    def is_fallback_active(self) -> bool:
        return (
            len(self.last_two_draw_results) == FALLBACK_WINDOW
            and not any(self.last_two_draw_results)
        )

    def _fallback_pool(self, prize: Prize, pool: list[User]) -> list[User] | None:
        """Cheng Ru protected pool if the fallback applies to this prize, else None."""
        if prize.associated_drawer != FALLBACK_TARGET_PERSON:
            return None
        if not self.is_fallback_active():
            return None
        protected = [u for u in pool if is_cheng_ru_member(u)]
        return protected or None

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        pool = [u for u in self.users if not self.is_winner(u)]

        if prize.associated_drawer == LI_BIN:
            return pool

        protected = self._fallback_pool(prize, pool)
        if protected is not None:
            return protected

        avoided = {_norm(g) for g in prize.avoid_groups}
        return [u for u in pool if _norm(u.department) not in avoided]

    def describe_rule(self, prize: Prize) -> str:
        if prize.associated_drawer == LI_BIN:
            return (
                "Special rule (Li Bin): only previous winners are excluded; "
                "avoidance groups are NOT applied."
            )
        pool = [u for u in self.users if not self.is_winner(u)]
        if self._fallback_pool(prize, pool) is not None:
            return (
                "Cheng Ru protection: only Cheng Ru Group members who have not won "
                "are eligible; avoidance groups are overridden."
            )
        groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
        return f"Previous winners are excluded; avoidance groups: {groups}."

    def draw(self, prize: Prize) -> User | None:
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self.result_manager.add_winner(user, prize)
        if prize.associated_drawer in FALLBACK_TRIGGER_PERSONS:
            self.last_two_draw_results.append(is_cheng_ru_member(user))
            del self.last_two_draw_results[:-FALLBACK_WINDOW]
        return user
