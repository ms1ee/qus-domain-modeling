"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""

from __future__ import annotations

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    is_cheng_ru_member,
    normalize_text,
)


class LotteryManager:
    """Runs lottery draws while enforcing all rule-engine constraints."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self._winner_keys: set[str] = set()
        # Results of the most recent draws by Chen Qixian / Jin Duo:
        # True means that round contained at least one Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []
        self._round_has_cheng_ru = False

    @staticmethod
    def _key(user: User) -> str:
        return normalize_text(user.name)

    def is_winner(self, user: User) -> bool:
        """Return True if the user has already won a prize."""
        return self._key(user) in self._winner_keys

    def mark_winner(self, user: User) -> None:
        """Record a user as a winner so they cannot win again."""
        self._winner_keys.add(self._key(user))

    def begin_round(self, prize: Prize) -> None:
        """Prepare per-round tracking before a round starts."""
        self._round_has_cheng_ru = False

    def end_round(self, prize: Prize) -> None:
        """Finalize a round and update Cheng Ru group protection history."""
        drawer = normalize_text(prize.associated_drawer)
        if drawer in (normalize_text(CHEN_QIXIAN), normalize_text(JIN_DUO)):
            self.last_two_draw_results.append(self._round_has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        self._round_has_cheng_ru = False

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if nobody is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self.mark_winner(winner)
        if is_cheng_ru_member(winner):
            self._round_has_cheng_ru = True
        return winner

    def _cheng_ru_protection_active(self) -> bool:
        """True if the last two Chen/Jin draws both had no Cheng Ru group members."""
        return len(self.last_two_draw_results) >= 2 and not any(self.last_two_draw_results[-2:])

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Compute the eligible candidates for the next draw of the given prize."""
        available = [user for user in self.users if not self.is_winner(user)]
        drawer = normalize_text(prize.associated_drawer)

        # Fallback: Cheng Ru group protection for Ma Jiaqi's prize pool.
        if drawer == normalize_text(MA_JIAQI) and self._cheng_ru_protection_active():
            protected = [user for user in available if is_cheng_ru_member(user)]
            if protected:
                return protected

        # Special rule: Li Bin only filters previous winners.
        if drawer == normalize_text(LI_BIN):
            return available

        # Avoidance groups: excluded while other members remain; drawn last otherwise.
        avoid = {normalize_text(group) for group in prize.avoid_groups}
        preferred = [user for user in available if normalize_text(user.department) not in avoid]
        if preferred:
            return preferred
        return available
