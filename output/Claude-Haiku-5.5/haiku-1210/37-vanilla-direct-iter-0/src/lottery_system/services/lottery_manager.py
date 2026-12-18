from __future__ import annotations

import random

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru Group"
SPECIAL_DRAWER = "Li Bin"
FALLBACK_TARGET_DRAWER = "Ma Jiaqi"
FALLBACK_TRIGGER_DRAWERS = ("Chen Qixian", "Jin Duo")


def _norm(text: str) -> str:
    return text.strip().lower()


class LotteryManager:
    """Applies the lottery rule engine and tracks winners."""

    def __init__(self, users: list[User]) -> None:
        self._users = list(users)
        self._winner_names: set[str] = set()
        # Cheng Ru group presence in the last two trigger-person rounds (True = contained).
        self.last_two_draw_results: list[bool] = []

    def _available_users(self) -> list[User]:
        return [user for user in self._users if user.name not in self._winner_names]

    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return _norm(user.department) == _norm(CHENG_RU_GROUP)

    def _is_fallback_active(self, prize: Prize) -> bool:
        return (
            prize.associated_drawer == FALLBACK_TARGET_DRAWER
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_fallback_pool(self, prize: Prize) -> list[User]:
        if not self._is_fallback_active(prize):
            return []
        return [user for user in self._available_users() if self._is_cheng_ru(user)]

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = self._available_users()

        # Fallback (Cheng Ru group protection) overrides avoidance groups.
        fallback = self._get_fallback_pool(prize)
        if fallback:
            return fallback

        # Special rule: Li Bin only filters previous winners.
        if prize.associated_drawer == SPECIAL_DRAWER:
            return available

        avoid = {_norm(group) for group in prize.avoid_groups}
        return [user for user in available if _norm(user.department) not in avoid]

    def describe_rules(self, prize: Prize) -> list[str]:
        rules = ["Previous winners are excluded."]
        if prize.associated_drawer == SPECIAL_DRAWER:
            rules.append("Special rule (Li Bin): avoidance groups are not applied.")
        elif prize.avoid_groups:
            rules.append("Avoidance groups excluded: " + ", ".join(prize.avoid_groups))
        if self._get_fallback_pool(prize):
            rules.append(
                "Cheng Ru Group protection active: only Cheng Ru Group members are eligible."
            )
        if prize.associated_drawer:
            rules.append(f"Associated lottery person: {prize.associated_drawer}")
        return rules

    def draw_one(self, prize: Prize) -> User | None:
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._winner_names.add(winner.name)
        return winner

    def record_round_result(self, prize: Prize, round_winners: list[User]) -> None:
        if prize.associated_drawer not in FALLBACK_TRIGGER_DRAWERS:
            return
        contains_cheng_ru = any(self._is_cheng_ru(user) for user in round_winners)
        self.last_two_draw_results.append(contains_cheng_ru)
        del self.last_two_draw_results[:-2]
