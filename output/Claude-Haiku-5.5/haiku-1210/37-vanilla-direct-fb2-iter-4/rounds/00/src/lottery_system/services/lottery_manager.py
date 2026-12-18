"""Lottery rule engine and draw execution."""

import random

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru Group"
SPECIAL_NO_AVOID_DRAWER = "Li Bin"
FALLBACK_DRAWER = "Ma Jiaqi"
PROTECTED_DRAWERS = ("Chen Qixian", "Jin Duo")


def _norm(value: str | None) -> str:
    return (value or "").strip().casefold()


def _is_cheng_ru(user: User) -> bool:
    return _norm(user.department) == _norm(CHENG_RU_GROUP)


class LotteryManager:
    """Applies the lottery rules and draws winners without repetition."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_keys: set[str] = set()
        self.winners: list[User] = []
        # Results (True = contained Cheng Ru Group members) of the last two
        # rounds drawn by Chen Qixian / Jin Duo.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.SystemRandom()

    # ----- rule helpers -------------------------------------------------
    def _is_winner(self, user: User) -> bool:
        return _norm(user.name) in self._winner_keys

    def is_fallback_active(self, prize: Prize) -> bool:
        """Cheng Ru protection applies to Ma Jiaqi's prize when the last two
        Chen Qixian / Jin Duo rounds both had no Cheng Ru Group members."""
        if _norm(prize.associated_drawer) != _norm(FALLBACK_DRAWER):
            return False
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        base = [user for user in self._users if not self._is_winner(user)]
        drawer = _norm(prize.associated_drawer)

        if drawer == _norm(SPECIAL_NO_AVOID_DRAWER):
            return base

        if drawer == _norm(FALLBACK_DRAWER) and self.is_fallback_active(prize):
            return [user for user in base if _is_cheng_ru(user)]

        avoid = {_norm(group) for group in (prize.avoid_groups or [])}
        return [user for user in base if _norm(user.department) not in avoid]

    def eligible_count(self, prize: Prize) -> int:
        return len(self._get_eligible_pool(prize))

    def describe_rule(self, prize: Prize) -> str:
        drawer = _norm(prize.associated_drawer)
        if drawer == _norm(SPECIAL_NO_AVOID_DRAWER):
            return "Previous winners are excluded; avoidance groups do not apply."
        if drawer == _norm(FALLBACK_DRAWER) and self.is_fallback_active(prize):
            return (
                "Cheng Ru Group protection active: candidates are limited to "
                "Cheng Ru Group members (previous winners excluded)."
            )
        parts = ["Previous winners are excluded"]
        if prize.avoid_groups:
            parts.append("avoidance groups excluded: " + ", ".join(prize.avoid_groups))
        return "; ".join(parts) + "."

    # ----- drawing ------------------------------------------------------
    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no candidate is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_keys.add(_norm(user.name))
        self.winners.append(user)
        return user

    def complete_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Record the round outcome for the Cheng Ru fallback mechanism."""
        if _norm(prize.associated_drawer) in {_norm(d) for d in PROTECTED_DRAWERS}:
            flag = any(_is_cheng_ru(user) for user in round_winners)
            self.last_two_draw_results = (self.last_two_draw_results + [flag])[-2:]
