"""Lottery rule engine."""

import random

from lottery_system.config import CHEN_QIXIAN, CHENG_RU_GROUP, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User


def _norm(value: str | None) -> str:
    return (value or "").strip().casefold()


class LotteryManager:
    """Draws winners while enforcing the lottery rules.

    Rules:
    - Previous winners are never drawn again.
    - Members of the prize's avoidance groups are excluded.
    - Drawer "Li Bin" gets relaxed filtering (avoidance groups are not applied).
    - Cheng Ru group protection: if the results of the last two lottery persons
      (Chen Qixian, Jin Duo) contain no Cheng Ru group member, the prize drawn by
      Ma Jiaqi is restricted to Cheng Ru group members (overriding avoidance groups).
    """

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        self._winner_keys: set[str] = set()
        self._round_winners: list[User] = []
        # Per-round results (True = round contained a Cheng Ru group member)
        # of the most recent lottery persons Chen Qixian / Jin Duo.
        self.last_two_draw_results: list[bool] = []

    # ----- helpers -------------------------------------------------------
    def is_cheng_ru(self, user: User) -> bool:
        return _norm(user.department) == _norm(CHENG_RU_GROUP)

    def _is_winner(self, user: User) -> bool:
        return _norm(user.name) in self._winner_keys

    def is_cheng_ru_protection_active(self, prize: Prize) -> bool:
        if _norm(prize.associated_drawer) != _norm(MA_JIAQI):
            return False
        history = self.last_two_draw_results
        return len(history) == 2 and not any(history)

    # ----- rule engine ---------------------------------------------------
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [u for u in self.users if not self._is_winner(u)]
        drawer = _norm(prize.associated_drawer)

        if drawer == _norm(LI_BIN):
            return available
        if self.is_cheng_ru_protection_active(prize):
            return [u for u in available if self.is_cheng_ru(u)]

        avoid = {_norm(g) for g in prize.avoid_groups}
        return [u for u in available if _norm(u.department) not in avoid]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no candidate is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self.winners.append(winner)
        self._winner_keys.add(_norm(winner.name))
        self._round_winners.append(winner)
        return winner

    def finish_round(self, prize: Prize) -> None:
        """Close the current prize round and update the fallback-rule history."""
        round_winners = self._round_winners
        self._round_winners = []
        drawer = _norm(prize.associated_drawer)

        if drawer in (_norm(CHEN_QIXIAN), _norm(JIN_DUO)):
            has_cheng_ru = any(self.is_cheng_ru(u) for u in round_winners)
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == _norm(MA_JIAQI):
            # The protection has been consumed by this round.
            self.last_two_draw_results = []
