"""Lottery rule engine: eligibility filtering, fallback protection and drawing."""
from __future__ import annotations

import random

from lottery_system.constants import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
)
from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager


class LotteryManager:
    """Runs draws while enforcing all lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        # Cheng Ru membership results of the most recent draws by Chen Qixian / Jin Duo.
        # True means the draw produced a Cheng Ru group member.
        self.last_two_draw_results: list[bool] = []

    # ----- state helpers -------------------------------------------------
    def _winner_names(self) -> set[str]:
        """Names of everyone who has won so far, read from the live winner list."""
        return {winner.user.name for winner in self.result_manager.get_all_winners()}

    def remaining_users(self) -> list[User]:
        """Participants who have not won any prize yet."""
        winners = self._winner_names()
        return [user for user in self.users if user.name not in winners]

    def is_winner(self, user: User) -> bool:
        return user.name in self._winner_names()

    def _fallback_active(self) -> bool:
        """True when the last two Chen/Jin draw results both had no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    # ----- rule engine ---------------------------------------------------
    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        remaining = self.remaining_users()
        drawer = prize.associated_drawer

        # Special rule: Li Bin only filters previous winners.
        if drawer == LI_BIN:
            return remaining

        # Fallback (Cheng Ru group protection) for Ma Jiaqi's prize pool.
        if drawer == MA_JIAQI and self._fallback_active():
            return [user for user in remaining if user.department == CHENG_RU_GROUP]

        # Default: exclude previous winners and avoidance groups.
        avoided = set(prize.avoid_groups)
        return [user for user in remaining if user.department not in avoided]

    def eligible_pool(self, prize: Prize) -> list[User]:
        """Public accessor for the current eligible candidates of a prize."""
        return self._get_eligible_pool(prize)

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        drawer = prize.associated_drawer
        parts: list[str] = []
        if drawer:
            parts.append(f"Associated lottery person: {drawer}")
        parts.append("previous winners are excluded")
        if drawer == LI_BIN:
            parts.append("special rule for Li Bin: avoidance groups are not applied")
        elif prize.avoid_groups:
            parts.append("avoided groups: " + ", ".join(prize.avoid_groups))
        else:
            parts.append("no avoided groups")
        if drawer == MA_JIAQI:
            parts.append(
                "Cheng Ru group protection: if the last two Chen Qixian/Jin Duo draws "
                "had no Cheng Ru member, only Cheng Ru members are eligible"
            )
        return "; ".join(parts)

    # ----- drawing -------------------------------------------------------
    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no candidate is eligible."""
        fallback_applied = prize.associated_drawer == MA_JIAQI and self._fallback_active()
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = random.choice(pool)
        self._record_draw(winner, prize)
        if fallback_applied:
            # The protection has been consumed by this Ma Jiaqi round; the next
            # protection window starts from fresh Chen Qixian / Jin Duo results.
            self.last_two_draw_results = []
        return winner

    def _record_draw(self, winner: User, prize: Prize) -> None:
        self.result_manager.add_winner(winner, prize)
        if prize.associated_drawer in (CHEN_QIXIAN, JIN_DUO):
            self.last_two_draw_results.append(winner.department == CHENG_RU_GROUP)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
