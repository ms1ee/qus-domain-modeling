"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""

from __future__ import annotations

import random

from lottery_system.config import (
    CHENG_RU_GROUP,
    LI_BIN,
    MA_JIAQI,
    PROTECTION_TRIGGER_DRAWERS,
)
from lottery_system.models import Prize, User, normalize


def _same_name(a: str | None, b: str | None) -> bool:
    return a is not None and b is not None and normalize(a) == normalize(b)


class LotteryManager:
    """Runs lottery draws while enforcing all rule engine constraints."""

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self._users: list[User] = list(users)
        self._winner_keys: set[str] = set()
        self._winners: list[User] = []
        self._round_winners: list[User] = []
        self._rng = rng or random.Random()
        # Results of the last two draws by Chen Qixian / Jin Duo.
        # True means that round contained at least one Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []

    @property
    def winners(self) -> list[User]:
        """All winners drawn so far, in winning order."""
        return list(self._winners)

    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return normalize(user.department) == normalize(CHENG_RU_GROUP)

    def is_group_protection_active(self, prize: Prize) -> bool:
        """Fallback check: Ma Jiaqi's draw is limited to Cheng Ru members when
        the last two consecutive draws by Chen Qixian / Jin Duo had no Cheng Ru winner."""
        return (
            _same_name(prize.associated_drawer, MA_JIAQI)
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        available = [u for u in self._users if u.key() not in self._winner_keys]

        # Fallback mechanism overrides avoidance groups.
        if self.is_group_protection_active(prize):
            return [u for u in available if self._is_cheng_ru(u)]

        # Special rule for Li Bin: only previous winners are filtered.
        if _same_name(prize.associated_drawer, LI_BIN):
            return available

        avoid = {normalize(g) for g in prize.avoid_groups}
        return [u for u in available if normalize(u.department) not in avoid]

    def eligible_count(self, prize: Prize) -> int:
        """Number of users currently eligible for the prize."""
        return len(self._get_eligible_pool(prize))

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        rules = ["Previous winners are excluded"]
        if _same_name(prize.associated_drawer, LI_BIN):
            rules.append("Special rule for Li Bin: avoidance groups are not applied")
        elif prize.avoid_groups:
            rules.append("Avoidance groups: " + ", ".join(prize.avoid_groups))
        if self.is_group_protection_active(prize):
            rules.append(f"Group protection active: only {CHENG_RU_GROUP} members are eligible")
        return "; ".join(rules)

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if nobody is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_keys.add(user.key())
        self._winners.append(user)
        self._round_winners.append(user)
        return user

    def finish_round(self, prize: Prize) -> list[User]:
        """Close the current round, update fallback history and return its winners."""
        round_winners = list(self._round_winners)
        self._round_winners = []
        if any(_same_name(prize.associated_drawer, d) for d in PROTECTION_TRIGGER_DRAWERS):
            hit = any(self._is_cheng_ru(u) for u in round_winners)
            self.last_two_draw_results = (self.last_two_draw_results + [hit])[-2:]
        return round_winners
