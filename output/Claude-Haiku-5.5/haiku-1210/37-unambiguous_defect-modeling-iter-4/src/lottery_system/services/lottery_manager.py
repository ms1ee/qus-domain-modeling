"""Lottery rule engine: eligibility filtering, special rules and fallback."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def _norm(value):
    if value is None:
        return None
    text = str(value).strip().casefold()
    return text or None


class LotteryManager:
    """Draws winners while enforcing all lottery rules."""

    def __init__(self, users):
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        # Results of the most recent draws by Chen Qixian / Jin Duo:
        # True means the round contained at least one Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []

    # ----- rule helpers -------------------------------------------------
    @staticmethod
    def _is_cheng_ru(user: User) -> bool:
        return _norm(user.department) == _norm(CHENG_RU_GROUP)

    def is_fallback_active(self, prize: Prize) -> bool:
        """Cheng Ru fallback: Ma Jiaqi's pool is restricted to Cheng Ru members
        when the last two lottery persons' results contain no Cheng Ru member."""
        return (
            _norm(prize.associated_drawer) == _norm(MA_JIAQI)
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        pool = [u for u in self._users if u.name not in self._winner_names]

        if self.is_fallback_active(prize):
            return [u for u in pool if self._is_cheng_ru(u)]

        drawer = _norm(prize.associated_drawer)
        if drawer == _norm(LI_BIN):
            # Relaxed filtering: avoidance groups are not applied.
            return pool

        avoid = {_norm(g) for g in prize.avoid_groups if _norm(g)}
        return [u for u in pool if _norm(u.department) not in avoid]

    def has_eligible(self, prize: Prize) -> bool:
        return bool(self._get_eligible_pool(prize))

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for prize. Returns None when no candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._winner_names.add(winner.name)
        return winner

    def finish_round(self, prize: Prize, winners: list[User]) -> None:
        """Update fallback state after a round has ended."""
        drawer = _norm(prize.associated_drawer)
        if drawer in (_norm(CHEN_QIXIAN), _norm(JIN_DUO)):
            won_cheng_ru = any(self._is_cheng_ru(u) for u in winners)
            self.last_two_draw_results.append(won_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == _norm(MA_JIAQI):
            self.last_two_draw_results = []

    def describe_rule(self, prize: Prize) -> str:
        parts = ["Previous winners are excluded"]
        drawer = _norm(prize.associated_drawer)
        if drawer == _norm(LI_BIN):
            parts.append("Relaxed filtering for Li Bin (avoidance groups not applied)")
        elif prize.avoid_groups:
            parts.append("Avoided groups: " + ", ".join(prize.avoid_groups))
        else:
            parts.append("No avoidance groups")

        if prize.associated_drawer:
            parts.append(f"Lottery person: {prize.associated_drawer}")
        else:
            parts.append("No specific lottery person")

        if drawer == _norm(MA_JIAQI):
            status = "ACTIVE" if self.is_fallback_active(prize) else "inactive"
            parts.append(
                f"Cheng Ru group protection {status} (pool limited to "
                f"{CHENG_RU_GROUP} members when the last two lottery persons "
                f"had no Cheng Ru winners)"
            )
        return "; ".join(parts)
