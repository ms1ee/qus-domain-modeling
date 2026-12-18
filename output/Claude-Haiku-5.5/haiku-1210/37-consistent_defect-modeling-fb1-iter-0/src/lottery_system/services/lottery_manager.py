"""Lottery rule engine: eligibility filtering, special rules and fallback."""

import random

from lottery_system.config import CHENG_RU_GROUP, CHEN_QIXIAN, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User, normalize_text


class LotteryManager:
    """Draws winners for prizes while applying all lottery rules."""

    def __init__(self, users, rng=None):
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self._rng = rng if rng is not None else random.Random()
        # Results (True = contains Cheng Ru Group member) of the last two draws
        # made by the consecutive lottery persons Chen Qixian / Jin Duo.
        self.last_two_draw_results: list[bool] = []

    # ----- helpers -----
    @staticmethod
    def _is_person(drawer, person) -> bool:
        return drawer is not None and normalize_text(drawer) == normalize_text(person)

    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return normalize_text(user.department) == normalize_text(CHENG_RU_GROUP)

    @staticmethod
    def _avoid_keys(prize: Prize) -> set[str]:
        return {normalize_text(group) for group in prize.avoid_groups}

    def is_winner(self, name: str) -> bool:
        return name in self._winner_names

    def _available(self) -> list[User]:
        return [user for user in self._users if user.name not in self._winner_names]

    def _forced_fallback_active(self, drawer) -> bool:
        """Cheng Ru protection: Ma Jiaqi's pool is forced when the last two
        Chen/Jin draws both had no Cheng Ru Group member."""
        return (
            self._is_person(drawer, MA_JIAQI)
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    # ----- rule engine -----
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Pool of users eligible for the next draw of this prize."""
        available = self._available()
        drawer = prize.associated_drawer

        if self._forced_fallback_active(drawer):
            forced = [user for user in available if self._is_cheng_ru(user)]
            if forced:
                return forced

        if self._is_person(drawer, LI_BIN):
            # Special rule: only previous winners are filtered.
            return available

        avoid = self._avoid_keys(prize)
        return [user for user in available if normalize_text(user.department) not in avoid]

    def _avoid_fallback_pool(self, prize: Prize) -> list[User]:
        """Members of avoidance groups, used only after all other members are exhausted."""
        if self._is_person(prize.associated_drawer, LI_BIN):
            return []
        avoid = self._avoid_keys(prize)
        if not avoid:
            return []
        return [
            user for user in self._available()
            if normalize_text(user.department) in avoid
        ]

    def _record_draw(self, winner: User, drawer) -> None:
        self._winner_names.add(winner.name)
        if self._is_person(drawer, MA_JIAQI):
            self.last_two_draw_results = []
        elif self._is_person(drawer, CHEN_QIXIAN) or self._is_person(drawer, JIN_DUO):
            history = self.last_two_draw_results + [self._is_cheng_ru(winner)]
            self.last_two_draw_results = history[-2:]

    def draw_one(self, prize: Prize):
        """Draw one winner for the prize. Returns None if no candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            pool = self._avoid_fallback_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._record_draw(winner, prize.associated_drawer)
        return winner

    def describe_rules(self, prize: Prize) -> str:
        """Human readable description of the rules applied to a prize round."""
        drawer = prize.associated_drawer
        parts = ["Previous winners are excluded."]
        if self._is_person(drawer, LI_BIN):
            parts.append("Li Bin: only previous winners are filtered; avoidance groups do not apply.")
        elif prize.avoid_groups:
            parts.append(
                f"Avoidance groups ({', '.join(prize.avoid_groups)}) are drawn only "
                "after all other eligible members."
            )
        if drawer:
            parts.append(f"Lottery person: {drawer}.")
        if self._is_person(drawer, MA_JIAQI):
            parts.append(
                "Cheng Ru Group protection: if the last two Chen Qixian/Jin Duo draws "
                "had no Cheng Ru Group winner, this draw is limited to Cheng Ru Group members."
            )
        return " ".join(parts)
