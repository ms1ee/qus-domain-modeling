"""Lottery rule engine: filtering, avoidance, special rules and fallback."""
from __future__ import annotations

import random

from lottery_system.models import (
    CHENG_RU_GROUP,
    LI_BIN,
    MA_JIAQI,
    PROTECTION_TRIGGER_DRAWERS,
    Prize,
    User,
)


class LotteryManager:
    """Draws winners while enforcing all lottery rules."""

    def __init__(self, users):
        self._users: list[User] = list(users)
        self.winners: list[User] = []
        self._winner_names: set[str] = set()
        # Whether the last two rounds of Chen Qixian / Jin Duo contained a
        # Cheng Ru group member. Holds at most two entries.
        self.last_two_draw_results: list[bool] = []
        self._current_round_hit_protected = False

    def is_winner(self, user: User) -> bool:
        return user.name in self._winner_names

    def _available_users(self) -> list[User]:
        """Users who have not won any prize yet."""
        return [user for user in self._users if user.name not in self._winner_names]

    def _is_protection_active(self, prize: Prize) -> bool:
        """Fallback applies to Ma Jiaqi when the two previous trigger rounds
        both produced no Cheng Ru group member."""
        return (
            prize.associated_drawer == MA_JIAQI
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _split_pool(self, prize: Prize) -> tuple[list[User], list[User]]:
        """Return (primary candidates, avoidance-group candidates).

        Primary candidates are drawn first; avoidance-group members are only
        drawn once no primary candidate remains.
        """
        available = self._available_users()

        # Special rule: Li Bin only has previous winners filtered out.
        if prize.associated_drawer == LI_BIN:
            return available, []

        # Fallback: Ma Jiaqi is restricted to Cheng Ru group members, even if
        # that group is an avoidance group of the prize.
        if self._is_protection_active(prize):
            protected = [user for user in available if user.department == CHENG_RU_GROUP]
            if protected:
                return protected, []

        avoid = set(prize.avoid_groups)
        primary = [user for user in available if user.department not in avoid]
        secondary = [user for user in available if user.department in avoid]
        return primary, secondary

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """All currently eligible users, ordered by draw priority."""
        primary, secondary = self._split_pool(prize)
        return primary + secondary

    def draw_winner(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if nobody is eligible."""
        primary, secondary = self._split_pool(prize)
        candidates = primary or secondary
        if not candidates:
            return None
        winner = random.choice(candidates)
        self.winners.append(winner)
        self._winner_names.add(winner.name)
        if winner.department == CHENG_RU_GROUP:
            self._current_round_hit_protected = True
        return winner

    def end_round(self, prize: Prize) -> None:
        """Finalize a round and update the fallback state."""
        if prize.associated_drawer in PROTECTION_TRIGGER_DRAWERS:
            self.last_two_draw_results = (
                self.last_two_draw_results + [self._current_round_hit_protected]
            )[-2:]
        elif prize.associated_drawer == MA_JIAQI:
            # The protection check has been consumed by this round.
            self.last_two_draw_results = []
        self._current_round_hit_protected = False
