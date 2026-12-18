"""Lottery rule engine: filtering, special rules and fallback protection."""

from __future__ import annotations

import random

from lottery_system.models import Prize, User


CHENG_RU_GROUP = "Cheng Ru Group"
SPECIAL_DRAWER = "Li Bin"
FALLBACK_DRAWER = "Ma Jiaqi"
FALLBACK_TRIGGER_DRAWERS = ("Chen Qixian", "Jin Duo")


class LotteryManager:
    """Runs individual winner draws while enforcing lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winner_names: set[str] = set()
        # Per-round outcome for the two most recent Chen Qixian / Jin Duo rounds:
        # True if that round produced at least one Cheng Ru Group winner.
        self.last_two_draw_results: list[bool] = []

    def is_fallback_active(self, prize: Prize) -> bool:
        """Cheng Ru group protection applies to Ma Jiaqi's prize when the two
        preceding Chen Qixian / Jin Duo rounds both produced no Cheng Ru member."""
        return (
            prize.associated_drawer == FALLBACK_DRAWER
            and len(self.last_two_draw_results) == 2
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users eligible for the next draw of the given prize."""
        # Anti-duplication: previous winners are always excluded.
        candidates = [user for user in self.users if user.name not in self.winner_names]

        # Fallback protection overrides group avoidance.
        if self.is_fallback_active(prize):
            return [user for user in candidates if user.department == CHENG_RU_GROUP]

        # Special rule: relaxed filtering for Li Bin (group avoidance not applied).
        if prize.associated_drawer == SPECIAL_DRAWER:
            return candidates

        # Basic filtering: exclude members of the prize's avoidance groups.
        return [user for user in candidates if user.department not in prize.avoid_groups]

    def get_eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the eligible pool."""
        return self._get_eligible_pool(prize)

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no candidate is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self.winner_names.add(winner.name)
        return winner

    def record_round_result(self, prize: Prize, round_winners: list[User]) -> None:
        """Update fallback history after a round has finished."""
        drawer = prize.associated_drawer
        if drawer in FALLBACK_TRIGGER_DRAWERS:
            has_cheng_ru = any(user.department == CHENG_RU_GROUP for user in round_winners)
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == FALLBACK_DRAWER:
            # The protection has been consumed by this round; reset the history.
            self.last_two_draw_results.clear()

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        rules = ["previous winners are excluded"]
        drawer = prize.associated_drawer

        if drawer == SPECIAL_DRAWER:
            rules.append("special rule for Li Bin: relaxed filtering (group avoidance not applied)")
        elif prize.avoid_groups:
            rules.append("avoid groups: " + ", ".join(prize.avoid_groups))

        if drawer == FALLBACK_DRAWER:
            if self.is_fallback_active(prize):
                rules.append(
                    "Cheng Ru Group protection ACTIVE: candidates limited to Cheng Ru Group members"
                )
            else:
                rules.append(
                    "Cheng Ru Group protection: applies if neither Chen Qixian nor Jin Duo "
                    "rounds produced a Cheng Ru Group winner"
                )
        return "; ".join(rules)
