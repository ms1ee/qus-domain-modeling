"""Lottery rule engine: eligibility pools, special rules, fallback and anti-duplication."""
from __future__ import annotations

import random

from lottery_system.models import (
    CHENG_RU_GROUP,
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    same_text,
)


class LotteryManager:
    """Performs draws for prizes according to the lottery rules."""

    def __init__(self, users):
        self._users: list[User] = list(users)
        self._winner_keys: set[str] = set()
        # Cheng Ru membership flags of the most recent draws by Chen Qixian / Jin Duo.
        self.last_two_draw_results: list[bool] = []

    # ----- helpers -------------------------------------------------------
    @staticmethod
    def _drawer_key(prize: Prize) -> str:
        return same_text(prize.associated_drawer or "")

    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return same_text(user.department) == same_text(CHENG_RU_GROUP)

    @staticmethod
    def _in_groups(user: User, group_keys: set[str]) -> bool:
        return same_text(user.department) in group_keys

    @staticmethod
    def _avoid_keys(prize: Prize) -> set[str]:
        return {same_text(g) for g in prize.avoid_groups}

    def _available(self) -> list[User]:
        return [u for u in self._users if same_text(u.name) not in self._winner_keys]

    def _forced_cheng_ru_active(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _mark_winner(self, user: User) -> None:
        self._winner_keys.add(same_text(user.name))

    # ----- rule engine ---------------------------------------------------
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the primary eligible pool for a prize (excluding previous winners).

        - Li Bin: only previous winners are excluded; avoidance groups do not apply.
        - Ma Jiaqi with Cheng Ru fallback active: limited to non-winner Cheng Ru members.
        - Otherwise: previous winners and avoidance-group members are excluded.
          Avoidance-group members are only drawn after this pool is exhausted
          (see draw_one).
        """
        available = self._available()
        drawer = self._drawer_key(prize)

        if drawer == same_text(LI_BIN):
            return available

        if drawer == same_text(MA_JIAQI) and self._forced_cheng_ru_active():
            forced = [u for u in available if self._is_cheng_ru(u)]
            if forced:
                return forced

        avoid = self._avoid_keys(prize)
        return [u for u in available if not self._in_groups(u, avoid)]

    def _get_avoid_fallback_pool(self, prize: Prize) -> list[User]:
        """Avoidance-group members who are still eligible (drawn after other members)."""
        if self._drawer_key(prize) == same_text(LI_BIN):
            return []
        avoid = self._avoid_keys(prize)
        if not avoid:
            return []
        return [u for u in self._available() if self._in_groups(u, avoid)]

    def draw_one(self, prize: Prize):
        """Draw a single winner for the prize. Returns User or None if nobody is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            pool = self._get_avoid_fallback_pool(prize)
        if not pool:
            return None

        user = random.choice(pool)
        self._mark_winner(user)

        drawer = self._drawer_key(prize)
        if drawer in (same_text(CHEN_QIXIAN), same_text(JIN_DUO)):
            self.last_two_draw_results.append(self._is_cheng_ru(user))
            del self.last_two_draw_results[:-2]
        return user

    def finish_round(self, prize: Prize) -> None:
        """Called after a round completes. Ends the Cheng Ru protection cycle after Ma Jiaqi's round."""
        if self._drawer_key(prize) == same_text(MA_JIAQI):
            self.last_two_draw_results.clear()

    @staticmethod
    def describe_rule(prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        drawer = (prize.associated_drawer or "").strip()
        parts: list[str] = []
        if drawer:
            parts.append(f"Lottery person: {drawer}")

        if same_text(drawer) == same_text(LI_BIN):
            parts.append("Only previous winners are excluded (avoidance groups do not apply)")
            return "; ".join(parts)

        parts.append("Previous winners are excluded")
        if prize.avoid_groups:
            parts.append(
                "Avoidance groups " + ", ".join(prize.avoid_groups)
                + " are drawn only after all other eligible members"
            )
        if same_text(drawer) == same_text(MA_JIAQI):
            parts.append(
                "Cheng Ru group protection: if neither of the last two Chen Qixian/Jin Duo "
                "draws included a Cheng Ru group member, the pool is limited to Cheng Ru group members"
            )
        return "; ".join(parts)
