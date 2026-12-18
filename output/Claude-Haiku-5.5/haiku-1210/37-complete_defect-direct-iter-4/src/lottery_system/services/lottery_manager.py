"""Lottery execution and the lottery rule engine."""

import random

from lottery_system.constants import (
    CHENG_RU_GROUP,
    FALLBACK_TRIGGER_DRAWERS,
    LI_BIN,
    MA_JIAQI,
)
from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager


class LotteryManager:
    """Runs lottery rounds and applies the eligibility rules."""

    def __init__(self, users):
        self.users = list(users)
        self.result_manager = ResultManager()
        # Each entry: whether a round by Chen Qixian / Jin Duo produced a Cheng Ru Group winner.
        self.last_two_draw_results: list[bool] = []
        self._winner_names: set[str] = set()
        self._rng = random.Random()

    def has_won(self, user):
        """Return True if the user already won a prize."""
        return user.name in self._winner_names

    def _is_fallback_active(self, prize):
        """Fallback applies to Ma Jiaqi when the two previous tracked rounds had no Cheng Ru members."""
        return (
            prize.associated_drawer == MA_JIAQI
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize):
        """Return the users who may win the given prize right now."""
        # Basic filtering: previous winners are always excluded.
        candidates = [user for user in self.users if user.name not in self._winner_names]

        # Special rule: Li Bin only filters previous winners.
        if prize.associated_drawer == LI_BIN:
            return candidates

        # Fallback (Cheng Ru Group protection): forced pool overrides avoidance groups.
        if self._is_fallback_active(prize):
            forced = [user for user in candidates if user.department == CHENG_RU_GROUP]
            if forced:
                return forced

        # Normal rule: exclude avoidance groups.
        return [user for user in candidates if user.department not in prize.avoid_groups]

    def draw_winner(self, prize):
        """Draw one winner for the prize. Returns the User, or None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_names.add(user.name)
        self.result_manager.add_winner(user, prize)
        return user

    def run_round(self, prize, before_draw=None, on_winner=None):
        """Run one lottery round for the prize.

        before_draw(index, prize) -> bool: called before each draw; return False to terminate the round.
        on_winner(user, index, prize): called after each winner is drawn.
        Returns the list of winners of this round in winning order.
        """
        winners = []
        for index in range(1, prize.quantity + 1):
            if before_draw is not None and not before_draw(index, prize):
                break
            user = self.draw_winner(prize)
            if user is None:
                break
            winners.append(user)
            if on_winner is not None:
                on_winner(user, index, prize)
        self._finish_round(prize, winners)
        return winners

    def _finish_round(self, prize, winners):
        """Record fallback-tracking results for rounds by the trigger lottery persons."""
        if not winners:
            return
        if prize.associated_drawer in FALLBACK_TRIGGER_DRAWERS:
            contains_cheng_ru = any(user.department == CHENG_RU_GROUP for user in winners)
            self.last_two_draw_results.append(contains_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
