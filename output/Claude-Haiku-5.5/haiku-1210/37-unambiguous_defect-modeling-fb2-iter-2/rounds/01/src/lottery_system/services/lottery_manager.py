"""Lottery rule engine: eligibility filtering and drawing."""

import random

from lottery_system.models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
)


class LotteryManager:
    """Draws winners while enforcing the lottery rules."""

    def __init__(self, users):
        self.users = list(users)
        self._winner_names = set()
        # Results (True = the draw by Chen Qixian / Jin Duo produced a
        # Cheng Ru Group member) of the two most recent such draws.
        self.last_two_draw_results = []

    def has_won(self, name):
        """Return True if the person has already won a prize in this process."""
        return name in self._winner_names

    def is_fallback_active(self, prize):
        """Cheng Ru Group protection applies to Ma Jiaqi's prize when the two
        most recent Chen Qixian / Jin Duo draws both had no Cheng Ru Group winner."""
        if prize.associated_drawer != MA_JIAQI:
            return False
        if len(self.last_two_draw_results) < 2:
            return False
        recent = self.last_two_draw_results[-2:]
        return not any(recent)

    def _get_eligible_pool(self, prize):
        """Return the users eligible to win the given prize."""
        candidates = [u for u in self.users if u.name not in self._winner_names]

        # Fallback mechanism overrides avoidance groups.
        if self.is_fallback_active(prize):
            return [u for u in candidates if u.department == CHENG_RU_GROUP]

        # Special rule: relaxed filtering for Li Bin (no avoidance groups).
        if prize.associated_drawer == LI_BIN:
            return candidates

        return [u for u in candidates if u.department not in prize.avoid_groups]

    def describe_rule(self, prize):
        """Return a human-readable description of the rules for this prize."""
        parts = ["Previous winners are excluded"]
        if prize.associated_drawer == LI_BIN:
            parts.append("relaxed rules for Li Bin: avoidance groups not applied")
        elif prize.avoid_groups:
            parts.append("avoided groups: " + ", ".join(prize.avoid_groups))
        if self.is_fallback_active(prize):
            parts.append(
                "Cheng Ru Group protection active: only Cheng Ru Group members eligible"
            )
        return "; ".join(parts)

    def draw(self, prize):
        """Draw one winner for the prize. Returns a User or None if no candidate."""
        pool = self._get_eligible_pool(prize)
        winner = random.choice(pool) if pool else None

        if winner is not None:
            self._winner_names.add(winner.name)

        if prize.associated_drawer in (CHEN_QIXIAN, JIN_DUO):
            is_cheng_ru = winner is not None and winner.department == CHENG_RU_GROUP
            self.last_two_draw_results.append(is_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]

        return winner
