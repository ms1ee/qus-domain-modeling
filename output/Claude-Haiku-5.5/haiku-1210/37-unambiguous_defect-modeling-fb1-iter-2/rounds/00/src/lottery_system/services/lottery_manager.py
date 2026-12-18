"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    is_cheng_ru_member,
    normalize,
    same_text,
)


class LotteryManager:
    """Runs lottery draws while enforcing all lottery rules."""

    def __init__(self, users):
        self._users = list(users)
        self._drawn_keys = set()
        self._round_winners = []
        # Each entry: whether the round of a lottery person (Chen Qixian / Jin Duo)
        # contained at least one Cheng Ru group member. Keeps the latest two.
        self.last_two_draw_results: list[bool] = []

    def _available_users(self):
        return [u for u in self._users if normalize(u.name) not in self._drawn_keys]

    def cheng_ru_protection_active(self, prize: Prize) -> bool:
        """True if the Cheng Ru fallback forces this prize's pool to Cheng Ru members."""
        return (
            prize.associated_drawer is not None
            and same_text(prize.associated_drawer, MA_JIAQI)
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may still win the given prize."""
        available = self._available_users()
        drawer = prize.associated_drawer

        # Fallback (Cheng Ru group protection) overrides avoidance groups.
        if self.cheng_ru_protection_active(prize):
            return [u for u in available if is_cheng_ru_member(u)]

        # Special rule: Li Bin relaxes the avoidance-group filtering.
        if drawer is not None and same_text(drawer, LI_BIN):
            return available

        avoid = {normalize(g) for g in prize.avoid_groups}
        return [u for u in available if normalize(u.department) not in avoid]

    def draw_one(self, prize: Prize):
        """Draw one winner for the prize. Returns the User, or None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._drawn_keys.add(normalize(winner.name))
        self._round_winners.append(winner)
        return winner

    def finish_round(self, prize: Prize):
        """Close the current round and record the lottery person's result."""
        drawer = prize.associated_drawer
        if drawer is not None and (same_text(drawer, CHEN_QIXIAN) or same_text(drawer, JIN_DUO)):
            result = any(is_cheng_ru_member(u) for u in self._round_winners)
            self.last_two_draw_results.append(result)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        self._round_winners = []
