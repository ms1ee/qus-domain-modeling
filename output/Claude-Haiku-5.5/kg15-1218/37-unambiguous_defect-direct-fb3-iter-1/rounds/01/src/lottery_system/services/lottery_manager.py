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


def _norm(value: str | None) -> str:
    return (value or "").strip().casefold()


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
        if _norm(prize.associated_drawer) != _norm(MA_JIAQI):
            return False
        recent = list(self.last_two_draw_results)[-2:]
        return len(recent) == 2 and not any(recent)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        candidates = [u for u in self.users if u.name not in self._winner_names]
        if self.is_fallback_active(prize):
            # Forced restriction to Cheng Ru group, overriding avoidance groups.
            return [u for u in candidates if _norm(u.department) == _norm(CHENG_RU_GROUP)]
        if _norm(prize.associated_drawer) == _norm(LI_BIN):
            # Relaxed rule: avoidance groups are ignored, previous winners still excluded.
            return candidates
        avoided = {_norm(g) for g in prize.avoid_groups}
        return [u for u in candidates if _norm(u.department) not in avoided]

    def describe_rules(self, prize: Prize) -> list[str]:
        """Human-readable description of the rules applied to a prize round."""
        rules = ["Previous winners are excluded."]
        if self.is_fallback_active(prize):
            rules.append(
                "Cheng Ru Group protection: only Cheng Ru Group members are eligible "
                "(avoidance groups are overridden)."
            )
        elif _norm(prize.associated_drawer) == _norm(LI_BIN):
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
        drawer = _norm(prize.associated_drawer)
        if drawer in (_norm(CHEN_QIXIAN), _norm(JIN_DUO)):
            has_cheng_ru = any(
                _norm(u.department) == _norm(CHENG_RU_GROUP) for u in round_winners
            )
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
