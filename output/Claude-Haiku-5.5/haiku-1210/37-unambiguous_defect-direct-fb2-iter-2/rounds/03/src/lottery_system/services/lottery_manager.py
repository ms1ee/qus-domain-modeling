"""Lottery rule engine and draw logic."""

import random

from lottery_system.constants import (
    CHENG_RU_GROUP,
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    normalize_text,
)
from lottery_system.models import Prize, User


class LotteryManager:
    """Runs draws while enforcing the lottery rules.

    Rules:
    - Basic filtering: exclude previous winners and the prize's avoid groups.
    - Special person rule: when the associated drawer is "Li Bin", avoid groups
      are relaxed (only previous winners are excluded).
    - Cheng Ru fallback: if the last two draws by Chen Qixian / Jin Duo both
      contained no Cheng Ru Group member, the prize drawn by Ma Jiaqi is limited
      to Cheng Ru Group members (overriding avoid groups).
    - Anti-duplication: a person can win at most once across all prizes.
    """

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winner_names: set[str] = set()
        # Records whether each of the most recent draws by Chen Qixian / Jin Duo
        # contained a Cheng Ru Group member (at most the last two entries).
        self.last_two_draw_results: list[bool] = []

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return normalize_text(user.department) == normalize_text(CHENG_RU_GROUP)

    @staticmethod
    def _drawer_is(prize: Prize, person: str) -> bool:
        return (
            prize.associated_drawer is not None
            and normalize_text(prize.associated_drawer) == normalize_text(person)
        )

    def _is_winner(self, user: User) -> bool:
        return normalize_text(user.name) in self.winner_names

    def _fallback_active(self) -> bool:
        return len(self.last_two_draw_results) >= 2 and not any(
            self.last_two_draw_results[-2:]
        )

    # ------------------------------------------------------------- rule engine
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users eligible to win the given prize right now."""
        available = [user for user in self.users if not self._is_winner(user)]

        # Cheng Ru group protection for Ma Jiaqi's prize.
        if self._drawer_is(prize, MA_JIAQI) and self._fallback_active():
            cheng_ru_pool = [user for user in available if self._is_cheng_ru(user)]
            if cheng_ru_pool:
                return cheng_ru_pool
            # No Cheng Ru members left: fall back to the normal filtering below.

        # Relaxed rules for Li Bin: avoid groups are not applied.
        if self._drawer_is(prize, LI_BIN):
            return available

        # Basic filtering: exclude avoid groups.
        avoid = {normalize_text(group) for group in prize.avoid_groups}
        return [
            user for user in available if normalize_text(user.department) not in avoid
        ]

    def rule_description(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        parts: list[str] = []
        if self._drawer_is(prize, LI_BIN):
            parts.append(
                "Special rule (Li Bin): relaxed filtering, avoid groups are not applied."
            )
        elif self._drawer_is(prize, MA_JIAQI):
            status = "ACTIVE" if self._fallback_active() else "inactive"
            parts.append(
                "Cheng Ru protection for Ma Jiaqi "
                f"({status}): if the last two draws of Chen Qixian and Jin Duo both "
                f"had no {CHENG_RU_GROUP} winners, only {CHENG_RU_GROUP} members "
                "are eligible."
            )
        else:
            parts.append("Previous winners are excluded.")

        if prize.avoid_groups and not self._drawer_is(prize, LI_BIN):
            parts.append("Avoided groups: " + ", ".join(prize.avoid_groups) + ".")

        if prize.associated_drawer:
            parts.append(f"Associated lottery person: {prize.associated_drawer}.")
        return " ".join(parts)

    # --------------------------------------------------------------- drawing
    def draw(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self.winner_names.add(normalize_text(winner.name))
        self._update_draw_state(prize, winner)
        return winner

    def _update_draw_state(self, prize: Prize, winner: User) -> None:
        if self._drawer_is(prize, CHEN_QIXIAN) or self._drawer_is(prize, JIN_DUO):
            self.last_two_draw_results.append(self._is_cheng_ru(winner))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif self._drawer_is(prize, MA_JIAQI):
            # Ma Jiaqi's draw consumes the protection window.
            self.last_two_draw_results = []
