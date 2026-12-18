"""Lottery rule engine: eligibility filtering, drawing and fallback protection."""

from __future__ import annotations

import random

from lottery_system.defaults import CHEN_QIXIAN, CHENG_RU_GROUP, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager, Winner
from lottery_system.utils import normalize, same_name


class LotteryManager:
    """Runs lottery rounds for a fixed list of users."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        # Results of the most recent draws by Chen Qixian / Jin Duo:
        # True if that round contained at least one Cheng Ru Group member.
        self.last_two_draw_results: list[bool] = []

    # ----------------------------------------------------------- rule helpers
    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return normalize(user.department) == normalize(CHENG_RU_GROUP)

    def _fallback_active(self) -> bool:
        """Cheng Ru protection is triggered when the last two results both lack Cheng Ru members."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        winner_names = self.result_manager.get_winner_names()
        candidates = [u for u in self.users if normalize(u.name) not in winner_names]

        drawer = prize.associated_drawer

        # Fallback: Ma Jiaqi's pool is forced to Cheng Ru Group members, ignoring avoidance groups.
        if same_name(drawer, MA_JIAQI) and self._fallback_active():
            forced = [u for u in candidates if self._is_cheng_ru(u)]
            if forced:
                return forced

        # Special rule: Li Bin only filters previous winners.
        if same_name(drawer, LI_BIN):
            return candidates

        avoid = {normalize(group) for group in prize.avoid_groups}
        return [u for u in candidates if normalize(u.department) not in avoid]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the current eligible pool of a prize."""
        return self._get_eligible_pool(prize)

    # ---------------------------------------------------------------- drawing
    def draw_one(self, prize: Prize, rng: random.Random | None = None) -> Winner | None:
        """Draw a single winner for the prize. Returns None if nobody is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        chooser = rng if rng is not None else random
        user = chooser.choice(pool)
        return self.result_manager.add_winner(user, prize)

    def record_round(self, prize: Prize, winners: list[Winner]) -> None:
        """Update the fallback history after a finished round."""
        drawer = prize.associated_drawer
        if same_name(drawer, CHEN_QIXIAN) or same_name(drawer, JIN_DUO):
            has_cheng_ru = any(self._is_cheng_ru(w.user) for w in winners)
            self.last_two_draw_results.append(has_cheng_ru)
            del self.last_two_draw_results[:-2]
        elif same_name(drawer, MA_JIAQI):
            # The protection cycle restarts after Ma Jiaqi's draw.
            self.last_two_draw_results.clear()
