"""Lottery rule engine: eligibility filtering, Cheng Ru fallback and draws."""

from __future__ import annotations

import random

from lottery_system.config import CHEN_QIXIAN, CHENG_RU_GROUP, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User, normalize_text


class LotteryManager:
    """Performs individual draws while enforcing all lottery rules.

    Rules:
    - Basic filtering: previous winners and members of the prize's avoidance
      groups are excluded.
    - Special person rule: when the drawer is Li Bin, only previous winners are
      excluded (avoidance groups are ignored).
    - Cheng Ru fallback: last_two_draw_results records, for the two most recent
      rounds drawn by Chen Qixian / Jin Duo, whether the round winners contained
      a Cheng Ru Group member. When both are False, the next round drawn by
      Ma Jiaqi is limited to Cheng Ru Group members (ignoring avoidance groups,
      still excluding previous winners). Ma Jiaqi's round resets the record.
    - Anti-duplication: a person can win at most once across all prizes.
    """

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_keys: set[str] = set()
        self.last_two_draw_results: list[bool] = []

    @staticmethod
    def _drawer_key(prize: Prize) -> str:
        return normalize_text(prize.associated_drawer or "")

    def is_cheng_ru_protection_active(self, prize: Prize) -> bool:
        return (
            self._drawer_key(prize) == normalize_text(MA_JIAQI)
            and self.last_two_draw_results == [False, False]
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [u for u in self._users if normalize_text(u.name) not in self._winner_keys]
        drawer = self._drawer_key(prize)

        if drawer == normalize_text(LI_BIN):
            return available

        if self.is_cheng_ru_protection_active(prize):
            cheng_ru = normalize_text(CHENG_RU_GROUP)
            return [u for u in available if normalize_text(u.department) == cheng_ru]

        avoided = {normalize_text(group) for group in prize.avoid_groups}
        return [u for u in available if normalize_text(u.department) not in avoided]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single eligible winner and record them. Returns None if no candidate exists."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._winner_keys.add(normalize_text(winner.name))
        return winner

    def finish_round(self, prize: Prize, winners: list[User]) -> None:
        """Update fallback state after a round has finished."""
        drawer = self._drawer_key(prize)
        if drawer == normalize_text(MA_JIAQI):
            self.last_two_draw_results = []
        elif drawer in (normalize_text(CHEN_QIXIAN), normalize_text(JIN_DUO)):
            cheng_ru = normalize_text(CHENG_RU_GROUP)
            hit = any(normalize_text(w.department) == cheng_ru for w in winners)
            self.last_two_draw_results = (self.last_two_draw_results + [hit])[-2:]
