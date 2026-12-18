"""Lottery rule engine: eligibility filtering, special rules and fallback."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User

LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
CHENG_RU_GROUP = "Cheng Ru Group"


def _norm(text: str | None) -> str:
    return (text or "").strip().casefold()


class LotteryManager:
    """Performs lottery draws while enforcing the configured rules.

    Rules:
      * Anti-duplication: a person can win at most once (any prize).
      * Basic filter: members of the prize's avoidance groups are excluded.
      * Special rule: when the prize's lottery person is "Li Bin", only the
        anti-duplication rule applies (avoidance groups are ignored).
      * Fallback (Cheng Ru group protection): if the last two draws by
        Chen Qixian / Jin Duo both contained no Cheng Ru Group member, the
        next draw by Ma Jiaqi is restricted to Cheng Ru Group members
        (avoidance groups are ignored in that case).
    """

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        # True means the draw result contained a Cheng Ru Group member.
        self.last_two_draw_results: list[bool] = []
        self._rng = rng or random.Random()

    def is_winner(self, user: User) -> bool:
        return _norm(user.name) in self._winner_names

    def record_winner(self, user: User) -> None:
        self._winner_names.add(_norm(user.name))

    def _is_drawer(self, prize: Prize, drawer: str) -> bool:
        return _norm(prize.associated_drawer) == _norm(drawer)

    def is_fallback_active(self, prize: Prize) -> bool:
        """Whether the Cheng Ru group protection applies to this prize's draw."""
        if not self._is_drawer(prize, MA_JIAQI):
            return False
        recent = self.last_two_draw_results[-2:]
        return len(recent) == 2 and not any(recent)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        candidates = [user for user in self._users if not self.is_winner(user)]

        if self.is_fallback_active(prize):
            return [
                user for user in candidates
                if _norm(user.department) == _norm(CHENG_RU_GROUP)
            ]

        if self._is_drawer(prize, LI_BIN):
            return candidates

        avoided = {_norm(group) for group in prize.avoid_groups}
        return [user for user in candidates if _norm(user.department) not in avoided]

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        if self.is_fallback_active(prize):
            return (
                f"Fallback rule active: only {CHENG_RU_GROUP} members are eligible "
                "(avoidance groups ignored); previous winners are excluded."
            )
        if self._is_drawer(prize, LI_BIN):
            return "Special rule for Li Bin: relaxed filtering, only previous winners are excluded."
        base = "Previous winners are excluded."
        if prize.avoid_groups:
            return base + f" Avoided groups: {', '.join(prize.avoid_groups)}."
        return base + " No avoided groups."

    def draw(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self.record_winner(user)
        self._update_fallback_state(prize, user)
        return user

    def _update_fallback_state(self, prize: Prize, user: User) -> None:
        if self._is_drawer(prize, CHEN_QIXIAN) or self._is_drawer(prize, JIN_DUO):
            hit = _norm(user.department) == _norm(CHENG_RU_GROUP)
            self.last_two_draw_results.append(hit)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif self._is_drawer(prize, MA_JIAQI):
            self.last_two_draw_results = []
