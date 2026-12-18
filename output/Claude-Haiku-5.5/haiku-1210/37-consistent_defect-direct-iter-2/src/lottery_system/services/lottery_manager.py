"""Lottery rule engine: eligibility filtering, special rules and fallback protection."""
from __future__ import annotations

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    normalize,
)


class LotteryManager:
    """Draws winners while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_keys: set[str] = set()
        # Results of the most recent draws by Chen Qixian / Jin Duo:
        # True if the winner belonged to the Cheng Ru group.
        self.last_two_draw_results: list[bool] = []

    # ----- helpers -------------------------------------------------------

    @staticmethod
    def _is_drawer(prize: Prize, drawer: str) -> bool:
        return prize.associated_drawer is not None and normalize(
            prize.associated_drawer
        ) == normalize(drawer)

    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return normalize(user.department) == normalize(CHENG_RU_GROUP)

    def _is_winner(self, user: User) -> bool:
        return normalize(user.name) in self._winner_keys

    def _available(self) -> list[User]:
        return [user for user in self._users if not self._is_winner(user)]

    def _protection_active(self) -> bool:
        """Cheng Ru protection triggers when the last two results contain no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(
            self.last_two_draw_results
        )

    # ----- rule engine ---------------------------------------------------

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the effective pool of users that can be drawn for this prize.

        Rules:
        - Previous winners are always excluded.
        - Lottery person Li Bin: avoidance groups are not applied.
        - Lottery person Ma Jiaqi with Cheng Ru protection active: the pool is
          limited to Cheng Ru group members (overrides avoidance groups). If no
          Cheng Ru member remains, the normal rules apply.
        - Otherwise, members of the prize's avoidance groups are only eligible
          after all other eligible members have been exhausted.
        """
        available = self._available()

        if self._is_drawer(prize, MA_JIAQI) and self._protection_active():
            protected = [user for user in available if self._is_cheng_ru(user)]
            if protected:
                return protected

        if self._is_drawer(prize, LI_BIN):
            return available

        avoid = {normalize(group) for group in prize.avoid_groups}
        primary = [user for user in available if normalize(user.department) not in avoid]
        if primary:
            return primary
        # Only avoidance-group members remain: they are drawn last.
        return available

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applying to a prize round."""
        rules: list[str] = []
        if prize.associated_drawer:
            rules.append(f"Lottery person: {prize.associated_drawer}.")
        rules.append("Previous winners are excluded.")

        if self._is_drawer(prize, LI_BIN):
            rules.append("Special rule for Li Bin: avoidance groups are not applied.")
        elif prize.avoid_groups:
            rules.append(
                "Avoidance groups (drawn only after other members): "
                + ", ".join(prize.avoid_groups)
                + "."
            )

        if self._is_drawer(prize, MA_JIAQI):
            if self._protection_active():
                rules.append(
                    "Cheng Ru group protection triggered: only Cheng Ru group members are eligible."
                )
            else:
                rules.append("Cheng Ru group protection: not triggered.")
        return " ".join(rules)

    def draw(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible participant remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = random.choice(pool)
        self._winner_keys.add(normalize(winner.name))

        if self._is_drawer(prize, MA_JIAQI):
            # The protection has been applied; reset the tracking window.
            self.last_two_draw_results.clear()
        elif self._is_drawer(prize, CHEN_QIXIAN) or self._is_drawer(prize, JIN_DUO):
            self.last_two_draw_results.append(self._is_cheng_ru(winner))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner
