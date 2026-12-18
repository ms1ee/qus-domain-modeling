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
)
from lottery_system.services.result_manager import ResultManager, Winner


class LotteryManager:
    """Executes lottery draws while applying the rule engine."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        # Results of the most recent draws by Chen Qixian / Jin Duo:
        # True means the winner belonged to the Cheng Ru group.
        self.last_two_draw_results: list[bool] = []

    def _fallback_active(self) -> bool:
        """Cheng Ru group protection: the last two results contain no Cheng Ru member."""
        return (
            len(self.last_two_draw_results) >= 2
            and not any(self.last_two_draw_results[-2:])
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        won = self.result_manager.get_winner_names()
        candidates = [user for user in self.users if user.name not in won]
        drawer = prize.associated_drawer

        # Fallback: Ma Jiaqi's pool is forced to Cheng Ru group members,
        # even if that group is an avoidance group of the prize.
        if drawer == MA_JIAQI and self._fallback_active():
            return [user for user in candidates if user.department == CHENG_RU_GROUP]

        # Special rule: Li Bin's draws use relaxed filtering (avoidance groups ignored).
        if drawer == LI_BIN:
            return candidates

        avoid = set(prize.avoid_groups)
        return [user for user in candidates if user.department not in avoid]

    def draw_one(self, prize: Prize) -> Winner | None:
        fallback_used = prize.associated_drawer == MA_JIAQI and self._fallback_active()
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        user = random.choice(pool)
        winner = self.result_manager.add_winner(user, prize)

        drawer = prize.associated_drawer
        if drawer in (CHEN_QIXIAN, JIN_DUO):
            self.last_two_draw_results.append(user.department == CHENG_RU_GROUP)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif fallback_used:
            # The protection was consumed by Ma Jiaqi's draw.
            self.last_two_draw_results = []
        return winner

    def get_rule_description(self, prize: Prize) -> str:
        drawer = prize.associated_drawer
        rules: list[str] = []
        if drawer:
            rules.append(f"Lottery person: {drawer}")
        rules.append("Excludes previous winners")

        if drawer == LI_BIN:
            rules.append("Special rule for Li Bin: relaxed filtering, avoidance groups not applied")
        elif prize.avoid_groups:
            rules.append("Avoidance groups: " + ", ".join(prize.avoid_groups))
        else:
            rules.append("No avoidance groups")

        if drawer == MA_JIAQI:
            state = "ACTIVE" if self._fallback_active() else "inactive"
            rules.append(
                f"Cheng Ru group protection ({state}): if the last two draws by "
                f"{CHEN_QIXIAN} and {JIN_DUO} had no Cheng Ru group winners, "
                f"the pool is limited to Cheng Ru group members"
            )
        return "; ".join(rules)
