"""Lottery rule engine: eligibility pools, special rules and draws."""

import random

from lottery_system.constants import CHENG_RU_GROUP, LI_BIN, MA_JIAQI, TRACKED_DRAWERS
from lottery_system.models import Prize, User


class LotteryManager:
    """Performs lottery draws applying the configured rule engine."""

    def __init__(self, users: list[User]):
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        self._winner_names: set[str] = set()
        # Cheng Ru membership results of the most recent draws by Chen Qixian / Jin Duo.
        # True means the winner belonged to the Cheng Ru group.
        self.last_two_draw_results: list[bool] = []

    def is_winner(self, user: User) -> bool:
        return user.name in self._winner_names

    def _cheng_ru_fallback_active(self) -> bool:
        """True when the last two tracked draws both had no Cheng Ru group member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users that may be drawn for the given prize, in priority order.

        - Previous winners are always excluded.
        - Li Bin's special rule: only previous winners are filtered.
        - Ma Jiaqi's fallback: when Cheng Ru protection is active, the pool is forced
          to Cheng Ru group members (even if the group is an avoidance group).
        - Otherwise members of avoidance groups are only drawn after all other members.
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
        primary = [user for user in candidates if user.department not in avoid]
        if primary:
            return primary
        return [user for user in candidates if user.department in avoid]

    def draw_for_prize(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible person remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._winner_names.add(winner.name)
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
