"""Lottery rule engine and round control."""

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
from lottery_system.services.result_manager import ResultManager, Winner


def _norm(text: str) -> str:
    return text.strip().casefold()


class LotteryManager:
    """Runs lottery rounds while applying the eligibility rules."""

    def __init__(self, users: list[User]) -> None:
        self.users = list(users)
        self.result_manager = ResultManager()
        # Round outcomes (True = a Cheng Ru group member was drawn) for the
        # most recent lottery persons Chen Qixian / Jin Duo.
        self.last_two_draw_results: list[bool] = []
        self._round_prize: Prize | None = None
        self._round_drawn = 0
        self._round_has_cheng_ru = False

    @staticmethod
    def is_cheng_ru_member(user: User) -> bool:
        """Whether the user belongs to the Cheng Ru group."""
        return _norm(user.department) == _norm(CHENG_RU_GROUP)

    def _winner_names(self) -> set[str]:
        return {w.user.name for w in self.result_manager.get_all_winners()}

    def is_cheng_ru_protection_active(self) -> bool:
        """True when the last two draws (Chen Qixian, Jin Duo) had no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Compute the candidate pool for a prize under all rules."""
        winners = self._winner_names()
        # Anti-duplication: previous winners are always excluded.
        candidates = [user for user in self.users if user.name not in winners]

        # Special rule: Li Bin only filters previous winners.
        if prize.associated_drawer == LI_BIN:
            return candidates

        # Fallback: Cheng Ru group protection overrides avoidance groups.
        if prize.associated_drawer == MA_JIAQI and self.is_cheng_ru_protection_active():
            return [user for user in candidates if self.is_cheng_ru_member(user)]

        avoid = {_norm(group) for group in prize.avoid_groups if group.strip()}
        return [user for user in candidates if _norm(user.department) not in avoid]

    def start_round(self, prize: Prize) -> None:
        """Begin a lottery round for the given prize."""
        if self._round_prize is not None:
            raise RuntimeError("A lottery round is already in progress")
        self._round_prize = prize
        self._round_drawn = 0
        self._round_has_cheng_ru = False

    def available_count(self) -> int:
        """Number of eligible candidates for the current round."""
        if self._round_prize is None:
            return 0
        return len(self._get_eligible_pool(self._round_prize))

    def draw_next(self) -> Winner | None:
        """Draw one winner for the current round, or None if no draw is possible."""
        prize = self._round_prize
        if prize is None:
            raise RuntimeError("No lottery round is in progress")
        if self._round_drawn >= prize.quantity:
            return None
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = random.choice(pool)
        winner = self.result_manager.add_winner(user, prize)
        self._round_drawn += 1
        if self.is_cheng_ru_member(user):
            self._round_has_cheng_ru = True
        return winner

    def finish_round(self) -> None:
        """End the current round (completed or terminated) and update fallback state."""
        prize = self._round_prize
        if prize is None:
            return
        drawer = prize.associated_drawer
        if drawer in (CHEN_QIXIAN, JIN_DUO):
            self.last_two_draw_results.append(self._round_has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == MA_JIAQI:
            self.last_two_draw_results = []
        self._round_prize = None
        self._round_drawn = 0
        self._round_has_cheng_ru = False
