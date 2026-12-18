"""Lottery rule engine and draw execution."""

import random

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru Group"
FALLBACK_DRAWER = "Ma Jiaqi"
PROTECTED_DRAWERS = ("Chen Qixian", "Jin Duo")
SPECIAL_DRAWER = "Li Bin"


def _norm(text: str) -> str:
    return " ".join(str(text).split()).casefold()


def _is_cheng_ru(department: str) -> bool:
    return _norm(department) == _norm(CHENG_RU_GROUP)


class LotteryManager:
    """Applies lottery rules and draws winners for each round."""

    def __init__(self, users) -> None:
        self._users: list[User] = []
        seen: set[str] = set()
        for user in users:
            key = _norm(user.name)
            if key not in seen:
                seen.add(key)
                self._users.append(user)
        self._winner_keys: set[str] = set()
        # True means the round of a protected drawer (Chen Qixian / Jin Duo)
        # produced at least one Cheng Ru Group member. Only the last two are kept.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.SystemRandom()

    # ----- rule helpers -------------------------------------------------
    @staticmethod
    def _is_drawer(prize: Prize, drawer: str) -> bool:
        return prize.associated_drawer is not None and _norm(prize.associated_drawer) == _norm(drawer)

    def _is_fallback_active(self, prize: Prize) -> bool:
        return (
            self._is_drawer(prize, FALLBACK_DRAWER)
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _is_special_rule(self, prize: Prize) -> bool:
        return self._is_drawer(prize, SPECIAL_DRAWER)

    def _available_users(self) -> list[User]:
        return [u for u in self._users if _norm(u.name) not in self._winner_keys]

    def is_winner(self, user: User) -> bool:
        return _norm(user.name) in self._winner_keys

    # ----- public API ---------------------------------------------------
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = self._available_users()
        # Fallback (Cheng Ru group protection) overrides avoidance groups.
        if self._is_fallback_active(prize):
            return [u for u in available if _is_cheng_ru(u.department)]
        # Special rule (Li Bin): only previous winners are filtered.
        if self._is_special_rule(prize):
            return available
        avoid = {_norm(g) for g in prize.avoid_groups}
        return [u for u in available if _norm(u.department) not in avoid]

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to this round."""
        parts = ["Previous winners are excluded"]
        if self._is_fallback_active(prize):
            parts.append(
                "Cheng Ru Group protection active: only Cheng Ru Group members "
                "are eligible (avoid groups ignored)"
            )
        elif self._is_special_rule(prize):
            parts.append("Special rule for Li Bin: avoid groups are not applied")
        elif prize.avoid_groups:
            parts.append("Avoid groups: " + ", ".join(prize.avoid_groups))
        return "; ".join(parts)

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no candidate is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_keys.add(_norm(winner.name))
        return winner

    def finish_round(self, prize: Prize, round_winners) -> None:
        """Record the outcome of a finished round for fallback tracking."""
        if any(self._is_drawer(prize, drawer) for drawer in PROTECTED_DRAWERS):
            has_cheng_ru = any(_is_cheng_ru(u.department) for u in round_winners)
            self.last_two_draw_results.append(has_cheng_ru)
            del self.last_two_draw_results[:-2]
