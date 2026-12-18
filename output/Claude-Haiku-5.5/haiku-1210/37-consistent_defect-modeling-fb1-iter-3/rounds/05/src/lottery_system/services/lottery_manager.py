"""Lottery rule engine: eligibility pools, special rules and draws."""

import random

from lottery_system.constants import CHENG_RU_GROUP, LI_BIN, MA_JIAQI, TRACKED_DRAWERS
from lottery_system.models import Prize, User


class LotteryManager:
    """Performs lottery draws applying the configured rule engine."""

    def __init__(self, users: list[User]):
        self.users: list[User] = list(users)
        # Previous winners (User objects). The eligibility filter reads this list directly.
        self.winners: list[User] = []
        # Cheng Ru membership results of the most recent draws by Chen Qixian / Jin Duo.
        # True means the winner belonged to the Cheng Ru group.
        self.last_two_draw_results: list[bool] = []

    @staticmethod
    def _winner_name(entry) -> str:
        return entry if isinstance(entry, str) else entry.name

    def is_winner(self, user: User) -> bool:
        """True if the user already appears in the winners list (matched by name)."""
        return any(self._winner_name(entry) == user.name for entry in self.winners)

    def _cheng_ru_fallback_active(self) -> bool:
        """True when the last two tracked draws both had no Cheng Ru group member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users eligible for the given prize under the basic filtering rules.

        - Previous winners are always excluded.
        - Li Bin's special rule: only previous winners are filtered; avoidance groups ignored.
        - Ma Jiaqi's fallback: when Cheng Ru protection is active, the pool is forced
          to Cheng Ru group members (even if the group is an avoidance group).
        - Otherwise members of the prize's avoidance groups are excluded.
        """
        candidates = [user for user in self.users if not self.is_winner(user)]
        drawer = prize.associated_drawer

        if drawer == LI_BIN:
            return candidates

        if drawer == MA_JIAQI and self._cheng_ru_fallback_active():
            forced = [user for user in candidates if user.department == CHENG_RU_GROUP]
            if forced:
                return forced

        avoid = set(prize.avoid_groups)
        return [user for user in candidates if user.department not in avoid]

    def _get_avoid_group_fallback(self, prize: Prize) -> list[User]:
        """Avoidance-group members who are still eligible; drawn only after other members."""
        if prize.associated_drawer == LI_BIN:
            return []
        avoid = set(prize.avoid_groups)
        if not avoid:
            return []
        return [
            user
            for user in self.users
            if not self.is_winner(user) and user.department in avoid
        ]

    def draw_for_prize(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible person remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            pool = self._get_avoid_group_fallback(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self.winners.append(winner)
        if prize.associated_drawer in TRACKED_DRAWERS:
            self.last_two_draw_results.append(winner.department == CHENG_RU_GROUP)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner

    def describe_rules(self, prize: Prize) -> str:
        """Human readable description of the rules applied to a prize round."""
        drawer = prize.associated_drawer
        parts = ["Previous winners are excluded"]
        if drawer:
            parts.append(f"Lottery person: {drawer}")
        if drawer == LI_BIN:
            parts.append("Special rule (Li Bin): avoidance groups are NOT applied")
        elif prize.avoid_groups:
            parts.append(
                "Avoidance groups [" + ", ".join(prize.avoid_groups) + "]: "
                "members are drawn only after other eligible members"
            )
        if drawer == MA_JIAQI:
            state = "ACTIVE" if self._cheng_ru_fallback_active() else "inactive"
            parts.append(
                f"Cheng Ru protection ({state}): if the last two Chen Qixian/Jin Duo draws "
                f"had no {CHENG_RU_GROUP} member, the pool is limited to {CHENG_RU_GROUP}"
            )
        return "; ".join(parts)
