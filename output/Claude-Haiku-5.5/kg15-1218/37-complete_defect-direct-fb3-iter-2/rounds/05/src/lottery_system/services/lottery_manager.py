"""Lottery rule engine and draw execution."""
from __future__ import annotations

import random

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
PROTECTED_PREDECESSORS = (CHEN_QIXIAN, JIN_DUO)


def _norm(text: str | None) -> str:
    """Normalize names for comparison (case-insensitive, trimmed, single spaces)."""
    return " ".join((text or "").split()).casefold()


_CHENG_RU_KEY = _norm(CHENG_RU_GROUP)
_LI_BIN_KEY = _norm(LI_BIN)
_MA_JIAQI_KEY = _norm(MA_JIAQI)
_PROTECTED_KEYS = {_norm(name) for name in PROTECTED_PREDECESSORS}


def _is_cheng_ru(user: User) -> bool:
    return _norm(user.department) == _CHENG_RU_KEY


class LotteryManager:
    """Executes draws while applying the lottery rules.

    Rules:
      1. Previous winners are always excluded (anti-duplication).
      2. Lottery person "Li Bin": only previous winners are filtered;
         prize avoidance groups are NOT applied.
      3. Cheng Ru Group protection: if neither of the two most recent rounds
         run by Chen Qixian / Jin Duo produced a Cheng Ru Group member, the next
         draw by Ma Jiaqi is limited to Cheng Ru Group members (overriding the
         prize's avoidance groups). If no such member is left, the normal rules apply.
      4. Otherwise, members of the prize's avoidance groups are excluded.
    """

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self._users = list(users)
        self._rng = rng or random.Random()
        self._winner_names: set[str] = set()
        # One entry per round run by Chen Qixian / Jin Duo (True = the round
        # produced at least one Cheng Ru Group member). Keeps the last two rounds.
        self.last_two_draw_results: list[bool] = []
        # Prize object of the protected-drawer round currently being recorded.
        self._open_round_prize: Prize | None = None

    def is_winner(self, user: User) -> bool:
        return user.name in self._winner_names

    def eligible_count(self, prize: Prize) -> int:
        return len(self._get_eligible_pool(prize))

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no candidate is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_names.add(winner.name)
        if _norm(prize.associated_drawer) in _PROTECTED_KEYS:
            self._record_round_result(prize, _is_cheng_ru(winner))
        else:
            self._open_round_prize = None
        return winner

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        base = [u for u in self._users if u.name not in self._winner_names]
        drawer = _norm(prize.associated_drawer)

        if drawer == _LI_BIN_KEY:
            return base

        if drawer == _MA_JIAQI_KEY and self._cheng_ru_protection_active():
            protected = [u for u in base if _is_cheng_ru(u)]
            if protected:
                return protected

        avoided = {_norm(g) for g in prize.avoid_groups}
        return [u for u in base if _norm(u.department) not in avoided]

    def _cheng_ru_protection_active(self) -> bool:
        if len(self.last_two_draw_results) < 2:
            return False
        last_two = self.last_two_draw_results[-2:]
        return not any(last_two)

    def _record_round_result(self, prize: Prize, has_cheng_ru_member: bool) -> None:
        """Record per-round results: all draws within one round share one entry."""
        if self._open_round_prize is prize and self.last_two_draw_results:
            self.last_two_draw_results[-1] = self.last_two_draw_results[-1] or has_cheng_ru_member
        else:
            self.last_two_draw_results.append(has_cheng_ru_member)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        self._open_round_prize = prize
