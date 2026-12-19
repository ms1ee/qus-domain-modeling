"""Lottery rule engine: eligibility filtering, drawing and fallback protection."""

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

FALLBACK_TRIGGER_DRAWERS = (CHEN_QIXIAN, JIN_DUO)
HISTORY_LENGTH = 2


def is_cheng_ru_member(user: User) -> bool:
    """Return True if the user belongs to the Cheng Ru group."""
    return user.department.casefold() == CHENG_RU_GROUP.casefold()


class LotteryManager:
    """Runs lottery draws while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self._drawn_names: set[str] = set()
        # Whether each of the most recent draws by Chen Qixian / Jin Duo
        # contained at least one Cheng Ru group member (True) or none (False).
        self.last_two_draw_results: list[bool] = []

    def register_winner(self, user: User) -> None:
        """Mark a user as already won so they can never win again."""
        self._drawn_names.add(user.name)

    def is_drawn(self, user: User) -> bool:
        """Return True if the user has already won a prize."""
        return user.name in self._drawn_names

    def remaining_count(self) -> int:
        """Number of participants who have not won yet."""
        return sum(1 for user in self.users if not self.is_drawn(user))

    def is_fallback_active(self, prize: Prize) -> bool:
        """Return True if the Cheng Ru protection applies to this prize."""
        return (
            prize.associated_drawer == MA_JIAQI
            and len(self.last_two_draw_results) == HISTORY_LENGTH
            and not any(self.last_two_draw_results)
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Compute the users eligible to win the given prize right now."""
        remaining = [user for user in self.users if not self.is_drawn(user)]

        # Special rule: Li Bin only filters previous winners.
        if prize.associated_drawer == LI_BIN:
            return remaining

        # Fallback: force the pool to Cheng Ru members, overriding avoidance groups.
        if self.is_fallback_active(prize):
            forced = [user for user in remaining if is_cheng_ru_member(user)]
            if forced:
                return forced

        avoided = {group.casefold() for group in prize.avoid_groups}
        return [user for user in remaining if user.department.casefold() not in avoided]

    def get_eligible_candidates(self, prize: Prize) -> list[User]:
        """Public accessor for the current eligible pool of a prize."""
        return self._get_eligible_pool(prize)

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self.register_winner(winner)
        return winner

    def finish_round(self, prize: Prize, winners: list[User]) -> None:
        """Update fallback history after a round has ended."""
        drawer = prize.associated_drawer
        if drawer in FALLBACK_TRIGGER_DRAWERS:
            has_member = any(is_cheng_ru_member(user) for user in winners)
            self.last_two_draw_results.append(has_member)
            del self.last_two_draw_results[:-HISTORY_LENGTH]
        elif drawer == MA_JIAQI:
            # The protection window has been consumed by this round.
            self.last_two_draw_results.clear()
