"""Lottery rule engine: eligibility filtering, fallback protection and draws."""

import random

from ..models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
)


class LotteryManager:
    """Draws winners while enforcing all lottery rules."""

    def __init__(self, users):
        self.users: list[User] = list(users)
        self.winner_names: set[str] = set()
        # Whether each of the most recent draws by Chen Qixian / Jin Duo contained
        # a Cheng Ru Group member. Keeps at most the last two results.
        self.last_two_draw_results: list[bool] = []

    def is_winner(self, user: User) -> bool:
        return user.name in self.winner_names

    def is_fallback_active(self) -> bool:
        """True when the last two results contain no Cheng Ru Group member."""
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

        # Fallback (Cheng Ru Group protection) for Ma Jiaqi's prize pool.
        if drawer == MA_JIAQI and self.is_fallback_active():
            cheng_ru = [u for u in available if u.department == CHENG_RU_GROUP]
            if cheng_ru:
                return cheng_ru

        # Avoidance groups: their members are drawn only after all other members.
        avoid = set(prize.avoid_groups)
        primary = [u for u in available if u.department not in avoid]
        if primary:
            return primary
        return [u for u in available if u.department in avoid]

    def _record_result(self, prize: Prize, winner: User) -> None:
        drawer = prize.associated_drawer
        is_cheng_ru = winner.department == CHENG_RU_GROUP
        if drawer in (CHEN_QIXIAN, JIN_DUO):
            self.last_two_draw_results = (self.last_two_draw_results + [is_cheng_ru])[-2:]
        elif drawer == MA_JIAQI:
            # Ma Jiaqi's draw closes the protection cycle.
            self.last_two_draw_results = []

    def draw(self, prize: Prize):
        """Draw one winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self.winner_names.add(winner.name)
        self._record_result(prize, winner)
        return winner
