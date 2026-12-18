"""Lottery rule engine: eligibility filtering, special rules and draws."""

import random

from lottery_system.config import (
    CHENG_RU_GROUP,
    LI_BIN,
    PROTECTED_PERSON,
    PROTECTION_PRECEDING_PERSONS,
)
from lottery_system.models import Prize, User


def _normalize(text: str) -> str:
    return " ".join(text.split()).casefold()


def is_cheng_ru_member(user: User) -> bool:
    return _normalize(user.department) == _normalize(CHENG_RU_GROUP)


class LotteryManager:
    """Performs draws while enforcing the lottery rules.

    Rules:
    - Previous winners are always excluded (anti-duplication).
    - Members of the prize's avoidance groups are excluded, except for the
      special lottery person "Li Bin" (relaxed filtering).
    - Cheng Ru group protection: if the two most recent results of the lottery
      persons Chen Qixian and Jin Duo both contain no Cheng Ru group member,
      Ma Jiaqi's prize pool is limited to Cheng Ru group members (ignoring
      avoidance groups). If that limited pool is empty, the normal rules apply.
    """

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self._rng = rng if rng is not None else random.Random()
        self.last_two_draw_results: list[bool] = []

    @property
    def users(self) -> list[User]:
        return list(self._users)

    def is_winner(self, name: str) -> bool:
        return name in self._winner_names

    def _available_users(self) -> list[User]:
        return [user for user in self._users if user.name not in self._winner_names]

    def _is_protection_active(self, prize: Prize) -> bool:
        return (
            prize.associated_drawer == PROTECTED_PERSON
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        pool = self._available_users()

        if self._is_protection_active(prize):
            protected_pool = [user for user in pool if is_cheng_ru_member(user)]
            if protected_pool:
                return protected_pool

        if prize.associated_drawer == LI_BIN:
            return pool

        avoided = {_normalize(group) for group in prize.avoid_groups}
        return [user for user in pool if _normalize(user.department) not in avoided]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        return self._get_eligible_pool(prize)

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no eligible participant remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_names.add(winner.name)
        return winner

    def record_round_result(self, prize: Prize, winners: list[User]) -> None:
        """Record the outcome of a finished round for the Cheng Ru protection rule."""
        if prize.associated_drawer in PROTECTION_PRECEDING_PERSONS:
            has_cheng_ru = any(is_cheng_ru_member(user) for user in winners)
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]

    def describe_rules(self, prize: Prize) -> str:
        rules: list[str] = ["Previous winners are excluded"]
        if self._is_protection_active(prize):
            rules.append(
                "Cheng Ru group protection active: only Cheng Ru Group members are eligible "
                "(avoidance groups are ignored)"
            )
        elif prize.associated_drawer == LI_BIN:
            rules.append("Relaxed rule for Li Bin: avoidance groups are not applied")
        elif prize.avoid_groups:
            rules.append("Avoided groups: " + ", ".join(prize.avoid_groups))
        else:
            rules.append("No avoidance groups")
        if prize.associated_drawer:
            rules.append(f"Lottery person: {prize.associated_drawer}")
        return "; ".join(rules)
