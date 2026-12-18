"""Lottery rule engine: eligibility filtering, special rules, fallback and draws."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User


class LotteryManager:
    """Draws winners while enforcing all lottery rules."""

    SPECIAL_DRAWER = "Li Bin"
    FALLBACK_DRAWER = "Ma Jiaqi"
    FALLBACK_TRIGGER_DRAWERS = ("Chen Qixian", "Jin Duo")
    PROTECTED_GROUP = "Cheng Ru Group"

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self.users: list[User] = list(users)
        self._rng = rng if rng is not None else random.Random()
        self.winners: list[User] = []
        self._winner_names: set[str] = set()
        # Protection outcome for the last two rounds of the trigger lottery persons
        # (True = the round produced at least one Cheng Ru group member).
        self.last_two_draw_results: list[bool] = []

    # ----------------------------------------------------------- helpers
    @staticmethod
    def _norm(value: str | None) -> str:
        return (value or "").strip().casefold()

    def is_winner(self, user: User) -> bool:
        return self._norm(user.name) in self._winner_names

    def is_protected(self, user: User) -> bool:
        return self._norm(user.department) == self._norm(self.PROTECTED_GROUP)

    def is_fallback_active(self) -> bool:
        """Fallback triggers when two consecutive trigger results have no protected-group winner."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    # ----------------------------------------------------------- rules
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return participants who may win ``prize`` right now."""
        available = [u for u in self.users if not self.is_winner(u)]
        drawer = self._norm(prize.associated_drawer)

        # Special rule: Li Bin only filters previous winners.
        if drawer == self._norm(self.SPECIAL_DRAWER):
            return available

        # Fallback (Cheng Ru group protection): overrides avoidance groups.
        if drawer == self._norm(self.FALLBACK_DRAWER) and self.is_fallback_active():
            return [u for u in available if self.is_protected(u)]

        avoid = {self._norm(group) for group in (prize.avoid_groups or [])}
        return [u for u in available if self._norm(u.department) not in avoid]

    def describe_rule(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        parts = ["previous winners excluded"]
        drawer = self._norm(prize.associated_drawer)
        if drawer == self._norm(self.SPECIAL_DRAWER):
            parts.append("special rule for Li Bin: avoidance groups not applied")
        else:
            if prize.avoid_groups:
                parts.append("avoidance groups: " + ", ".join(prize.avoid_groups))
            else:
                parts.append("no avoidance groups")
            if drawer == self._norm(self.FALLBACK_DRAWER) and self.is_fallback_active():
                parts.append(f"{self.PROTECTED_GROUP} protection active: only its members are eligible")
        if prize.associated_drawer:
            parts.append(f"associated lottery person: {prize.associated_drawer}")
        return "; ".join(parts)

    # ----------------------------------------------------------- draws
    def draw_one(self, prize: Prize) -> User | None:
        """Draw one eligible winner at random. Returns None if the pool is empty."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self.winners.append(winner)
        self._winner_names.add(self._norm(winner.name))
        return winner

    def record_round_result(self, prize: Prize, round_winners: list[User]) -> None:
        """Record the outcome of a completed round for the fallback mechanism."""
        triggers = {self._norm(name) for name in self.FALLBACK_TRIGGER_DRAWERS}
        if self._norm(prize.associated_drawer) in triggers:
            self.last_two_draw_results.append(any(self.is_protected(u) for u in round_winners))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
