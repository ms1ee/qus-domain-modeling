"""Lottery rule engine."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
PROTECTED_DRAWERS = ("Chen Qixian", "Jin Duo")
PROTECTION_DRAWER = "Ma Jiaqi"


def _norm(text: str | None) -> str:
    return (text or "").strip().lower()


def is_cheng_ru_member(user: User) -> bool:
    """True if the user belongs to the Cheng Ru group."""
    return _norm(user.department) == _norm(CHENG_RU_GROUP)


class LotteryManager:
    """Applies the lottery rules and tracks winners across all rounds."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._won_names: set[str] = set()
        # Per-round flags for the protected drawers (Chen Qixian / Jin Duo):
        # True if that round's winners contained a Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []

    # ----- winner tracking -------------------------------------------------
    def has_won(self, user: User) -> bool:
        return _norm(user.name) in self._won_names

    def remaining_users(self) -> list[User]:
        return [user for user in self._users if not self.has_won(user)]

    # ----- rule engine -----------------------------------------------------
    def is_protection_active(self, prize: Prize) -> bool:
        """Cheng Ru fallback: the prize's drawer is Ma Jiaqi and the last two
        protected-drawer rounds contained no Cheng Ru group member."""
        return (
            _norm(prize.associated_drawer) == _norm(PROTECTION_DRAWER)
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = self.remaining_users()

        # Fallback mechanism overrides everything except anti-duplication.
        if self.is_protection_active(prize):
            return [user for user in available if is_cheng_ru_member(user)]

        # Special lottery person rule: relaxed filtering for Li Bin.
        if _norm(prize.associated_drawer) == _norm(LI_BIN):
            return available

        # Basic filtering: exclude avoidance groups.
        avoid = {_norm(group) for group in prize.avoid_groups}
        return [user for user in available if _norm(user.department) not in avoid]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single eligible winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._won_names.add(_norm(winner.name))
        return winner

    def finish_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Update the fallback history after a prize round has completed."""
        drawer = _norm(prize.associated_drawer)
        if drawer in {_norm(name) for name in PROTECTED_DRAWERS}:
            hit = any(is_cheng_ru_member(user) for user in round_winners)
            self.last_two_draw_results.append(hit)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == _norm(PROTECTION_DRAWER):
            # The protection has been applied/consumed by this round.
            self.last_two_draw_results = []
