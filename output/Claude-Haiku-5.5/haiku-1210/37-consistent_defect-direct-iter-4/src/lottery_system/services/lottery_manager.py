"""Lottery rule engine."""

from __future__ import annotations

import random

from lottery_system.constants import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
)
from lottery_system.models import Prize, User


def _norm(text: str) -> str:
    """Normalize text for case-insensitive, whitespace-tolerant comparison."""
    return " ".join(str(text).split()).casefold()


def is_cheng_ru_member(user: User) -> bool:
    """Return True if the user belongs to the Cheng Ru group."""
    return _norm(user.department) == _norm(CHENG_RU_GROUP)


class LotteryManager:
    """Performs draws while applying the lottery rules.

    Rules:
    - Previous winners are always excluded (anti-duplication).
    - Special person Li Bin: only previous winners are filtered; avoidance
      groups are not applied.
    - Cheng Ru protection: if the last two draw results of Chen Qixian / Jin Duo
      both contain no Cheng Ru member, Ma Jiaqi's pool is limited to Cheng Ru
      members (avoidance groups ignored for that draw).
    - Otherwise, members of the prize's avoidance groups remain eligible but
      are only drawn after all other members.
    """

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        self.last_two_draw_results: list[bool] = []
        self._winner_keys: set[str] = set()
        self._rng = random.Random()

    def is_winner(self, user: User) -> bool:
        return _norm(user.name) in self._winner_keys

    def is_cheng_ru_protection_active(self) -> bool:
        """True when the last two Chen/Jin draws both had no Cheng Ru winner."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _candidates(self) -> list[User]:
        return [user for user in self.users if not self.is_winner(user)]

    def _get_tiers(self, prize: Prize) -> list[list[User]]:
        """Return candidate tiers in priority order (first non-empty tier is used)."""
        candidates = self._candidates()
        drawer = _norm(prize.associated_drawer or "")

        if drawer == _norm(LI_BIN):
            return [candidates]

        if drawer == _norm(MA_JIAQI) and self.is_cheng_ru_protection_active():
            forced = [user for user in candidates if is_cheng_ru_member(user)]
            if forced:
                return [forced]

        avoid = {_norm(group) for group in prize.avoid_groups}
        primary = [user for user in candidates if _norm(user.department) not in avoid]
        secondary = [user for user in candidates if _norm(user.department) in avoid]
        return [primary, secondary]

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return all currently eligible users, ordered by draw priority."""
        pool: list[User] = []
        for tier in self._get_tiers(prize):
            pool.extend(tier)
        return pool

    def count_eligible(self, prize: Prize) -> int:
        return len(self._get_eligible_pool(prize))

    def draw(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no one is eligible."""
        winner: User | None = None
        for tier in self._get_tiers(prize):
            if tier:
                winner = self._rng.choice(tier)
                break

        if winner is not None:
            self._mark_winner(winner)

        drawer = _norm(prize.associated_drawer or "")
        if drawer in (_norm(CHEN_QIXIAN), _norm(JIN_DUO)):
            self.last_two_draw_results.append(winner is not None and is_cheng_ru_member(winner))
            self.last_two_draw_results = self.last_two_draw_results[-2:]

        return winner

    def _mark_winner(self, user: User) -> None:
        self.winners.append(user)
        self._winner_keys.add(_norm(user.name))
