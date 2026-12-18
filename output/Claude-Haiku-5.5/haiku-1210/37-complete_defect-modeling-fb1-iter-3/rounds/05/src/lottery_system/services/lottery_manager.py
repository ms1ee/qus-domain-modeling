"""Lottery rule engine: eligibility pools, special rules and fallback protection."""

import random

from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager, Winner

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def _same_text(first: str | None, second: str | None) -> bool:
    if first is None or second is None:
        return False
    return first.strip().casefold() == second.strip().casefold()


class LotteryManager:
    """Applies lottery rules and tracks winners in real time."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        self.winner_names: set[str] = set()
        # Results of the most recent draws by Chen Qixian / Jin Duo:
        # True if the drawn winner belongs to the Cheng Ru group.
        self.last_two_draw_results: list[bool] = []

    # ---------------------------------------------------------- rule helpers
    def _is_li_bin_prize(self, prize: Prize) -> bool:
        return _same_text(prize.associated_drawer, LI_BIN)

    def _is_ma_jiaqi_prize(self, prize: Prize) -> bool:
        return _same_text(prize.associated_drawer, MA_JIAQI)

    def _is_chen_or_jin_prize(self, prize: Prize) -> bool:
        return _same_text(prize.associated_drawer, CHEN_QIXIAN) or _same_text(
            prize.associated_drawer, JIN_DUO
        )

    def _all_winner_names(self) -> set[str]:
        names = set(self.winner_names)
        names.update(winner.user.name for winner in self.result_manager.get_all_winners())
        return names

    def is_cheng_ru_fallback_active(self, prize: Prize) -> bool:
        """Fallback applies to Ma Jiaqi's prize when neither of the last two
        Chen Qixian / Jin Duo draws produced a Cheng Ru group member."""
        return (
            self._is_ma_jiaqi_prize(prize)
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        # Basic rule: exclude every previous winner (regardless of prize type).
        winners = self._all_winner_names()
        pool = [user for user in self.users if user.name not in winners]
        # Special rule: Li Bin's prizes only exclude previous winners.
        if self._is_li_bin_prize(prize):
            return pool
        # Fallback: limit the pool to Cheng Ru group, overriding avoidance groups.
        if self.is_cheng_ru_fallback_active(prize):
            return [user for user in pool if _same_text(user.department, CHENG_RU_GROUP)]
        # Default: apply avoidance groups.
        avoided = {group.strip().casefold() for group in prize.avoid_groups}
        return [user for user in pool if user.department.strip().casefold() not in avoided]

    # ------------------------------------------------------------ public API
    def describe_rules(self, prize: Prize) -> str:
        parts = ["Excludes previous winners"]
        if prize.associated_drawer:
            parts.append(f"Lottery person: {prize.associated_drawer}")
        if self._is_li_bin_prize(prize):
            parts.append("Special rule: avoidance groups not applied")
        elif prize.avoid_groups:
            parts.append(f"Avoids groups: {', '.join(prize.avoid_groups)}")
        if self._is_ma_jiaqi_prize(prize):
            if self.is_cheng_ru_fallback_active(prize):
                parts.append(f"Cheng Ru Group protection active: pool limited to {CHENG_RU_GROUP}")
            else:
                parts.append("Cheng Ru Group protection may apply")
        return "; ".join(parts)

    def draw_winner(self, prize: Prize) -> Winner | None:
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        fallback_used = self.is_cheng_ru_fallback_active(prize)
        user = random.choice(pool)
        self.winner_names.add(user.name)
        winner = self.result_manager.add_winner(user, prize)

        if self._is_chen_or_jin_prize(prize):
            is_cheng_ru = _same_text(user.department, CHENG_RU_GROUP)
            self.last_two_draw_results.append(is_cheng_ru)
            del self.last_two_draw_results[:-2]
        elif fallback_used:
            # The Cheng Ru protection has been consumed by this draw.
            self.last_two_draw_results = []
        return winner

    def finish_round(self, prize: Prize, winners: list[User]) -> None:
        """Kept for compatibility; fallback state is updated per draw in draw_winner."""
        return None
