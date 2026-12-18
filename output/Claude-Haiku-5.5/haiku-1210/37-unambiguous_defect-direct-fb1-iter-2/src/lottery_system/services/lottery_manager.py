"""Lottery rule engine."""
from __future__ import annotations

import random

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def _norm(value: str | None) -> str:
    return (value or "").strip()


class LotteryManager:
    """Draws winners while enforcing the lottery rules.

    Rules:
    - Basic filtering: previous winners and the prize's avoidance groups are excluded.
    - Li Bin: relaxed filtering (group avoidance is waived; previous winners are still excluded).
    - Cheng Ru group protection: if the last two draws by Chen Qixian / Jin Duo
      contained no Cheng Ru group member, Ma Jiaqi's prize pool is forcibly limited
      to Cheng Ru group members (even if the group is an avoidance group).
    - Anti-duplication: a person can win at most once across all prizes.
    """

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.drawn_names: set[str] = set()
        self.last_two_draw_results: list[bool] = []

    def _fallback_active(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [u for u in self.users if _norm(u.name) not in self.drawn_names]
        drawer = _norm(prize.associated_drawer)

        if drawer == LI_BIN:
            return available

        if drawer == MA_JIAQI and self._fallback_active():
            return [u for u in available if _norm(u.department) == CHENG_RU_GROUP]

        avoid = {_norm(g) for g in prize.avoid_groups}
        return [u for u in available if _norm(u.department) not in avoid]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible person remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = random.choice(pool)
        self.drawn_names.add(_norm(winner.name))

        drawer = _norm(prize.associated_drawer)
        if drawer in (CHEN_QIXIAN, JIN_DUO):
            self.last_two_draw_results.append(_norm(winner.department) == CHENG_RU_GROUP)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner

    def finish_round(self, prize: Prize) -> None:
        """Called after a prize round ends; consumes the Ma Jiaqi fallback check."""
        if _norm(prize.associated_drawer) == MA_JIAQI:
            self.last_two_draw_results = []
