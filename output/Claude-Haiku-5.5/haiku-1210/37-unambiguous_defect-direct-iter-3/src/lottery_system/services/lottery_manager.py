"""Lottery rule engine: eligibility filtering and winner drawing."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User, normalize_text

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


class LotteryManager:
    """Runs draws for prizes while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_keys: set[str] = set()
        # Results (True = winner belongs to Cheng Ru group) of the most recent
        # draws made by Chen Qixian or Jin Duo, keeping at most two entries.
        self.last_two_draw_results: list[bool] = []

    def _is_winner(self, user: User) -> bool:
        return normalize_text(user.name) in self._winner_keys

    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return normalize_text(user.department) == normalize_text(CHENG_RU_GROUP)

    def _cheng_ru_protection_active(self) -> bool:
        """Protection applies when the last two draws by Chen/Jin had no Cheng Ru winner."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        drawer = normalize_text(prize.associated_drawer)
        available = [user for user in self._users if not self._is_winner(user)]

        if drawer == normalize_text(LI_BIN):
            # Relaxed rules: group avoidance is not applied; previous winners stay excluded.
            pool = available
        else:
            avoided = {normalize_text(group) for group in prize.avoid_groups}
            pool = [user for user in available if normalize_text(user.department) not in avoided]

        if drawer == normalize_text(MA_JIAQI) and self._cheng_ru_protection_active():
            # Fallback protection: force the pool to Cheng Ru members, even if that
            # group is an avoidance group of this prize. If no Cheng Ru member is
            # left, the normal pool is used so the round can still proceed.
            protected = [user for user in available if self._is_cheng_ru(user)]
            if protected:
                return protected

        return pool

    def draw(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible candidate exists."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = random.choice(pool)
        drawer = normalize_text(prize.associated_drawer)

        if drawer == normalize_text(MA_JIAQI):
            # The protection (if any) has been consumed by this draw.
            self.last_two_draw_results.clear()
        elif drawer in (normalize_text(CHEN_QIXIAN), normalize_text(JIN_DUO)):
            self.last_two_draw_results.append(self._is_cheng_ru(winner))
            self.last_two_draw_results = self.last_two_draw_results[-2:]

        self._winner_keys.add(normalize_text(winner.name))
        return winner
