"""Lottery rule engine: eligibility filtering, special rules and fallback protection."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User, normalize_group

SPECIAL_DRAWER = "Li Bin"
GROUP_CHECK_DRAWERS = ("Chen Qixian", "Jin Duo")
FALLBACK_DRAWER = "Ma Jiaqi"
PROTECTED_GROUP = "Cheng Ru group"


def _norm(text: str | None) -> str:
    return normalize_group(text)


def describe_rule(prize: Prize) -> str:
    """Human-readable description of the rules applied to a prize round."""
    parts = ["previous winners are excluded"]
    drawer = _norm(prize.associated_drawer)
    if drawer == _norm(SPECIAL_DRAWER):
        parts.append("special rule: avoidance groups are not applied")
    else:
        if prize.avoid_groups:
            parts.append(
                "avoidance groups are drawn last: " + ", ".join(prize.avoid_groups)
            )
        if drawer == _norm(FALLBACK_DRAWER):
            parts.append("Cheng Ru group protection may apply")
    if prize.associated_drawer:
        parts.insert(0, f"lottery person: {prize.associated_drawer}")
    return "; ".join(parts)


class LotteryManager:
    """Runs draws while enforcing the lottery rules."""

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        self._winner_keys: set[str] = set()
        # Results (True = contained Cheng Ru group member) of the last two
        # draws by Chen Qixian / Jin Duo.
        self.last_two_draw_results: list[bool] = []
        self._rng = rng or random.Random()

    # ----- helpers -------------------------------------------------------

    @staticmethod
    def _user_key(user: User) -> str:
        return " ".join(user.name.split()).casefold()

    def is_winner(self, user: User) -> bool:
        return self._user_key(user) in self._winner_keys

    def _available(self) -> list[User]:
        return [u for u in self.users if not self.is_winner(u)]

    @staticmethod
    def _is_protected(user: User) -> bool:
        return _norm(user.department) == _norm(PROTECTED_GROUP)

    def _fallback_active(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(
            self.last_two_draw_results
        )

    # ----- rule engine ---------------------------------------------------

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users that may be drawn for this prize right now.

        1. Previous winners are always excluded.
        2. Li Bin special rule: only previous winners are excluded.
        3. Cheng Ru fallback: when Chen Qixian and Jin Duo's last two draws had
           no Cheng Ru member, Ma Jiaqi's pool is forced to Cheng Ru members.
        4. Otherwise members of avoidance groups are only drawn after all other
           eligible members.
        """
        available = self._available()
        drawer = _norm(prize.associated_drawer)

        if drawer == _norm(SPECIAL_DRAWER):
            return available

        if drawer == _norm(FALLBACK_DRAWER) and self._fallback_active():
            protected = [u for u in available if self._is_protected(u)]
            if protected:
                return protected

        avoid = {_norm(g) for g in prize.avoid_groups}
        primary = [u for u in available if _norm(u.department) not in avoid]
        if primary:
            return primary
        return [u for u in available if _norm(u.department) in avoid]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if nobody is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self.winners.append(winner)
        self._winner_keys.add(self._user_key(winner))
        return winner

    def finish_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Update fallback state after a round has finished."""
        drawer = _norm(prize.associated_drawer)
        if drawer in tuple(_norm(d) for d in GROUP_CHECK_DRAWERS):
            has_protected = any(self._is_protected(u) for u in round_winners)
            self.last_two_draw_results.append(has_protected)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
