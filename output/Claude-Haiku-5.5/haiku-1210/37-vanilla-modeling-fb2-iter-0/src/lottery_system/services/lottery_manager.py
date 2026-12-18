"""Lottery rule engine and draw execution."""

import random

from lottery_system.constants import CHEN_QIXIAN, CHENG_RU_GROUP, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager, Winner


def _norm(text: str | None) -> str:
    return (text or "").strip().casefold()


class LotteryManager:
    """Applies the lottery rules and performs draws."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self.result_manager = ResultManager()
        # Results (True = a Cheng Ru Group member won) of the most recent
        # rounds run by Chen Qixian or Jin Duo; keeps at most two entries.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.SystemRandom()

    def _winner_names(self) -> set[str]:
        return {_norm(w.user.name) for w in self.result_manager.get_all_winners()}

    def _fallback_active(self) -> bool:
        """True if the last two Chen Qixian/Jin Duo results both had no Cheng Ru Group winner."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the participants who may win the given prize right now."""
        winners = self._winner_names()
        base = [u for u in self._users if _norm(u.name) not in winners]

        drawer = _norm(prize.associated_drawer)
        if drawer == _norm(LI_BIN):
            return base

        if drawer == _norm(MA_JIAQI) and self._fallback_active():
            return [u for u in base if _norm(u.department) == _norm(CHENG_RU_GROUP)]

        avoid = {_norm(g) for g in prize.avoid_groups}
        return [u for u in base if _norm(u.department) not in avoid]

    def describe_rule(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        drawer = _norm(prize.associated_drawer)
        if drawer == _norm(LI_BIN):
            return "Only previous winners are excluded (Li Bin special rule: avoidance groups not applied)"

        parts = ["Previous winners are excluded"]
        if prize.avoid_groups:
            parts.append(f"avoidance groups excluded: {', '.join(prize.avoid_groups)}")
        if drawer == _norm(MA_JIAQI):
            if self._fallback_active():
                return "Fallback active: pool limited to Cheng Ru Group members (previous winners excluded)"
            parts.append(
                "Fallback: if neither of the last two Chen Qixian/Jin Duo rounds had a "
                "Cheng Ru Group winner, pool is limited to Cheng Ru Group"
            )
        return "; ".join(parts)

    def draw_one(self, prize: Prize) -> Winner | None:
        """Draw a single winner for the prize. Returns None if no eligible participant remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        return self.result_manager.add_winner(user, prize)

    def complete_round(self, prize: Prize, round_winners: list[Winner]) -> None:
        """Update fallback state after a round finishes."""
        drawer = _norm(prize.associated_drawer)
        if drawer in (_norm(CHEN_QIXIAN), _norm(JIN_DUO)):
            hit = any(_norm(w.user.department) == _norm(CHENG_RU_GROUP) for w in round_winners)
            self.last_two_draw_results.append(hit)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
