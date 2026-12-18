"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User

PROTECTED_GROUP = "Cheng Ru Group"
RELAXED_DRAWER = "Li Bin"
FALLBACK_DRAWER = "Ma Jiaqi"
FALLBACK_SOURCE_DRAWERS = ("Chen Qixian", "Jin Duo")


def _norm(value: str) -> str:
    return " ".join(str(value).split()).casefold()


class LotteryManager:
    """Applies lottery rules and draws winners for a fixed list of users."""

    def __init__(self, users: list[User], rng: random.Random | None = None) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self._rng = rng if rng is not None else random.Random()
        # Records, for the most recent draws by Chen Qixian / Jin Duo,
        # whether the round contained any "Cheng Ru Group" member.
        self.last_two_draw_results: list[bool] = []

    # ------------------------------------------------------------------ helpers
    def _is_protected(self, user: User) -> bool:
        return _norm(user.department) == _norm(PROTECTED_GROUP)

    @staticmethod
    def _is_relaxed(drawer: str | None) -> bool:
        return drawer is not None and _norm(drawer) == _norm(RELAXED_DRAWER)

    def _fallback_active(self, drawer: str | None) -> bool:
        """Fallback applies to Ma Jiaqi when the last two source draws had no protected winners."""
        if drawer is None or _norm(drawer) != _norm(FALLBACK_DRAWER):
            return False
        recent = self.last_two_draw_results[-2:]
        return len(recent) == 2 and not any(recent)

    def is_winner(self, user: User) -> bool:
        return user.name in self._winner_names

    # -------------------------------------------------------------- eligibility
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users eligible to win ``prize`` right now."""
        candidates = [user for user in self._users if user.name not in self._winner_names]
        drawer = prize.associated_drawer

        # Special rule: Li Bin's prizes use relaxed filtering (avoid groups ignored).
        if self._is_relaxed(drawer):
            return candidates

        # Fallback: force the pool to Cheng Ru Group, even if it is an avoidance group.
        if self._fallback_active(drawer):
            return [user for user in candidates if self._is_protected(user)]

        avoided = {_norm(group) for group in prize.avoid_groups}
        return [user for user in candidates if _norm(user.department) not in avoided]

    def describe_rule(self, prize: Prize) -> str:
        """Human-readable description of the rules applying to a prize round."""
        drawer = prize.associated_drawer
        parts = [f"Lottery person: {drawer or 'None'}"]
        if self._is_relaxed(drawer):
            parts.append("relaxed filtering (only previous winners are excluded)")
        elif self._fallback_active(drawer):
            parts.append(
                f"previous winners excluded; fallback protection active, only "
                f"{PROTECTED_GROUP} members are eligible (avoidance groups ignored)"
            )
        else:
            parts.append("previous winners excluded")
            if prize.avoid_groups:
                parts.append("avoided groups: " + ", ".join(prize.avoid_groups))
        return "Rule: " + "; ".join(parts)

    # ------------------------------------------------------------------ drawing
    def draw_one(self, prize: Prize) -> User | None:
        """Draw one eligible winner for ``prize``. Returns None if nobody is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_names.add(winner.name)
        return winner

    def finish_round(self, prize: Prize, winners: list[User]) -> None:
        """Record the outcome of a finished round for the fallback mechanism."""
        drawer = prize.associated_drawer
        if drawer is None or _norm(drawer) not in {_norm(d) for d in FALLBACK_SOURCE_DRAWERS}:
            return
        has_protected = any(self._is_protected(user) for user in winners)
        self.last_two_draw_results.append(bool(has_protected))
        self.last_two_draw_results = self.last_two_draw_results[-2:]
