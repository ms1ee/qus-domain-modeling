"""Lottery rule engine: eligibility filtering, avoidance groups, special rules, fallback."""
from __future__ import annotations

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    is_cheng_ru_group,
    normalize_group_name,
)


class LotteryManager:
    """Draws winners for prizes while enforcing all lottery rules.

    Rules:
    - Previous winners are never drawn again (anti-duplication, all prizes).
    - Members of a prize's avoidance groups are drawn only after other members.
    - Lottery person 'Li Bin' only filters previous winners (no avoidance rules).
    - Fallback: if the last two draws by Chen Qixian / Jin Duo contained no
      Cheng Ru group member, draws by Ma Jiaqi are limited to Cheng Ru group
      members (even if the group is an avoidance group of the prize). The
      condition stays in force until a new Chen Qixian / Jin Duo draw changes it.
    """

    def __init__(self, users) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        # Results of the most recent draws by Chen Qixian / Jin Duo (True = Cheng Ru member won).
        self.last_two_draw_results: list[bool] = []

    def is_winner(self, name: str) -> bool:
        return name in self._winner_names

    def _is_fallback_active(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users that may be drawn for this prize right now."""
        candidates = [u for u in self._users if u.name not in self._winner_names]
        drawer = prize.associated_drawer

        if drawer == MA_JIAQI and self._is_fallback_active():
            protected = [u for u in candidates if is_cheng_ru_group(u.department)]
            if protected:
                return protected

        if drawer == LI_BIN:
            return candidates

        avoid = {normalize_group_name(g) for g in (prize.avoid_groups or [])}
        primary = [u for u in candidates if normalize_group_name(u.department) not in avoid]
        if primary:
            return primary
        return [u for u in candidates if normalize_group_name(u.department) in avoid]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no one is eligible."""
        drawer = prize.associated_drawer

        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = random.choice(pool)
        self._winner_names.add(winner.name)

        if drawer in (CHEN_QIXIAN, JIN_DUO):
            self._record_draw(is_cheng_ru_group(winner.department))
        return winner

    def _record_draw(self, is_cheng_ru: bool) -> None:
        self.last_two_draw_results.append(is_cheng_ru)
        if len(self.last_two_draw_results) > 2:
            del self.last_two_draw_results[0]
