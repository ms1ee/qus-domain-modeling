"""Lottery rule engine: eligible pool calculation and winner drawing."""

import random

from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def _norm(text: str) -> str:
    return " ".join((text or "").split()).casefold()


def _is_person(name: str | None, target: str) -> bool:
    return name is not None and _norm(name) == _norm(target)


def is_cheng_ru(user: User) -> bool:
    """Return True if the user belongs to the Cheng Ru group."""
    return _norm(user.department) == _norm(CHENG_RU_GROUP)


class LotteryManager:
    """Runs lottery draws while enforcing all eligibility rules."""

    def __init__(self, users):
        self._users: list[User] = list(users)
        self._winner_keys: set[str] = set()
        self.result_manager = ResultManager()
        # Per-round Cheng Ru results for the Chen Qixian / Jin Duo lottery persons:
        # True means the round produced at least one Cheng Ru member.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    # ----- rule helpers -------------------------------------------------
    def _available_users(self) -> list[User]:
        return [u for u in self._users if _norm(u.name) not in self._winner_keys]

    def _fallback_active(self) -> bool:
        """Cheng Ru protection: two consecutive results with no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Compute the eligible candidates for the next draw of the given prize."""
        available = self._available_users()
        drawer = prize.associated_drawer

        # Special rule: Li Bin's prizes use relaxed filtering (avoid groups ignored).
        if _is_person(drawer, LI_BIN):
            return available

        # Fallback rule: Ma Jiaqi's pool is forced to Cheng Ru members when needed.
        if _is_person(drawer, MA_JIAQI) and self._fallback_active():
            protected = [u for u in available if is_cheng_ru(u)]
            if protected:
                return protected

        # Basic rule: exclude members of the prize's avoidance groups.
        avoid = {_norm(g) for g in prize.avoid_groups}
        return [u for u in available if _norm(u.department) not in avoid]

    # ----- public API ---------------------------------------------------
    def get_eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the eligible pool."""
        return self._get_eligible_pool(prize)

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applying to a prize round."""
        parts = []
        drawer = prize.associated_drawer
        parts.append(f"Lottery person: {drawer}" if drawer else "Lottery person: not specified")
        if _is_person(drawer, LI_BIN):
            parts.append("Relaxed rule: avoidance groups are ignored")
        elif prize.avoid_groups:
            parts.append("Avoid groups: " + ", ".join(prize.avoid_groups))
        else:
            parts.append("Avoid groups: none")
        if _is_person(drawer, MA_JIAQI) and self._fallback_active():
            parts.append("Cheng Ru protection active: only Cheng Ru Group members are eligible")
        parts.append("Previous winners are excluded")
        return "; ".join(parts)

    def has_candidates(self, prize: Prize) -> bool:
        return len(self._get_eligible_pool(prize)) > 0

    def draw_next(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no candidate is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_keys.add(_norm(user.name))
        self.result_manager.add_winner(user, prize)
        return user

    def complete_round(self, prize: Prize, round_winners) -> None:
        """Record the outcome of a finished round for the Cheng Ru fallback rule."""
        if _is_person(prize.associated_drawer, CHEN_QIXIAN) or _is_person(
            prize.associated_drawer, JIN_DUO
        ):
            has_cheng_ru = any(is_cheng_ru(u) for u in round_winners)
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
