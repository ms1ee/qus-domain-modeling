"""Lottery rule engine: eligibility filtering, special rules and fallback."""

import random

from lottery_system.models import (
    CHENG_RU_GROUP,
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
)


class LotteryManager:
    """Performs draws while enforcing all lottery rules."""

    def __init__(self, users):
        self._users: list[User] = list(users)
        self._winners: list[User] = []
        self._winner_names: set[str] = set()
        # Cheng Ru group membership of the last two draws by Chen Qixian / Jin Duo.
        # True means that draw produced a Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []

    @property
    def winners(self):
        """Winners in drawing order (a copy)."""
        return list(self._winners)

    # ------------------------------------------------------------------
    # Rule helpers
    # ------------------------------------------------------------------
    def _cheng_ru_protection_active(self, prize: Prize) -> bool:
        """Fallback: two consecutive Chen/Jin draws had no Cheng Ru member,
        so Ma Jiaqi's prize pool is limited to Cheng Ru group members."""
        if prize.associated_drawer != MA_JIAQI:
            return False
        if len(self.last_two_draw_results) != 2 or any(self.last_two_draw_results):
            return False
        return any(
            u.department == CHENG_RU_GROUP and u.name not in self._winner_names
            for u in self._users
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [u for u in self._users if u.name not in self._winner_names]

        # Cheng Ru group protection overrides avoidance groups.
        if self._cheng_ru_protection_active(prize):
            return [u for u in available if u.department == CHENG_RU_GROUP]

        # Special rule: Li Bin's prizes use relaxed filtering (no avoidance groups).
        if prize.associated_drawer == LI_BIN:
            return available

        # Basic filtering: exclude previous winners and avoidance groups.
        avoid = set(prize.avoid_groups)
        return [u for u in available if u.department not in avoid]

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        rules = ["previous winners excluded"]
        if prize.associated_drawer == LI_BIN:
            rules.append("relaxed rules for Li Bin (avoidance groups not applied)")
        elif prize.avoid_groups:
            rules.append("avoid groups: " + ", ".join(prize.avoid_groups))
        if self._cheng_ru_protection_active(prize):
            rules.append("Cheng Ru Group protection active (only Cheng Ru Group members eligible)")
        return "; ".join(rules)

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def draw_one(self, prize: Prize):
        """Draw one winner for the prize. Returns User, or None if no candidate."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = random.choice(pool)
        self._winners.append(winner)
        self._winner_names.add(winner.name)

        if prize.associated_drawer in (CHEN_QIXIAN, JIN_DUO):
            self.last_two_draw_results.append(winner.department == CHENG_RU_GROUP)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner

    def finish_round(self, prize: Prize):
        """Mark the end of a prize round. The fallback state set by Chen/Jin
        is consumed by the next Ma Jiaqi round."""
        if prize.associated_drawer == MA_JIAQI:
            self.last_two_draw_results = []
