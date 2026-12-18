"""Lottery rule engine: eligibility filtering and draws."""

from __future__ import annotations

import random

from lottery_system import data
from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager, Winner


def _norm(value: str | None) -> str:
    return (value or "").strip().casefold()


class LotteryManager:
    """Applies lottery rules and performs draws."""

    def __init__(self, users, result_manager: ResultManager | None = None, rng=None) -> None:
        self.users: list[User] = list(users)
        self.result_manager = result_manager if result_manager is not None else ResultManager()
        self._rng = rng if rng is not None else random.Random()
        # Results (True = a Cheng Ru group member won) of the last two rounds
        # run by Chen Qixian / Jin Duo.
        self.last_two_draw_results: list[bool] = []
        self._round_winners: list[Winner] = []

    # ----- rule helpers -------------------------------------------------
    @staticmethod
    def is_cheng_ru_member(user: User) -> bool:
        return _norm(user.department) == _norm(data.CHENG_RU_GROUP)

    @staticmethod
    def is_li_bin(prize: Prize) -> bool:
        return _norm(prize.associated_drawer) == _norm(data.LI_BIN)

    @staticmethod
    def is_fallback_target(prize: Prize) -> bool:
        return _norm(prize.associated_drawer) == _norm(data.FALLBACK_TARGET)

    def is_fallback_active(self) -> bool:
        """True when the last two fallback-drawer rounds had no Cheng Ru winners."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    # ----- eligibility ----------------------------------------------------
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        winners = self.result_manager.winner_names()
        # Anti-duplication: previous winners are always excluded.
        available = [u for u in self.users if u.name not in winners]

        # Special rule: Li Bin only filters previous winners.
        if self.is_li_bin(prize):
            return available

        # Fallback (Cheng Ru group protection): overrides avoidance groups.
        if self.is_fallback_target(prize) and self.is_fallback_active():
            return [u for u in available if self.is_cheng_ru_member(u)]

        # Basic rule: exclude members of the prize's avoidance groups.
        avoid = {_norm(g) for g in prize.avoid_groups}
        return [u for u in available if _norm(u.department) not in avoid]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the eligible pool of a prize."""
        return self._get_eligible_pool(prize)

    # ----- draws ----------------------------------------------------------
    def start_round(self) -> None:
        self._round_winners = []

    def draw_next(self, prize: Prize) -> Winner | None:
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        winner = self.result_manager.add_winner(user, prize)
        self._round_winners.append(winner)
        return winner

    def finish_round(self, prize: Prize) -> list[Winner]:
        winners = list(self._round_winners)
        drawer = _norm(prize.associated_drawer)
        if drawer and drawer in {_norm(d) for d in data.FALLBACK_DRAWERS}:
            hit = any(self.is_cheng_ru_member(w.user) for w in winners)
            self.last_two_draw_results.append(hit)
            del self.last_two_draw_results[:-2]
        self._round_winners = []
        return winners
