"""Lottery rule engine: eligibility filtering, special rules and fallback protection."""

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


def _norm(text: str | None) -> str:
    return (text or "").strip().casefold()


class LotteryManager:
    """Draws winners while enforcing the lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self.winners: list[User] = []
        # Results (True = contained a Cheng Ru Group member) of the most recent
        # draws made by the consecutive lottery persons Chen Qixian and Jin Duo.
        self.last_two_draw_results: list[bool] = []

    # ------------------------------------------------------------ helpers
    def _available(self) -> list[User]:
        """Members who have not won yet (anti-duplication)."""
        return [u for u in self._users if _norm(u.name) not in self._winner_names]

    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return _norm(user.department) == _norm(CHENG_RU_GROUP)

    def _fallback_active(self) -> bool:
        """True when the last two Chen/Jin draws both contained no Cheng Ru Group member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    @staticmethod
    def _is_li_bin(prize: Prize) -> bool:
        return _norm(prize.associated_drawer) == _norm(LI_BIN)

    def _record_draw(self, winner: User) -> None:
        self.last_two_draw_results.append(self._is_cheng_ru(winner))
        self.last_two_draw_results = self.last_two_draw_results[-2:]

    # ------------------------------------------------------------ rule engine
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Primary pool: previous winners excluded and avoidance-group members excluded.

        Special rules:
        - Li Bin: only previous winners are excluded.
        - Ma Jiaqi under Cheng Ru Group fallback: pool limited to Cheng Ru Group members
          (overrides avoidance groups).
        """
        available = self._available()
        drawer = _norm(prize.associated_drawer)

        if drawer == _norm(MA_JIAQI) and self._fallback_active():
            protected = [u for u in available if self._is_cheng_ru(u)]
            if protected:
                return protected

        if self._is_li_bin(prize):
            return available

        avoid = {_norm(group) for group in prize.avoid_groups}
        return [u for u in available if _norm(u.department) not in avoid]

    def _get_deferred_pool(self, prize: Prize) -> list[User]:
        """Avoidance-group members: eligible, but drawn only after other members."""
        if self._is_li_bin(prize):
            return []
        avoid = {_norm(group) for group in prize.avoid_groups}
        if not avoid:
            return []
        return [u for u in self._available() if _norm(u.department) in avoid]

    # ------------------------------------------------------------ drawing
    def draw_winner(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None when no one is eligible."""
        drawer = _norm(prize.associated_drawer)
        pool = self._get_eligible_pool(prize)
        if not pool:
            pool = self._get_deferred_pool(prize)
        if not pool:
            return None

        winner = random.choice(pool)
        self._winner_names.add(_norm(winner.name))
        self.winners.append(winner)

        if drawer in (_norm(CHEN_QIXIAN), _norm(JIN_DUO)):
            self._record_draw(winner)
        return winner
