"""Lottery rule engine: eligibility filtering, special rules and fallback protection."""
from __future__ import annotations

import random
from typing import Iterable

from lottery_system.models import (
    CHENG_RU_GROUP,
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    normalize,
)

_FALLBACK_TRIGGER_DRAWERS = {normalize(CHEN_QIXIAN), normalize(JIN_DUO)}


class LotteryManager:
    """Runs lottery draws for a fixed list of users while enforcing the rules.

    Rules:
    - Previous winners are always excluded (anti-duplication, any prize type).
    - Default: members of the prize's avoidance groups are excluded.
    - Lottery person "Li Bin": relaxed rules (avoidance groups are ignored).
    - Fallback (Cheng Ru group protection): if the last two results of the lottery persons
      Chen Qixian / Jin Duo both contain no Cheng Ru Group winner, the lottery person
      Ma Jiaqi's pool is limited to Cheng Ru Group members (even if it is an avoidance group).
    """

    def __init__(self, users: Iterable[User], rng: random.Random | None = None) -> None:
        self._users: list[User] = list(users)
        self._rng = rng if rng is not None else random.Random()
        self._winner_keys: set[str] = set()
        self._winners: list[User] = []
        self._round_winners: list[User] = []
        # Per-round flags (True = that round contained a Cheng Ru Group winner)
        # for the lottery persons Chen Qixian / Jin Duo; keeps only the last two.
        self.last_two_draw_results: list[bool] = []

    @property
    def winners(self) -> list[User]:
        return list(self._winners)

    def has_won(self, user: User) -> bool:
        return normalize(user.name) in self._winner_keys

    def is_fallback_active(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        pool = [user for user in self._users if not self.has_won(user)]
        drawer = normalize(prize.associated_drawer or "")

        if drawer == normalize(LI_BIN):
            return pool

        if drawer == normalize(MA_JIAQI) and self.is_fallback_active():
            return [user for user in pool if user.is_in_group(CHENG_RU_GROUP)]

        avoid = {normalize(group) for group in prize.avoid_groups}
        return [user for user in pool if normalize(user.department) not in avoid]

    def eligible_count(self, prize: Prize) -> int:
        return len(self._get_eligible_pool(prize))

    def draw_one(self, prize: Prize) -> User | None:
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_keys.add(normalize(user.name))
        self._winners.append(user)
        self._round_winners.append(user)
        return user

    def end_round(self, prize: Prize) -> None:
        drawer = normalize(prize.associated_drawer or "")
        if drawer in _FALLBACK_TRIGGER_DRAWERS:
            hit = any(user.is_in_group(CHENG_RU_GROUP) for user in self._round_winners)
            self.last_two_draw_results = (self.last_two_draw_results + [hit])[-2:]
        self._round_winners = []
