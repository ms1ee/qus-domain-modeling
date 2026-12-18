"""Lottery rule engine: eligibility filtering, special rules, fallback protection."""

import random
from typing import List, Optional, Set

from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager

CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"
CHENG_RU_GROUP = "Cheng Ru Group"


def _norm(text: Optional[str]) -> str:
    return (text or "").strip().casefold()


def is_cheng_ru_group(department: str) -> bool:
    return _norm(department) == _norm(CHENG_RU_GROUP)


def describe_rule(prize: Prize) -> str:
    """Human-readable description of the rules applied to a prize round."""
    parts = ["Excludes previous winners"]
    drawer = _norm(prize.associated_drawer)
    if drawer == _norm(LI_BIN):
        parts.append("special rule for Li Bin: avoidance groups are NOT applied")
    else:
        if prize.avoid_groups:
            parts.append("avoids groups: " + ", ".join(prize.avoid_groups))
        if drawer == _norm(MA_JIAQI):
            parts.append(
                "Cheng Ru Group protection: if neither of the last two draws by "
                "Chen Qixian/Jin Duo had Cheng Ru Group winners, only Cheng Ru Group "
                "members are eligible"
            )
    return "; ".join(parts)


class LotteryManager:
    """Runs eligibility checks and records winners while the lottery progresses."""

    def __init__(
        self,
        users: List[User],
        result_manager: Optional[ResultManager] = None,
        rng: Optional[random.Random] = None,
    ) -> None:
        self.users: List[User] = list(users)
        self.result_manager: ResultManager = result_manager or ResultManager()
        self.rng: random.Random = rng or random.Random()
        self.winner_names: Set[str] = set()
        # Results of the most recent draws by Chen Qixian / Jin Duo:
        # True means the round contained at least one Cheng Ru Group winner.
        self.last_two_draw_results: List[bool] = []
        self._round_has_cheng_ru = False

    def is_fallback_active(self) -> bool:
        """True when the last two draws both contained no Cheng Ru Group member."""
        return len(self.last_two_draw_results) >= 2 and not any(self.last_two_draw_results[-2:])

    def _get_eligible_pool(self, prize: Prize) -> List[User]:
        # Anti-duplication: previous winners are always excluded.
        pool = [u for u in self.users if _norm(u.name) not in self.winner_names]

        drawer = _norm(prize.associated_drawer)
        if drawer == _norm(LI_BIN):
            # Special rule: only previous winners are filtered.
            return pool

        if drawer == _norm(MA_JIAQI) and self.is_fallback_active():
            # Fallback protection: restricted to Cheng Ru Group, overriding avoidance groups.
            return [u for u in pool if is_cheng_ru_group(u.department)]

        avoid = {_norm(group) for group in prize.avoid_groups}
        return [u for u in pool if _norm(u.department) not in avoid]

    def eligible_count(self, prize: Prize) -> int:
        """Number of users currently eligible for the prize."""
        return len(self._get_eligible_pool(prize))

    def begin_round(self, prize: Prize) -> None:
        self._round_has_cheng_ru = False

    def draw_one(self, prize: Prize) -> Optional[User]:
        """Draw a single winner. Returns None when no eligible candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self.rng.choice(pool)
        key = _norm(user.name)
        if key in self.winner_names:
            raise RuntimeError(f"Duplicate winner detected: {user.name}")
        self.winner_names.add(key)
        self.result_manager.add_winner(user, prize)
        if is_cheng_ru_group(user.department):
            self._round_has_cheng_ru = True
        return user

    def end_round(self, prize: Prize) -> None:
        """Update fallback state after a round finishes (or is terminated)."""
        drawer = _norm(prize.associated_drawer)
        if drawer in (_norm(CHEN_QIXIAN), _norm(JIN_DUO)):
            self.last_two_draw_results.append(self._round_has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == _norm(MA_JIAQI):
            self.last_two_draw_results = []
        self._round_has_cheng_ru = False
