"""Lottery rule engine: filtering, special rules, fallback and anti-duplication."""
import random

from lottery_system.models import (
    User,
    Prize,
    CHENG_RU_GROUP,
    LI_BIN,
    MA_JIAQI,
    CHEN_QIXIAN,
    JIN_DUO,
)


class LotteryManager:
    """Draws winners while enforcing all lottery rules.

    Usage per round: begin_round(prize) -> draw_one(prize) repeatedly -> end_round(prize).
    """

    def __init__(self, users):
        self._users: list[User] = list(users)
        self._winners: list[User] = []
        self._winner_names: set[str] = set()
        # Results of the last two Chen Qixian / Jin Duo rounds:
        # True means the round produced at least one Cheng Ru group winner.
        self.last_two_draw_results: list[bool] = []
        self._round_cheng_ru_hit = False

    @property
    def winners(self) -> list[User]:
        return list(self._winners)

    def is_winner(self, user: User) -> bool:
        return user.name in self._winner_names

    def fallback_active(self, prize: Prize) -> bool:
        """Cheng Ru group protection applies to Ma Jiaqi when the two previous
        Chen Qixian / Jin Duo rounds both produced no Cheng Ru group winner."""
        return (
            prize.associated_drawer == MA_JIAQI
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        # Anti-duplication: previous winners are always excluded.
        available = [u for u in self._users if u.name not in self._winner_names]

        # Special rule: Li Bin uses relaxed filtering (group avoidance not applied).
        if prize.associated_drawer == LI_BIN:
            return available

        # Fallback: force the pool to Cheng Ru group members, even if avoided.
        if self.fallback_active(prize):
            protected = [u for u in available if u.department == CHENG_RU_GROUP]
            if protected:
                return protected

        # Basic filtering: exclude members of the prize's avoidance groups.
        avoid = set(prize.avoid_groups or [])
        return [u for u in available if u.department not in avoid]

    def draw_one(self, prize: Prize):
        """Draw a single winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = random.choice(pool)
        self._winners.append(user)
        self._winner_names.add(user.name)
        if user.department == CHENG_RU_GROUP:
            self._round_cheng_ru_hit = True
        return user

    def begin_round(self, prize: Prize) -> None:
        self._round_cheng_ru_hit = False

    def end_round(self, prize: Prize) -> None:
        drawer = prize.associated_drawer
        if drawer in (CHEN_QIXIAN, JIN_DUO):
            self.last_two_draw_results = (
                self.last_two_draw_results + [self._round_cheng_ru_hit]
            )[-2:]
        elif drawer == MA_JIAQI:
            self.last_two_draw_results = []
        self._round_cheng_ru_hit = False
