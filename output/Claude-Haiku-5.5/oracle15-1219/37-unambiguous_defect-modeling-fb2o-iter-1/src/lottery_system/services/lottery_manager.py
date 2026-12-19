"""Lottery rule engine: eligibility filtering and fallback protection."""

from __future__ import annotations

import random

from lottery_system.config import CHEN_QIXIAN, CHENG_RU_GROUP, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User, normalize, same_name


class LotteryManager:
    """Draws winners while enforcing all lottery rules."""

    FALLBACK_TRIGGER_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
    FALLBACK_TARGET_DRAWER = MA_JIAQI

    def __init__(self, users: list[User]) -> None:
        self._users = list(users)
        self._winner_keys: set[str] = set()
        # Records, for the two most recent Chen Qixian / Jin Duo rounds,
        # whether any winner belonged to the Cheng Ru group.
        self.last_two_draw_results: list[bool] = []

    def fallback_active(self) -> bool:
        """True if the last two trigger rounds both produced no Cheng Ru group winners."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        # Anti-duplication: nobody may win twice, regardless of prize type.
        available = [u for u in self._users if normalize(u.name) not in self._winner_keys]

        drawer = prize.associated_drawer
        # Special rule: relaxed filtering for Li Bin (avoidance groups not applied).
        if drawer and same_name(drawer, LI_BIN):
            return available

        # Fallback: Cheng Ru group protection overrides avoidance groups.
        if drawer and same_name(drawer, self.FALLBACK_TARGET_DRAWER) and self.fallback_active():
            protected = [u for u in available if same_name(u.department, CHENG_RU_GROUP)]
            if protected:
                return protected

        avoid = {normalize(group) for group in prize.avoid_groups}
        return [u for u in available if normalize(u.department) not in avoid]

    def draw_one(self, prize: Prize) -> User | None:
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._winner_keys.add(normalize(winner.name))
        return winner

    def finish_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Update fallback state once a round is complete."""
        drawer = prize.associated_drawer
        if drawer and any(same_name(drawer, name) for name in self.FALLBACK_TRIGGER_DRAWERS):
            hit = any(same_name(u.department, CHENG_RU_GROUP) for u in round_winners)
            self.last_two_draw_results.append(hit)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
