"""Lottery rule engine and draw execution."""

import random

from ..models import CHEN_QIXIAN, JIN_DUO, LI_BIN, MA_JIAQI, Prize, User, is_cheng_ru_group, same_group
from .result_manager import ResultManager


class LotteryManager:
    """Runs lottery rounds while enforcing all eligibility rules."""

    def __init__(self, users):
        self.users: list[User] = list(users)
        self.results = ResultManager()
        # Records, for the last two draws by Chen Qixian / Jin Duo, whether the
        # drawn winner belongs to the Cheng Ru Group.
        self.last_two_draw_results: list[bool] = []
        self._winner_names: set[str] = set()
        self._round_winners: list[User] = []
        self._rng = random.Random()

    def is_winner(self, user: User) -> bool:
        """Return True if the user has already won in any round."""
        return user.name in self._winner_names

    def is_fallback_active(self) -> bool:
        """Cheng Ru Group protection is active when the last two draws had no Cheng Ru member."""
        recent = list(self.last_two_draw_results)[-2:]
        return len(recent) == 2 and not any(recent)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        # Anti-duplication and basic filtering: exclude all previous winners.
        pool = [user for user in self.users if not self.is_winner(user)]

        # Fallback mechanism: Ma Jiaqi's pool is limited to Cheng Ru Group,
        # even when that group is an avoidance group of the prize.
        if prize.associated_drawer == MA_JIAQI and self.is_fallback_active():
            return [user for user in pool if is_cheng_ru_group(user.department)]

        # Special rule for Li Bin: only previous winners are filtered.
        if prize.associated_drawer == LI_BIN:
            return pool

        # Standard avoidance groups rule.
        if prize.avoid_groups:
            pool = [
                user
                for user in pool
                if not any(same_group(user.department, group) for group in prize.avoid_groups)
            ]
        return pool

    def draw_one(self, prize: Prize):
        """Draw a single winner for the prize. Returns None if no candidate is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_names.add(user.name)
        self._round_winners.append(user)
        self.results.add_winner(user, prize)

        # Record each draw by Chen Qixian / Jin Duo for the fallback mechanism.
        if prize.associated_drawer in (CHEN_QIXIAN, JIN_DUO):
            self.last_two_draw_results.append(is_cheng_ru_group(user.department))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return user

    def finish_round(self, prize: Prize) -> list[User]:
        """Close the current round, reset fallback state after Ma Jiaqi, and return the round's winners."""
        winners = self._round_winners
        self._round_winners = []

        if prize.associated_drawer == MA_JIAQI:
            # Protection has been applied for Ma Jiaqi's round; reset the record.
            self.last_two_draw_results = []
        return winners
