"""Lottery rule engine: filtering, special rules, fallback protection and anti-duplication."""

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    User,
)


class LotteryManager:
    """Performs draws while enforcing all lottery rules."""

    def __init__(self, users):
        self._users = list(users)
        self._winner_names = set()
        self._round_winners = []
        # Records, for the last two Chen Qixian / Jin Duo rounds, whether the
        # round produced at least one Cheng Ru group member (True) or not (False).
        self.last_two_draw_results = []

    def start_round(self, prize):
        """Begin tracking a new lottery round."""
        self._round_winners = []

    def is_winner(self, user):
        """Return True if the user has already won a prize."""
        return user.name in self._winner_names

    def _non_winners(self):
        return [user for user in self._users if user.name not in self._winner_names]

    def _cheng_ru_protection_active(self):
        """Protection applies when the last two results both had no Cheng Ru members."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize):
        """Return the primary candidate pool for the prize.

        - Previous winners are always excluded.
        - Li Bin rounds ignore avoidance groups.
        - Ma Jiaqi rounds are limited to Cheng Ru group members when the
          protection mechanism is active (overrides avoidance groups).
        - Otherwise members of the prize's avoidance groups are excluded here
          and are only drawn afterwards through the fallback pool.
        """
        candidates = self._non_winners()

        if prize.associated_drawer == MA_JIAQI and self._cheng_ru_protection_active():
            protected = [user for user in candidates if user.department == CHENG_RU_GROUP]
            if protected:
                return protected

        if prize.associated_drawer == LI_BIN:
            return candidates

        avoid = set(prize.avoid_groups)
        return [user for user in candidates if user.department not in avoid]

    def _get_fallback_pool(self, prize):
        """Return avoidance-group members, drawn only after the primary pool is exhausted."""
        if prize.associated_drawer == LI_BIN:
            return []
        avoid = set(prize.avoid_groups)
        if not avoid:
            return []
        return [user for user in self._non_winners() if user.department in avoid]

    def draw_one(self, prize):
        """Draw a single winner for the prize. Returns None when no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            pool = self._get_fallback_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._winner_names.add(winner.name)
        self._round_winners.append(winner)
        return winner

    def end_round(self, prize):
        """Finish the round, update protection history and return the round's winners."""
        drawer = prize.associated_drawer
        if drawer in (CHEN_QIXIAN, JIN_DUO):
            has_cheng_ru = any(user.department == CHENG_RU_GROUP for user in self._round_winners)
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == MA_JIAQI:
            self.last_two_draw_results = []

        winners = list(self._round_winners)
        self._round_winners = []
        return winners
