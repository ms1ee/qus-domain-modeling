"""Lottery rule engine: eligibility filtering, special rules and fallback."""

import random

from lottery_system.constants import (
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    PROTECTED_GROUP,
)
from lottery_system.models import Prize, User
from lottery_system.utils import is_protected_group, norm


class LotteryManager:
    """Performs draws while enforcing the lottery rules.

    Rules:
    - Previous winners are always excluded (anti-duplication).
    - Members of a prize's avoidance groups are drawn only after other members.
    - Lottery person Li Bin: only previous winners are excluded.
    - Fallback: if the last two draws of Chen Qixian / Jin Duo both contained no
      protected-group member, Ma Jiaqi's draw is limited to protected-group members.
    """

    def __init__(self, users):
        self.users: list[User] = list(users)
        self._winner_keys: set[str] = set()
        # Protected-group flags of the most recent draws by Chen Qixian / Jin Duo.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    # ---------------------------------------------------------------- helpers
    def _remaining(self) -> list[User]:
        return [u for u in self.users if norm(u.name) not in self._winner_keys]

    def _fallback_triggered(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    @staticmethod
    def _drawer_key(prize: Prize):
        return norm(prize.associated_drawer) if prize.associated_drawer else None

    # ------------------------------------------------------------ rule engine
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users that may be drawn for this prize in the current draw."""
        remaining = self._remaining()
        drawer = self._drawer_key(prize)

        # Fallback mechanism: Ma Jiaqi is restricted to protected-group members.
        if drawer == norm(MA_JIAQI) and self._fallback_triggered():
            protected = [u for u in remaining if is_protected_group(u.department)]
            if protected:
                return protected
            # No protected-group member remains: standard rules apply.

        # Special rule: Li Bin only filters previous winners.
        if drawer == norm(LI_BIN):
            return remaining

        avoid = {norm(g) for g in prize.avoid_groups}
        primary = [u for u in remaining if norm(u.department) not in avoid]
        if primary:
            return primary
        # Only avoidance-group members remain: they are drawn last.
        return remaining

    def describe_rules(self, prize: Prize) -> str:
        """Return a human-readable description of the rules for this prize."""
        drawer = self._drawer_key(prize)
        parts: list[str] = []
        if prize.associated_drawer:
            parts.append(f"Lottery person: {prize.associated_drawer}.")
        if drawer == norm(LI_BIN):
            parts.append("Only previous winners are excluded; avoidance groups are not applied.")
        else:
            parts.append("Previous winners are excluded.")
            if prize.avoid_groups:
                parts.append(
                    "Members of avoidance groups ("
                    + ", ".join(prize.avoid_groups)
                    + ") are drawn only after other members."
                )
        if drawer == norm(MA_JIAQI):
            parts.append(
                f"Fallback: if the last two draws of {CHEN_QIXIAN} and {JIN_DUO} both "
                f"missed the {PROTECTED_GROUP}, draws are limited to {PROTECTED_GROUP} members."
            )
        return " ".join(parts)

    # ------------------------------------------------------------------ draw
    def draw(self, prize: Prize):
        """Draw one winner for the prize. Returns User, or None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self._winner_keys.add(norm(winner.name))

        drawer = self._drawer_key(prize)
        if drawer in (norm(CHEN_QIXIAN), norm(JIN_DUO)):
            self.last_two_draw_results.append(is_protected_group(winner.department))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner
