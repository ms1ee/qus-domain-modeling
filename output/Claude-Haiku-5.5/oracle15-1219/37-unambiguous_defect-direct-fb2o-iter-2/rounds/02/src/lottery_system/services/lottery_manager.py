"""Lottery rule engine: eligibility filtering, special rules and fallback."""

import random

from lottery_system.models import (
    CHENG_RU_GROUP,
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
)


def _norm(text) -> str:
    return " ".join(str(text or "").split()).lower()


def _is_cheng_ru(user: User) -> bool:
    """True if the user belongs to the Cheng Ru group (case-insensitive match)."""
    return "cheng ru" in _norm(user.department)


def _is_drawer(prize: Prize, drawer: str) -> bool:
    return _norm(prize.associated_drawer) == _norm(drawer)


class LotteryManager:
    """Performs draws while enforcing all lottery rules."""

    def __init__(self, users):
        self._users: list[User] = list(users)
        self._winners: list[User] = []
        self._winner_names: set[str] = set()
        # Cheng Ru group membership of the last two draws by Chen Qixian / Jin Duo.
        # True means that draw produced a Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []

    @property
    def winners(self):
        """Winners in drawing order (a copy)."""
        return list(self._winners)

    # ------------------------------------------------------------------
    # Rule helpers
    # ------------------------------------------------------------------
    def _cheng_ru_protection_active(self, prize: Prize) -> bool:
        """Fallback: two consecutive Chen/Jin draws had no Cheng Ru member,
        so Ma Jiaqi's prize pool is limited to Cheng Ru group members."""
        if not _is_drawer(prize, MA_JIAQI):
            return False
        if len(self.last_two_draw_results) != 2 or any(self.last_two_draw_results):
            return False
        return any(
            _is_cheng_ru(u) and u.name not in self._winner_names
            for u in self._users
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [u for u in self._users if u.name not in self._winner_names]

        # Cheng Ru group protection overrides avoidance groups.
        if self._cheng_ru_protection_active(prize):
            return [u for u in available if _is_cheng_ru(u)]

        # Special rule: Li Bin's prizes use relaxed filtering (no avoidance groups).
        if _is_drawer(prize, LI_BIN):
            return available

        # Basic filtering: exclude previous winners and avoidance groups.
        avoid = {_norm(g) for g in prize.avoid_groups}
        return [u for u in available if _norm(u.department) not in avoid]

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        rules = ["previous winners excluded"]
        if _is_drawer(prize, LI_BIN):
            rules.append("relaxed rules for Li Bin (avoidance groups not applied)")
        elif prize.avoid_groups:
            rules.append("avoid groups: " + ", ".join(prize.avoid_groups))
        if self._cheng_ru_protection_active(prize):
            rules.append("Cheng Ru Group protection active (only Cheng Ru Group members eligible)")
        return "; ".join(rules)

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def draw_one(self, prize: Prize):
        """Draw one winner for the prize. Returns User, or None if no candidate."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = random.choice(pool)
        self._winners.append(winner)
        self._winner_names.add(winner.name)

        if _is_drawer(prize, CHEN_QIXIAN) or _is_drawer(prize, JIN_DUO):
            self.last_two_draw_results.append(_is_cheng_ru(winner))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner

    def finish_round(self, prize: Prize):
        """Called at the end of a prize round.

        The PRD defines no reset of the Chen Qixian / Jin Duo result window,
        so the recorded results are kept as they are.
        """
        return None
