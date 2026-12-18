"""Lottery rule engine and process control."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager


SPECIAL_DRAWER = "Li Bin"
FALLBACK_TRIGGER_DRAWERS = ("Chen Qixian", "Jin Duo")
FALLBACK_DRAWER = "Ma Jiaqi"
PROTECTED_GROUP = "Cheng Ru Group"


def _norm(value: str) -> str:
    return value.strip().casefold()


def describe_rules(prize: Prize) -> str:
    """Human-readable description of the rules applied to a prize."""
    rules: list[str] = []
    drawer = _norm(prize.associated_drawer or "")
    if drawer == _norm(SPECIAL_DRAWER):
        rules.append("only previous winners are excluded (avoidance groups not applied)")
    else:
        rules.append("previous winners are excluded")
        if prize.avoid_groups:
            rules.append(
                "avoidance groups drawn after other members: "
                + ", ".join(prize.avoid_groups)
            )
    if drawer == _norm(FALLBACK_DRAWER):
        rules.append(
            f"fallback: if {' and '.join(FALLBACK_TRIGGER_DRAWERS)} both missed "
            f"{PROTECTED_GROUP}, draw is limited to {PROTECTED_GROUP}"
        )
    if prize.associated_drawer:
        rules.insert(0, f"lottery person: {prize.associated_drawer}")
    return "; ".join(rules)


class LotteryProcessControl:
    """Tracks the state of a single lottery round."""

    RUNNING = "running"
    PAUSED = "paused"
    TERMINATED = "terminated"
    FINISHED = "finished"

    def __init__(self) -> None:
        self.state: str = self.RUNNING
        self.current_draw_index: int = 0


class LotteryManager:
    """Performs lottery draws while enforcing all rule engine constraints."""

    def __init__(self, users, rng=None) -> None:
        self.users: list[User] = list(users)
        self._rng = rng if rng is not None else random.Random()
        self.winner_names: set[str] = set()
        self.result_manager = ResultManager()
        # Results (True = contained Cheng Ru Group member) of the most recent
        # draws by the fallback trigger drawers, at most the last two.
        self.last_two_draw_results: list[bool] = []

    @staticmethod
    def _is_protected(user: User) -> bool:
        return _norm(user.department) == _norm(PROTECTED_GROUP)

    def _available_users(self) -> list[User]:
        return [user for user in self.users if user.name not in self.winner_names]

    def _fallback_applies(self, prize: Prize) -> bool:
        """True when the Cheng Ru Group protection must restrict this draw."""
        if _norm(prize.associated_drawer or "") != _norm(FALLBACK_DRAWER):
            return False
        if len(self.last_two_draw_results) < 2 or any(self.last_two_draw_results):
            return False
        return any(self._is_protected(user) for user in self._available_users())

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users that may win the prize in the current draw.

        Tiers are applied in order:
        1. Fallback (Cheng Ru Group only) when triggered for Ma Jiaqi.
        2. Special drawer Li Bin: only previous winners are excluded.
        3. Normal rule: previous winners excluded; members of avoidance
           groups are only drawn when no other member remains.
        """
        available = self._available_users()
        drawer = _norm(prize.associated_drawer or "")

        if self._fallback_applies(prize):
            return [user for user in available if self._is_protected(user)]

        if drawer == _norm(SPECIAL_DRAWER):
            return available

        avoid = {_norm(group) for group in prize.avoid_groups}
        preferred = [user for user in available if _norm(user.department) not in avoid]
        if preferred:
            return preferred
        return [user for user in available if _norm(user.department) in avoid]

    def draw_one(self, prize: Prize):
        """Draw one winner for the prize. Returns the User, or None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        fallback_used = self._fallback_applies(prize)
        winner = self._rng.choice(pool)
        self.winner_names.add(winner.name)
        self.result_manager.add_winner(winner, prize)

        drawer = _norm(prize.associated_drawer or "")
        if drawer in {_norm(name) for name in FALLBACK_TRIGGER_DRAWERS}:
            self.last_two_draw_results.append(self._is_protected(winner))
            del self.last_two_draw_results[:-2]

        if fallback_used:
            # The protection has been applied once; restart the observation window.
            self.last_two_draw_results.clear()
        return winner
