"""Lottery rule engine."""

from __future__ import annotations

import random

from ..models import (
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    is_cheng_ru_member,
    same_text,
)


class LotteryManager:
    """Draws winners one at a time while applying the lottery rules.

    Rules:
    - Previous winners (any prize) are always excluded.
    - Basic filtering excludes members of the prize's avoidance groups.
    - Lottery person "Li Bin" gets relaxed filtering (avoidance groups ignored).
    - Cheng Ru fallback: if the last two draws by Chen Qixian / Jin Duo both
      produced no Cheng Ru member, Ma Jiaqi's pool is forced to Cheng Ru
      members (overriding avoidance groups). If no Cheng Ru member remains,
      the normal pool is used.
    """

    def __init__(self, users, rng: random.Random | None = None):
        self._users: list[User] = list(users)
        self._winners: list[User] = []
        self._winner_keys: set[str] = set()
        # Per-draw results of Chen Qixian / Jin Duo: True if the drawn person
        # belongs to the Cheng Ru group. Only the last two are kept.
        self.last_two_draw_results: list[bool] = []
        self._rng = rng or random.Random()

    @staticmethod
    def _key(name: str) -> str:
        return " ".join(name.split()).casefold()

    @property
    def winners(self) -> list[User]:
        return list(self._winners)

    def is_winner(self, user: User) -> bool:
        return self._key(user.name) in self._winner_keys

    def is_fallback_active(self) -> bool:
        """True when the Cheng Ru protection is triggered for Ma Jiaqi."""
        return len(self.last_two_draw_results) >= 2 and not any(
            self.last_two_draw_results[-2:]
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        pool = [user for user in self._users if not self.is_winner(user)]
        drawer = prize.associated_drawer

        if drawer and same_text(drawer, MA_JIAQI) and self.is_fallback_active():
            protected = [user for user in pool if is_cheng_ru_member(user)]
            if protected:
                return protected

        if drawer and same_text(drawer, LI_BIN):
            return pool

        avoided = {" ".join(group.split()).casefold() for group in prize.avoid_groups}
        return [
            user for user in pool
            if " ".join(user.department.split()).casefold() not in avoided
        ]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if nobody is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winners.append(user)
        self._winner_keys.add(self._key(user.name))

        drawer = prize.associated_drawer
        if drawer and (same_text(drawer, CHEN_QIXIAN) or same_text(drawer, JIN_DUO)):
            self.last_two_draw_results.append(is_cheng_ru_member(user))
            del self.last_two_draw_results[:-2]
        return user

    def describe_rules(self, prize: Prize) -> str:
        """Human readable description of the rules applied to a prize round."""
        parts = ["Previous winners are excluded."]
        drawer = prize.associated_drawer
        if drawer and same_text(drawer, LI_BIN):
            parts.append("Relaxed rules: avoidance groups are not applied.")
        elif prize.avoid_groups:
            parts.append("Avoided groups: " + ", ".join(prize.avoid_groups) + ".")
        else:
            parts.append("No avoidance groups.")

        if drawer and same_text(drawer, MA_JIAQI):
            if self.is_fallback_active():
                parts.append(
                    "Cheng Ru Group protection is active: only Cheng Ru Group "
                    "members are eligible."
                )
            else:
                parts.append("Cheng Ru Group protection is not triggered.")

        if drawer:
            parts.append(f"Lottery person: {drawer}.")
        else:
            parts.append("Lottery person: none (no special rule).")
        return " ".join(parts)
