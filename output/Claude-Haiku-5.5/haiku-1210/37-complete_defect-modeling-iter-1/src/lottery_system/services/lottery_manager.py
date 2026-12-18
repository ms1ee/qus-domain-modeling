"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
MA_JIAQI = "Ma Jiaqi"
FALLBACK_TRIGGER_DRAWERS: tuple[str, ...] = ("Chen Qixian", "Jin Duo")
LOTTERY_PERSONS: list[str] = ["Chen Qixian", "Jin Duo", "Ma Jiaqi", "Li Bin"]


def _norm(text: str | None) -> str:
    return (text or "").strip().casefold()


class LotteryManager:
    """Executes lottery rounds for a fixed list of participants."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        # Per-round Cheng Ru result for the last two rounds drawn by
        # Chen Qixian / Jin Duo (True = round produced a Cheng Ru member).
        self.last_two_draw_results: list[bool] = []
        self._winner_keys: set[str] = set()
        self._round_has_cheng_ru: bool = False
        self._round_drawer: str | None = None
        self._rng = random.Random()

    # ----- helpers -------------------------------------------------------
    @staticmethod
    def _name_key(user: User) -> str:
        return user.name.casefold()

    @staticmethod
    def is_cheng_ru_member(user: User) -> bool:
        return _norm(user.department) == _norm(CHENG_RU_GROUP)

    def is_fallback_active(self) -> bool:
        """Fallback triggers when the last two Chen/Jin rounds had no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _available_users(self) -> list[User]:
        return [u for u in self.users if self._name_key(u) not in self._winner_keys]

    def is_winner(self, user: User) -> bool:
        return self._name_key(user) in self._winner_keys

    # ----- rule engine ---------------------------------------------------
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = self._available_users()
        drawer = _norm(prize.associated_drawer)

        # Special rule: Li Bin only filters previous winners.
        if drawer == _norm(LI_BIN):
            return available

        # Fallback (Cheng Ru group protection) for Ma Jiaqi.
        if drawer == _norm(MA_JIAQI) and self.is_fallback_active():
            return [u for u in available if self.is_cheng_ru_member(u)]

        # Default: exclude previous winners and avoidance groups.
        avoid = {_norm(group) for group in prize.avoid_groups}
        return [u for u in available if _norm(u.department) not in avoid]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the eligible pool of a prize."""
        return self._get_eligible_pool(prize)

    # ----- drawing -------------------------------------------------------
    def start_round(self, prize: Prize) -> None:
        self._round_has_cheng_ru = False
        self._round_drawer = _norm(prize.associated_drawer)

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no eligible person."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self.winners.append(winner)
        self._winner_keys.add(self._name_key(winner))
        if self.is_cheng_ru_member(winner):
            self._round_has_cheng_ru = True
        return winner

    def end_round(self, prize: Prize) -> None:
        drawer = _norm(prize.associated_drawer)
        if drawer in {_norm(name) for name in FALLBACK_TRIGGER_DRAWERS}:
            self.last_two_draw_results.append(self._round_has_cheng_ru)
            del self.last_two_draw_results[:-2]
        self._round_has_cheng_ru = False
        self._round_drawer = None

    def draw_round(self, prize: Prize) -> list[User]:
        """Convenience: run a full round non-interactively."""
        self.start_round(prize)
        results: list[User] = []
        for _ in range(prize.quantity):
            winner = self.draw_one(prize)
            if winner is None:
                break
            results.append(winner)
        self.end_round(prize)
        return results
