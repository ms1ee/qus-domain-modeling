"""Lottery rule engine and draw execution."""

import random

from lottery_system.models import Prize, User

SPECIAL_DRAWER = "Li Bin"
FALLBACK_DRAWER = "Ma Jiaqi"
PROTECTED_DRAWERS = ("Chen Qixian", "Jin Duo")
FALLBACK_GROUP = "Cheng Ru Group"


def normalize(value) -> str:
    return (value or "").strip().casefold()


def is_fallback_group(department) -> bool:
    return normalize(department) == normalize(FALLBACK_GROUP)


def _drawer_is(drawer, target) -> bool:
    return drawer is not None and normalize(drawer) == normalize(target)


class LotteryManager:
    """Applies the lottery rules and performs draws for a set of users."""

    def __init__(self, users):
        self.users = list(users)
        self.winners: list[User] = []
        self.last_two_draw_results: list[bool] = []
        self._winner_names: set[str] = set()

    def has_won(self, user: User) -> bool:
        return normalize(user.name) in self._winner_names

    def _is_fallback_active(self, prize: Prize) -> bool:
        if not _drawer_is(prize.associated_drawer, FALLBACK_DRAWER):
            return False
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        # Anti-duplication: previous winners are always excluded.
        pool = [user for user in self.users if normalize(user.name) not in self._winner_names]

        # Fallback (Cheng Ru group protection) overrides everything else.
        if self._is_fallback_active(prize):
            return [user for user in pool if is_fallback_group(user.department)]

        # Special rule: Li Bin's prizes only filter previous winners.
        if _drawer_is(prize.associated_drawer, SPECIAL_DRAWER):
            return pool

        # Basic rule: exclude the prize's avoidance groups.
        avoided = {normalize(group) for group in prize.avoid_groups}
        return [user for user in pool if normalize(user.department) not in avoided]

    def eligible_participants(self, prize: Prize) -> list[User]:
        return self._get_eligible_pool(prize)

    def draw_one(self, prize: Prize):
        """Draw a single winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.SystemRandom().choice(pool)
        self._winner_names.add(normalize(winner.name))
        self.winners.append(winner)

        if any(_drawer_is(prize.associated_drawer, drawer) for drawer in PROTECTED_DRAWERS):
            self.last_two_draw_results.append(is_fallback_group(winner.department))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner
