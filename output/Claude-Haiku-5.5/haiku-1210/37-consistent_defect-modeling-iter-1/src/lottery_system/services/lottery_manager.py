"""Lottery rule engine: candidate filtering, special rules and drawing."""

from __future__ import annotations

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
)
from lottery_system.services.result_manager import ResultManager, Winner

# Lottery persons whose round results feed the Cheng Ru group protection rule.
_PROTECTION_TRIGGER_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
# Lottery person whose prize pool is forced to Cheng Ru group members.
_PROTECTED_DRAWER = MA_JIAQI


class LotteryManager:
    """Runs draws for prizes while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        # Per-round flags (for the two most recent draws by Chen Qixian / Jin Duo):
        # True if that round produced at least one Cheng Ru Group winner.
        self.last_two_draw_results: list[bool] = []

    # ----- candidate helpers ---------------------------------------------
    def _available_users(self) -> list[User]:
        winner_names = {w.user.name for w in self.result_manager.winners}
        return [u for u in self.users if u.name not in winner_names]

    def _cheng_ru_candidates(self) -> list[User]:
        return [u for u in self._available_users() if u.department == CHENG_RU_GROUP]

    def is_fallback_active(self, drawer: str | None) -> bool:
        """True if the Cheng Ru group protection forces this drawer's pool."""
        return (
            drawer == _PROTECTED_DRAWER
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Primary candidate pool for a prize.

        - Previous winners are always excluded.
        - Li Bin's prizes do not apply avoidance groups.
        - Protection rule: Ma Jiaqi's pool is limited to Cheng Ru Group members.
        - Otherwise members of the prize's avoidance groups are excluded here
          and are only drawn after all other members (see _get_deferred_pool).
        """
        available = self._available_users()
        drawer = prize.associated_drawer
        if drawer == LI_BIN:
            return available
        if self.is_fallback_active(drawer):
            protected = self._cheng_ru_candidates()
            if protected:
                return protected
        return [u for u in available if u.department not in prize.avoid_groups]

    def _get_deferred_pool(self, prize: Prize) -> list[User]:
        """Avoidance-group members, drawn only after the eligible pool is empty."""
        available = self._available_users()
        drawer = prize.associated_drawer
        if drawer == LI_BIN:
            return []
        if self.is_fallback_active(drawer) and self._cheng_ru_candidates():
            return []
        return [u for u in available if u.department in prize.avoid_groups]

    # ----- drawing -------------------------------------------------------
    def draw_one(self, prize: Prize) -> Winner | None:
        """Draw one winner for the prize. Returns None if nobody is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            pool = self._get_deferred_pool(prize)
        if not pool:
            return None
        user = random.choice(pool)
        return self.result_manager.add_winner(user, prize)

    def record_round_result(self, prize: Prize, winners: list[Winner]) -> None:
        """Update the Cheng Ru protection history after a round finishes."""
        if prize.associated_drawer not in _PROTECTION_TRIGGER_DRAWERS:
            return
        has_cheng_ru = any(w.user.department == CHENG_RU_GROUP for w in winners)
        self.last_two_draw_results.append(has_cheng_ru)
        self.last_two_draw_results = self.last_two_draw_results[-2:]
