"""Lottery rule engine: eligibility filtering, special rules and fallback protection."""

import random

from lottery_system.defaults import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
)
from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager

# Lottery persons whose draw results feed the Cheng Ru group fallback check.
_FALLBACK_SOURCE_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
# Lottery person whose prize pool is forcibly limited by the fallback.
_FALLBACK_TARGET_DRAWER = MA_JIAQI


class LotteryManager:
    """Draws winners while applying all lottery rules."""

    def __init__(self, users: list[User], result_manager: ResultManager | None = None) -> None:
        self._users: list[User] = list(users)
        self.result_manager: ResultManager = (
            result_manager if result_manager is not None else ResultManager()
        )
        # Records whether the last (up to two) draws by Chen Qixian / Jin Duo
        # included a Cheng Ru group member. True means the draw did include one.
        self.last_two_draw_results: list[bool] = []

    def _winner_names(self) -> set[str]:
        return {winner.user.name for winner in self.result_manager.get_all_winners()}

    def _fallback_active(self) -> bool:
        """True when two consecutive results contain no Cheng Ru group member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        winners = self._winner_names()
        available = [user for user in self._users if user.name not in winners]

        drawer = prize.associated_drawer

        # Special rule: Li Bin's prizes use relaxed filtering (avoidance groups ignored).
        if drawer == LI_BIN:
            return available

        # Fallback rule: force Ma Jiaqi's pool to Cheng Ru group members,
        # even if that group is an avoidance group of the prize.
        if drawer == _FALLBACK_TARGET_DRAWER and self._fallback_active():
            protected = [user for user in available if user.department == CHENG_RU_GROUP]
            if protected:
                return protected

        # Basic filtering: exclude avoidance groups.
        avoid = set(prize.avoid_groups)
        return [user for user in available if user.department not in avoid]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner_user = random.choice(pool)
        self.result_manager.add_winner(winner_user, prize)

        drawer = prize.associated_drawer
        if drawer in _FALLBACK_SOURCE_DRAWERS:
            self.last_two_draw_results.append(winner_user.department == CHENG_RU_GROUP)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == _FALLBACK_TARGET_DRAWER and self._fallback_active():
            # The fallback protection has been applied to this lottery person; consume it.
            self.last_two_draw_results = []

        return winner_user

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        rules: list[str] = []
        drawer = prize.associated_drawer or "None"
        rules.append(f"Lottery person: {drawer}")
        rules.append("Excludes previous winners")

        if prize.associated_drawer == LI_BIN:
            rules.append("Special rule (Li Bin): relaxed filtering, avoidance groups ignored")
        else:
            if prize.avoid_groups:
                rules.append("Avoids groups: " + ", ".join(prize.avoid_groups))
            else:
                rules.append("No avoidance groups")

        if prize.associated_drawer == _FALLBACK_TARGET_DRAWER:
            rules.append(
                "Fallback rule: if the last two results of Chen Qixian and Jin Duo "
                f"contain no {CHENG_RU_GROUP} member, draw is limited to {CHENG_RU_GROUP}"
            )
        return "; ".join(rules)
