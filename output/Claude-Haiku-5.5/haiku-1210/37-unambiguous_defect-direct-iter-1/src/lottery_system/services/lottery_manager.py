"""Lottery rule engine: eligibility filtering, fallback protection and draws."""
from __future__ import annotations

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    is_cheng_ru_member,
    normalize,
)


class LotteryManager:
    """Runs draws for prizes while enforcing all lottery rules.

    Rules:
    - Previous winners are never drawn again (regardless of prize).
    - Members of the prize's avoidance groups are excluded.
    - If the lottery person is "Li Bin", avoidance groups are ignored (relaxed rules).
    - Cheng Ru protection: if the last two draws by Chen Qixian / Jin Duo both had no
      Cheng Ru group winner, a draw by Ma Jiaqi is restricted to Cheng Ru group members
      (overriding avoidance groups). If no such member is available, the normal pool is used.
    """

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self._winners: list[User] = []
        self.last_two_draw_results: list[bool] = []
        self._rng = rng if rng is not None else random.SystemRandom()

    @property
    def winners(self) -> list[User]:
        """Winners in the order they were drawn."""
        return list(self._winners)

    def is_winner(self, user: User) -> bool:
        return normalize(user.name) in self._winner_names

    def is_cheng_ru_protection_active(self) -> bool:
        """True when the last two Chen/Jin draws both produced no Cheng Ru winner."""
        return len(self.last_two_draw_results) >= 2 and not any(self.last_two_draw_results[-2:])

    def _available_users(self) -> list[User]:
        return [user for user in self._users if normalize(user.name) not in self._winner_names]

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        available = self._available_users()
        drawer = normalize(prize.associated_drawer)

        if drawer == normalize(LI_BIN):
            # Relaxed rules: only previous winners are excluded.
            return available

        if drawer == normalize(MA_JIAQI) and self.is_cheng_ru_protection_active():
            forced = [user for user in available if is_cheng_ru_member(user)]
            if forced:
                return forced

        avoid = {normalize(group) for group in prize.avoid_groups}
        return [user for user in available if normalize(user.department) not in avoid]

    def count_eligible(self, prize: Prize) -> int:
        """Number of users currently eligible for the prize."""
        return len(self._get_eligible_pool(prize))

    def draw(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible user remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_names.add(normalize(user.name))
        self._winners.append(user)
        self._record_draw(prize, user)
        return user

    def _record_draw(self, prize: Prize, user: User) -> None:
        drawer = normalize(prize.associated_drawer)
        if drawer in (normalize(CHEN_QIXIAN), normalize(JIN_DUO)):
            self.last_two_draw_results.append(is_cheng_ru_member(user))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
