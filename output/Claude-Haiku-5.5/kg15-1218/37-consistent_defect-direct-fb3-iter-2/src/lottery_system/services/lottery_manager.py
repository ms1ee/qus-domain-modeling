"""Lottery rule engine: eligibility pools, special rules and anti-duplication."""

import random

from lottery_system.constants import (
    CHENG_RU_GROUP,
    LI_BIN,
    MA_JIAQI,
    PROTECTED_DRAWERS,
)
from lottery_system.models import Prize, User, normalize


class LotteryManager:
    """Runs individual draws while enforcing all lottery rules."""

    def __init__(self, users):
        self.users: list[User] = list(users)
        self.winner_keys: set[str] = set()
        # Results of the most recent draws by Chen Qixian / Jin Duo:
        # True means the drawn winner belongs to the Cheng Ru group.
        self.last_two_draw_results: list[bool] = []

    # ----- helpers -------------------------------------------------------
    @staticmethod
    def _same(a, b) -> bool:
        return a is not None and b is not None and normalize(a) == normalize(b)

    @staticmethod
    def is_cheng_ru_member(user: User) -> bool:
        return normalize(user.department) == normalize(CHENG_RU_GROUP)

    def has_won(self, user: User) -> bool:
        return normalize(user.name) in self.winner_keys

    def is_fallback_active(self) -> bool:
        """True when the last two protected draws both missed the Cheng Ru group."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _available_users(self) -> list[User]:
        return [u for u in self.users if not self.has_won(u)]

    # ----- rule engine ---------------------------------------------------
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        candidates = self._available_users()
        drawer = prize.associated_drawer

        # Special rule: Li Bin only filters previous winners.
        if self._same(drawer, LI_BIN):
            return candidates

        # Fallback rule: Ma Jiaqi's pool is forced to Cheng Ru group members.
        if self._same(drawer, MA_JIAQI) and self.is_fallback_active():
            protected = [u for u in candidates if self.is_cheng_ru_member(u)]
            if protected:
                return protected

        # Avoidance groups: members stay eligible but are drawn after others.
        avoid = {normalize(g) for g in prize.avoid_groups}
        primary = [u for u in candidates if normalize(u.department) not in avoid]
        if primary:
            return primary
        return [u for u in candidates if normalize(u.department) in avoid]

    def draw_one(self, prize: Prize) -> User | None:
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = random.choice(pool)
        self.winner_keys.add(normalize(winner.name))

        if any(self._same(prize.associated_drawer, d) for d in PROTECTED_DRAWERS):
            self.last_two_draw_results.append(self.is_cheng_ru_member(winner))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner

    def finish_round(self, prize: Prize) -> None:
        """Called after a round ends; Ma Jiaqi's round consumes the protection check."""
        if self._same(prize.associated_drawer, MA_JIAQI):
            self.last_two_draw_results = []

    def describe_rules(self, prize: Prize) -> str:
        parts = ["Previous winners are excluded."]
        drawer = prize.associated_drawer
        if drawer:
            parts.insert(0, f"Associated lottery person: {drawer}.")

        if self._same(drawer, LI_BIN):
            parts.append("Special rule for Li Bin: avoidance groups are NOT applied.")
        else:
            if prize.avoid_groups:
                parts.append(
                    "Avoidance groups ("
                    + ", ".join(prize.avoid_groups)
                    + "): members remain eligible but are drawn after other members."
                )
            if self._same(drawer, MA_JIAQI):
                if self.is_fallback_active():
                    parts.append(
                        f"Cheng Ru Group protection active: only {CHENG_RU_GROUP} members are eligible."
                    )
                else:
                    parts.append(
                        f"Cheng Ru Group protection applies if the last two draws by "
                        f"{PROTECTED_DRAWERS[0]} and {PROTECTED_DRAWERS[1]} contain no "
                        f"{CHENG_RU_GROUP} member."
                    )
        return " ".join(parts)
