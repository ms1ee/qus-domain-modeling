"""Lottery rule engine: eligibility filtering, special rules and draws."""

from __future__ import annotations

import random

from ..models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
)


class LotteryManager:
    """Applies lottery rules and draws winners."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        # Results of the most recent draws by Chen Qixian / Jin Duo:
        # True means that round contained at least one Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []
        self._round_winners: list[User] = []

    def _winner_names(self) -> set[str]:
        return {user.name for user in self.winners}

    def _is_cheng_ru_protection_active(self, prize: Prize) -> bool:
        """Protection triggers for Ma Jiaqi when the last two draws (Chen/Jin) had no Cheng Ru member."""
        return (
            prize.associated_drawer == MA_JIAQI
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        winner_names = self._winner_names()
        # Anti-duplication: previous winners are always excluded.
        pool = [user for user in self.users if user.name not in winner_names]

        # Special rule for Li Bin: relaxed filtering (avoidance groups are not applied).
        if prize.associated_drawer == LI_BIN:
            return pool

        # Cheng Ru group protection overrides avoidance groups.
        if self._is_cheng_ru_protection_active(prize):
            return [user for user in pool if user.department == CHENG_RU_GROUP]

        avoid = set(prize.avoid_groups)
        return [user for user in pool if user.department not in avoid]

    def eligible_count(self, prize: Prize) -> int:
        """Return how many users are currently eligible for the prize."""
        return len(self._get_eligible_pool(prize))

    def describe_rules(self, prize: Prize) -> str:
        """Return a human readable description of the rules applied to a prize."""
        parts = ["Previous winners are excluded"]
        drawer = prize.associated_drawer
        if drawer == LI_BIN:
            parts.append("relaxed rules for Li Bin (avoidance groups not applied)")
        elif self._is_cheng_ru_protection_active(prize):
            parts.append("Cheng Ru group protection active (only Cheng Ru group members eligible)")
        elif prize.avoid_groups:
            parts.append(f"avoidance groups excluded: {', '.join(prize.avoid_groups)}")
        if drawer:
            parts.append(f"lottery person: {drawer}")
        return "; ".join(parts) + "."

    def draw_winner(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if nobody is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self.winners.append(winner)
        self._round_winners.append(winner)
        return winner

    def finish_round(self, prize: Prize) -> None:
        """Close the current round and update the Cheng Ru protection state."""
        contains_cheng_ru = any(
            user.department == CHENG_RU_GROUP for user in self._round_winners
        )
        drawer = prize.associated_drawer
        if drawer in (CHEN_QIXIAN, JIN_DUO):
            self.last_two_draw_results.append(contains_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == MA_JIAQI:
            # Protection has been applied (or not); reset the consecutive-draw state.
            self.last_two_draw_results = []
        self._round_winners = []
