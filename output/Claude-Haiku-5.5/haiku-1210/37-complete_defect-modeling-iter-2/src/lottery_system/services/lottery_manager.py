"""Lottery rule engine: eligibility pools, fallback protection and drawing."""

import random

from lottery_system.models import Prize, User
from lottery_system.utils import normalize

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
FALLBACK_TRIGGER_PERSONS = ("chen qixian", "jin duo")
FALLBACK_TARGET_PERSON = "ma jiaqi"


class LotteryManager:
    """Performs lottery draws while applying all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        self._winner_keys: set[str] = set()
        # Results (True = winner is a Cheng Ru Group member) of the most recent
        # draws made by the trigger lottery persons (Chen Qixian, Jin Duo).
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    # ------------------------------------------------------------------ helpers
    def is_winner(self, user: User) -> bool:
        return normalize(user.name) in self._winner_keys

    def _drawer_key(self, prize: Prize) -> str:
        return normalize(prize.associated_drawer or "")

    def _is_li_bin(self, prize: Prize) -> bool:
        return self._drawer_key(prize) == normalize(LI_BIN)

    def _applies_fallback(self, prize: Prize) -> bool:
        """Fallback applies when Ma Jiaqi draws and the last two trigger draws had no Cheng Ru member."""
        return (
            self._drawer_key(prize) == FALLBACK_TARGET_PERSON
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _record_winner(self, user: User) -> None:
        self.winners.append(user)
        self._winner_keys.add(normalize(user.name))

    # -------------------------------------------------------------- rule engine
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        available = [u for u in self.users if not self.is_winner(u)]

        if self._applies_fallback(prize):
            protected = [
                u for u in available if normalize(u.department) == normalize(CHENG_RU_GROUP)
            ]
            if protected:
                return protected  # overrides avoidance groups

        if self._is_li_bin(prize):
            return available  # only previous winners are filtered

        avoid = {normalize(g) for g in prize.avoid_groups}
        return [u for u in available if normalize(u.department) not in avoid]

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules that apply to a prize round."""
        parts: list[str] = []
        if prize.associated_drawer:
            parts.append(f"Lottery person: {prize.associated_drawer}")
        if self._is_li_bin(prize):
            parts.append("Only previous winners are excluded (avoidance groups not applied)")
        elif prize.avoid_groups:
            parts.append("Previous winners excluded; avoids groups: " + ", ".join(prize.avoid_groups))
        else:
            parts.append("Only previous winners are excluded")
        if self._applies_fallback(prize):
            parts.append(
                "Cheng Ru Group protection active: only Cheng Ru Group members are eligible"
            )
        return "; ".join(parts)

    # ------------------------------------------------------------------ drawing
    def draw(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible candidate exists."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = self._rng.choice(pool)
        self._record_winner(winner)

        drawer = self._drawer_key(prize)
        if drawer in FALLBACK_TRIGGER_PERSONS:
            is_cheng_ru = normalize(winner.department) == normalize(CHENG_RU_GROUP)
            self.last_two_draw_results.append(is_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner
