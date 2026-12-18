"""Lottery rule engine: eligibility filtering, special rules and fallback."""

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


def _is_cheng_ru(user: User) -> bool:
    return normalize(user.department) == normalize(CHENG_RU_GROUP)


def _is_drawer(prize: Prize, drawer_name: str) -> bool:
    return prize.associated_drawer is not None and normalize(
        prize.associated_drawer
    ) == normalize(drawer_name)


class LotteryManager:
    """Runs lottery draws under the configured rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        # Results (True = contained a Cheng Ru group member) of the two most
        # recent draws made by Chen Qixian / Jin Duo.
        self.last_two_draw_results: list[bool] = []
        self._winner_names: set[str] = set()

    def is_winner(self, user: User) -> bool:
        return normalize(user.name) in self._winner_names

    def _available(self) -> list[User]:
        return [u for u in self.users if not self.is_winner(u)]

    def is_protection_active(self, prize: Prize) -> bool:
        """Cheng Ru group protection applies to Ma Jiaqi's prizes when the last two
        draws by Chen Qixian / Jin Duo contained no Cheng Ru group member."""
        return (
            _is_drawer(prize, MA_JIAQI)
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        candidates = self._available()

        # Special rule: Li Bin only filters previous winners.
        if _is_drawer(prize, LI_BIN):
            return candidates

        # Fallback: force the pool to Cheng Ru group members (overrides avoidance).
        if self.is_protection_active(prize):
            return [u for u in candidates if _is_cheng_ru(u)]

        # Normal rule: avoidance-group members are drawn only after all others.
        avoid = {normalize(group) for group in prize.avoid_groups}
        primary = [u for u in candidates if normalize(u.department) not in avoid]
        if primary:
            return primary
        return [u for u in candidates if normalize(u.department) in avoid]

    def has_eligible(self, prize: Prize) -> bool:
        return bool(self._get_eligible_pool(prize))

    def _record_result(self, flag: bool) -> None:
        self.last_two_draw_results = (self.last_two_draw_results + [flag])[-2:]

    def draw(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible person remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        key = normalize(winner.name)
        if key in self._winner_names:  # anti-duplication safety check
            return None
        self._winner_names.add(key)

        if _is_drawer(prize, CHEN_QIXIAN) or _is_drawer(prize, JIN_DUO):
            self._record_result(_is_cheng_ru(winner))
        return winner
