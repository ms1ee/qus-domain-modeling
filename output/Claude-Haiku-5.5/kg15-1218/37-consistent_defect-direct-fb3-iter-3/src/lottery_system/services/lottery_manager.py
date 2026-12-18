"""Lottery rule engine."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def _norm(text: str | None) -> str:
    return (text or "").strip().casefold()


class LotteryManager:
    """Applies the lottery rules and tracks winners in real time."""

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self._users: list[User] = list(users)
        self._winners: list[User] = []
        self._winner_keys: set[str] = set()
        # Results (True = contained a Cheng Ru Group member) of the last two
        # rounds drawn by the consecutive lottery persons Chen Qixian / Jin Duo.
        self.last_two_draw_results: list[bool] = []
        self._rng = rng or random.Random()

    # ----- state helpers -------------------------------------------------
    @property
    def winners(self) -> list[User]:
        return list(self._winners)

    def _is_non_winner(self, user: User) -> bool:
        return _norm(user.name) not in self._winner_keys

    def _is_drawer(self, prize: Prize, drawer: str) -> bool:
        return _norm(prize.associated_drawer) == _norm(drawer)

    def _is_li_bin(self, prize: Prize) -> bool:
        return self._is_drawer(prize, LI_BIN)

    def _in_avoid_groups(self, user: User, prize: Prize) -> bool:
        groups = {_norm(g) for g in prize.avoid_groups}
        return _norm(user.department) in groups

    def _is_cheng_ru(self, user: User) -> bool:
        return _norm(user.department) == _norm(CHENG_RU_GROUP)

    def _forced_pool(self, prize: Prize) -> list[User] | None:
        """Cheng Ru group protection for Ma Jiaqi's prize pool.

        Active only when the last two results of Chen Qixian / Jin Duo contain
        no Cheng Ru Group member. Returns None when the rule does not apply
        (or no Cheng Ru Group member is left to draw).
        """
        if not self._is_drawer(prize, MA_JIAQI):
            return None
        if len(self.last_two_draw_results) != 2 or any(self.last_two_draw_results):
            return None
        cheng = [u for u in self._users if self._is_non_winner(u) and self._is_cheng_ru(u)]
        return cheng or None

    # ----- pool computation ----------------------------------------------
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        candidates = [u for u in self._users if self._is_non_winner(u)]
        if self._is_li_bin(prize):
            # Special rule: only previous winners are filtered.
            return candidates
        forced = self._forced_pool(prize)
        if forced is not None:
            return forced
        # Basic filtering: exclude members of the prize's avoidance groups.
        return [u for u in candidates if not self._in_avoid_groups(u, prize)]

    def _get_avoid_pool(self, prize: Prize) -> list[User]:
        """Avoidance-group members: drawn only after all other eligible members."""
        if self._is_li_bin(prize) or self._forced_pool(prize) is not None:
            return []
        return [
            u for u in self._users
            if self._is_non_winner(u) and self._in_avoid_groups(u, prize)
        ]

    # ----- public API ----------------------------------------------------
    def describe_rules(self, prize: Prize) -> str:
        parts = ["Previous winners are excluded."]
        if prize.associated_drawer:
            parts.append(f"Lottery person: {prize.associated_drawer}.")
        if self._is_li_bin(prize):
            parts.append("Special rule: avoidance groups do not apply.")
        elif self._forced_pool(prize) is not None:
            parts.append("Cheng Ru Group protection: only Cheng Ru Group members "
                         "are eligible this round.")
        elif prize.avoid_groups:
            parts.append(
                "Avoidance groups (" + ", ".join(prize.avoid_groups) + "): members "
                "remain eligible but are drawn only after all other members."
            )
        return " ".join(parts)

    def draw_next(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if nobody is eligible."""
        pool = self._get_eligible_pool(prize) or self._get_avoid_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winners.append(user)
        self._winner_keys.add(_norm(user.name))
        return user

    def finish_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Record the outcome of a finished (or terminated) round."""
        if self._is_drawer(prize, CHEN_QIXIAN) or self._is_drawer(prize, JIN_DUO):
            has_cheng_ru = any(self._is_cheng_ru(u) for u in round_winners)
            self.last_two_draw_results = (self.last_two_draw_results + [has_cheng_ru])[-2:]
