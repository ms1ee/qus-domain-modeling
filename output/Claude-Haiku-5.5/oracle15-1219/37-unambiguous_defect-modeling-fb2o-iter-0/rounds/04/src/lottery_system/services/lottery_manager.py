"""Lottery rule engine: eligibility filtering, special rules, fallback and anti-duplication."""

from __future__ import annotations

import random
from typing import Optional

from lottery_system.models import (
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    is_cheng_ru_group,
    normalize_text,
    same_text,
)


class LotteryManager:
    """Draws winners while enforcing all lottery rules."""

    def __init__(self, users: list[User], rng: Optional[random.Random] = None) -> None:
        self.users: list[User] = list(users)
        self._rng = rng if rng is not None else random.Random()
        self._won_names: set[str] = set()
        self.winners: list[User] = []
        # Results (True = winner belonged to Cheng Ru group) of the most recent
        # draws made by Chen Qixian / Jin Duo, keeping at most the last two.
        self.last_two_draw_results: list[bool] = []

    def _is_cheng_ru_fallback_active(self) -> bool:
        """Fallback triggers when the last two Chen/Jin draws had no Cheng Ru member."""
        return len(self.last_two_draw_results) >= 2 and not any(self.last_two_draw_results[-2:])

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        # Anti-duplication: previous winners (of any prize) are always excluded.
        available = [u for u in self.users if u.name not in self._won_names]
        drawer = prize.associated_drawer

        # Special rule: relaxed filtering for Li Bin (avoidance groups ignored).
        if same_text(drawer, LI_BIN):
            return available

        # Fallback (Cheng Ru group protection) for Ma Jiaqi.
        if same_text(drawer, MA_JIAQI) and self._is_cheng_ru_fallback_active():
            cheng_ru_members = [u for u in available if is_cheng_ru_group(u.department)]
            if cheng_ru_members:
                return cheng_ru_members

        # Basic filtering: exclude members of the prize's avoidance groups.
        avoid = {normalize_text(g) for g in prize.avoid_groups}
        return [u for u in available if normalize_text(u.department) not in avoid]

    def draw_winner(self, prize: Prize) -> Optional[User]:
        """Draw one winner for the prize. Returns None if no eligible candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._record_winner(user, prize)
        return user

    def _record_winner(self, user: User, prize: Prize) -> None:
        self._won_names.add(user.name)
        self.winners.append(user)
        drawer = prize.associated_drawer
        if same_text(drawer, CHEN_QIXIAN) or same_text(drawer, JIN_DUO):
            result = is_cheng_ru_group(user.department)
            self.last_two_draw_results = (self.last_two_draw_results + [result])[-2:]

    def is_winner(self, user: User) -> bool:
        """Return True if the user has already won."""
        return user.name in self._won_names


def describe_rule(prize: Prize) -> str:
    """Build a human-readable description of the rules applying to a prize."""
    parts: list[str] = []
    drawer = prize.associated_drawer
    if drawer:
        parts.append(f"lottery person: {drawer}")
    if same_text(drawer, LI_BIN):
        parts.append("relaxed rule: only previous winners are excluded (avoidance groups ignored)")
    else:
        parts.append("previous winners are excluded")
        if prize.avoid_groups:
            parts.append("avoided groups: " + ", ".join(prize.avoid_groups))
        if same_text(drawer, MA_JIAQI):
            parts.append(
                "Cheng Ru Group protection: if the last two Chen Qixian/Jin Duo draws "
                "had no Cheng Ru Group winner, only Cheng Ru Group members are eligible"
            )
    return "; ".join(parts)
