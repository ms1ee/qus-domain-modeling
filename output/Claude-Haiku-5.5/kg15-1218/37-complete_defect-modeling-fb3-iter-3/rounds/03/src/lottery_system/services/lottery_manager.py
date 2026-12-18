"""Lottery rule engine: eligibility filtering, anti-duplication and fallback protection."""

from __future__ import annotations

import random

from lottery_system.constants import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    normalize,
    same_text,
)
from lottery_system.models import Prize, User


class LotteryManager:
    """Draws winners for prizes while enforcing all lottery rules.

    Rules implemented:
    - Previous winners are always excluded (anti-duplication, any prize type).
    - Lottery person 'Li Bin': only previous winners are filtered; avoidance
      groups are not applied.
    - Fallback (Cheng Ru Group protection): if the last two draws by the
      lottery persons 'Chen Qixian' and 'Jin Duo' produced no Cheng Ru Group
      member, the next draw by 'Ma Jiaqi' is restricted to Cheng Ru Group
      members (even if that group is an avoidance group of the prize).
    - Otherwise, members of the prize's avoidance groups are excluded.
    """

    def __init__(self, users):
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        # Per-draw record (True = that draw contained a Cheng Ru Group member)
        # for the lottery persons Chen Qixian / Jin Duo; only the latest two are kept.
        self.last_two_draw_results: list[bool] = []
        self._won_keys: set[str] = set()
        self._round_winners: list[User] = []

    def is_winner(self, user: User) -> bool:
        return normalize(user.name) in self._won_keys

    def _fallback_active(self, prize: Prize) -> bool:
        """True when Ma Jiaqi's draw must be restricted to Cheng Ru Group."""
        if not prize.associated_drawer or not same_text(prize.associated_drawer, MA_JIAQI):
            return False
        return len(self.last_two_draw_results) >= 2 and not any(self.last_two_draw_results[-2:])

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        pool = [u for u in self.users if not self.is_winner(u)]

        drawer = prize.associated_drawer
        if drawer and same_text(drawer, LI_BIN):
            return pool

        if self._fallback_active(prize):
            return [u for u in pool if same_text(u.department, CHENG_RU_GROUP)]

        avoid = {normalize(g) for g in prize.avoid_groups}
        return [u for u in pool if normalize(u.department) not in avoid]

    def eligible_count(self, prize: Prize) -> int:
        return len(self._get_eligible_pool(prize))

    def describe_rule(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        drawer = prize.associated_drawer
        parts = [f"Lottery person: {drawer or 'none'}", "previous winners excluded"]
        if drawer and same_text(drawer, LI_BIN):
            parts.append("special rule for Li Bin: avoidance groups not applied")
        elif prize.avoid_groups:
            parts.append("avoid groups: " + ", ".join(prize.avoid_groups))
        else:
            parts.append("no avoidance groups")
        if drawer and self._fallback_active(prize):
            parts.append("Cheng Ru Group protection active: only Cheng Ru Group members eligible")
        return "; ".join(parts)

    def begin_round(self, prize: Prize) -> None:
        self._round_winners = []

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible person remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = random.choice(pool)
        self._won_keys.add(normalize(user.name))
        self.winners.append(user)
        self._round_winners.append(user)
        return user

    def end_round(self, prize: Prize) -> list[User]:
        """Finish a round: update fallback records and return the round's winners."""
        winners = list(self._round_winners)
        self._round_winners = []
        drawer = prize.associated_drawer
        if not drawer:
            return winners

        if same_text(drawer, MA_JIAQI):
            if self._fallback_active(prize):
                # The protection is consumed by Ma Jiaqi's round.
                self.last_two_draw_results = []
        elif same_text(drawer, CHEN_QIXIAN) or same_text(drawer, JIN_DUO):
            if winners:
                has_cheng_ru = any(same_text(u.department, CHENG_RU_GROUP) for u in winners)
                self.last_two_draw_results = (self.last_two_draw_results + [has_cheng_ru])[-2:]
        return winners
