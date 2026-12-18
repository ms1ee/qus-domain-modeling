"""Lottery rule engine: eligibility filtering, fallback protection and draws."""

import random
import re

from ..models import (
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
)


def is_cheng_ru_group(department) -> bool:
    """Case-insensitive, whitespace-insensitive match for the 'Cheng Ru group'."""
    key = re.sub(r"\s+", "", str(department or "")).lower()
    return key.startswith("chengru")


class LotteryManager:
    """Draws winners while enforcing all lottery rules."""

    def __init__(self, users):
        self.users: list[User] = list(users)
        self.winner_names: set[str] = set()
        # Whether each of the most recent draws by Chen Qixian / Jin Duo contained
        # a Cheng Ru group member. Keeps at most the last two results.
        self.last_two_draw_results: list[bool] = []

    def is_winner(self, user: User) -> bool:
        return user.name in self.winner_names

    def is_fallback_active(self) -> bool:
        """True when the last two results of Chen Qixian / Jin Duo contain no Cheng Ru group member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _available_users(self) -> list[User]:
        return [u for u in self.users if u.name not in self.winner_names]

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users that may be drawn for the prize right now."""
        available = self._available_users()
        drawer = prize.associated_drawer

        # Special rule: Li Bin only filters previous winners.
        if drawer == LI_BIN:
            return available

        # Fallback (Cheng Ru group protection) for Ma Jiaqi's prize pool.
        # Applies even when the Cheng Ru group is an avoidance group of the prize.
        if drawer == MA_JIAQI and self.is_fallback_active():
            cheng_ru = [u for u in available if is_cheng_ru_group(u.department)]
            if cheng_ru:
                return cheng_ru

        # Avoidance groups: their members are drawn only after all other members.
        avoid = set(prize.avoid_groups)
        primary = [u for u in available if u.department not in avoid]
        if primary:
            return primary
        return [u for u in available if u.department in avoid]

    def _record_result(self, prize: Prize, winner: User) -> None:
        """Track whether the latest Chen Qixian / Jin Duo draws included Cheng Ru group members."""
        if prize.associated_drawer in (CHEN_QIXIAN, JIN_DUO):
            is_cheng = is_cheng_ru_group(winner.department)
            self.last_two_draw_results = (self.last_two_draw_results + [is_cheng])[-2:]

    def draw(self, prize: Prize):
        """Draw one winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self.winner_names.add(winner.name)
        self._record_result(prize, winner)
        return winner
