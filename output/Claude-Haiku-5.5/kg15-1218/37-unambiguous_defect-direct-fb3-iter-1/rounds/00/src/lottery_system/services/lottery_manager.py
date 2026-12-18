"""Lottery rule engine."""

import random

from lottery_system.constants import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
)
from lottery_system.models import Prize, User


class LotteryManager:
    """Draws winners while enforcing filtering and fallback rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        self._winner_names: set[str] = set()
        # Whether each of the latest two drawer rounds (Chen Qixian / Jin Duo)
        # produced at least one Cheng Ru Group member. Keeps at most two entries.
        self.last_two_draw_results: list[bool] = []

    def is_fallback_active(self, prize: Prize) -> bool:
        """Cheng Ru group protection: applies to Ma Jiaqi's prize when neither of
        the last two drawer results (Chen Qixian, Jin Duo) contained Cheng Ru members."""
        return (
            prize.associated_drawer == MA_JIAQI
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        candidates = [u for u in self.users if u.name not in self._winner_names]
        if self.is_fallback_active(prize):
            # Forced restriction to Cheng Ru group, overriding avoidance groups.
            return [u for u in candidates if u.department == CHENG_RU_GROUP]
        if prize.associated_drawer == LI_BIN:
            # Relaxed rule: avoidance groups are ignored, previous winners still excluded.
            return candidates
        return [u for u in candidates if u.department not in prize.avoid_groups]

    def describe_rules(self, prize: Prize) -> list[str]:
        """Human-readable description of the rules applied to a prize round."""
        rules = ["Previous winners are excluded."]
        if self.is_fallback_active(prize):
            rules.append(
                "Cheng Ru Group protection: only Cheng Ru Group members are eligible "
                "(avoidance groups are overridden)."
            )
        elif prize.associated_drawer == LI_BIN:
            rules.append("Special rule for Li Bin: avoidance groups are relaxed.")
        elif prize.avoid_groups:
            rules.append("Avoidance groups excluded: " + ", ".join(prize.avoid_groups))
        else:
            rules.append("No avoidance groups.")
        return rules

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible candidate exists."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._winner_names.add(winner.name)
        self.winners.append(winner)
        return winner

    def finish_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Record the outcome of a finished (or terminated) round."""
        if prize.associated_drawer in (CHEN_QIXIAN, JIN_DUO):
            has_cheng_ru = any(u.department == CHENG_RU_GROUP for u in round_winners)
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
