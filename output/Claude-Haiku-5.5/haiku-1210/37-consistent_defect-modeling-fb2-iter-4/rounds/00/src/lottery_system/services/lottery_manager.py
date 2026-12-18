"""Lottery rule engine: eligibility filtering, avoidance, special rules and fallback."""
from __future__ import annotations

import random

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru Group"
SPECIAL_DRAWER = "Li Bin"
FALLBACK_SOURCE_DRAWERS = ("Chen Qixian", "Jin Duo")
FALLBACK_TARGET_DRAWER = "Ma Jiaqi"


def _key(text: str | None) -> str:
    return (text or "").strip().casefold()


class LotteryManager:
    """Performs draws while enforcing all lottery rules."""

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        # Whether each of the most recent draws by Chen Qixian / Jin Duo contained a Cheng Ru Group member
        self.last_two_draw_results: list[bool] = []
        self._winner_keys: set[str] = set()
        self._rng = rng if rng is not None else random.Random()

    def has_won(self, user: User) -> bool:
        """Anti-duplication check: a person can win at most once regardless of prize."""
        return _key(user.name) in self._winner_keys

    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return _key(user.department) == _key(CHENG_RU_GROUP)

    def _fallback_active(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_tiers(self, prize: Prize) -> list[list[User]]:
        """Return ordered priority tiers of eligible users. The first non-empty tier is drawn from."""
        available = [u for u in self.users if not self.has_won(u)]
        drawer = _key(prize.associated_drawer)

        # Fallback (Cheng Ru group protection) for Ma Jiaqi's prize pool
        if drawer == _key(FALLBACK_TARGET_DRAWER) and self._fallback_active():
            protected = [u for u in available if self._is_cheng_ru(u)]
            if protected:
                return [protected]

        # Special rule: Li Bin only filters previous winners
        if drawer == _key(SPECIAL_DRAWER):
            tiers = [available]
        else:
            avoid = {_key(g) for g in prize.avoid_groups}
            normal = [u for u in available if _key(u.department) not in avoid]
            avoided = [u for u in available if _key(u.department) in avoid]
            # Members of avoidance groups stay eligible but are drawn after other members
            tiers = [normal, avoided]

        return [tier for tier in tiers if tier]

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return all eligible users, ordered by draw priority."""
        return [user for tier in self._get_tiers(prize) for user in tier]

    def draw(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None when no eligible person remains."""
        tiers = self._get_tiers(prize)
        if not tiers:
            return None

        winner = self._rng.choice(tiers[0])
        self._winner_keys.add(_key(winner.name))
        self.winners.append(winner)

        drawer = _key(prize.associated_drawer)
        if drawer in {_key(name) for name in FALLBACK_SOURCE_DRAWERS}:
            self.last_two_draw_results.append(self._is_cheng_ru(winner))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner
