"""Lottery process control and rule engine."""
from __future__ import annotations

import random
from typing import Callable

from lottery_system.constants import (
    FALLBACK_TARGET_DRAWER,
    FALLBACK_TRIGGER_DRAWERS,
    LI_BIN,
)
from lottery_system.models import Prize, User
from lottery_system.services.result_manager import ResultManager, Winner


def ordinal(n: int) -> str:
    """Return the English ordinal form of n, e.g. 1st, 2nd, 11th."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def is_cheng_ru_member(user: User) -> bool:
    """True if the user belongs to the Cheng Ru group (case-insensitive match)."""
    return "cheng ru" in user.department.casefold()


class LotteryManager:
    """Runs lottery rounds while enforcing the lottery rules."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.result_manager = ResultManager()
        # Cheng Ru flags of the last two Chen Qixian / Jin Duo rounds (True = contained a member).
        self.last_two_draw_results: list[bool] = []
        self.last_round_status: str | None = None

    # ----- rule engine -------------------------------------------------
    def _is_fallback_active(self, prize: Prize) -> bool:
        if prize.associated_drawer != FALLBACK_TARGET_DRAWER:
            return False
        if len(self.last_two_draw_results) < 2:
            return False
        last_two = list(self.last_two_draw_results)[-2:]
        return not any(last_two)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        pool = [user for user in self.users if not self.result_manager.has_won(user)]

        # Special rule: Li Bin only filters previous winners.
        if prize.associated_drawer == LI_BIN:
            return pool

        # Fallback: forcibly limit to Cheng Ru group, overriding avoidance groups.
        if self._is_fallback_active(prize):
            return [user for user in pool if is_cheng_ru_member(user)]

        avoid = set(prize.avoid_groups or [])
        return [user for user in pool if user.department not in avoid]

    def describe_rule(self, prize: Prize) -> str:
        drawer = prize.associated_drawer or "None"
        parts = [f"Lottery person: {drawer}", "Previous winners excluded"]
        if prize.associated_drawer == LI_BIN:
            parts.append("Special rule: avoidance groups not applied")
        elif self._is_fallback_active(prize):
            parts.append(
                "Fallback active: only Cheng Ru group members eligible "
                "(overrides avoidance groups)"
            )
        elif prize.avoid_groups:
            parts.append("Avoided groups: " + ", ".join(prize.avoid_groups))
        else:
            parts.append("No avoidance groups")
        return "; ".join(parts)

    # ----- process control ---------------------------------------------
    def run_round(
        self,
        prize: Prize,
        read_command: Callable[[str], str] | None = None,
        on_winner: Callable[[Winner], None] | None = None,
    ) -> list[Winner]:
        """Draw up to prize.quantity winners.

        read_command: callable that shows a prompt and returns the typed command.
        Supports 'pause' (then 'continue' / 'terminate') and 'terminate'.
        on_winner: callback invoked after each winner is recorded.
        """
        winners: list[Winner] = []
        self.last_round_status = "completed"

        for position in range(1, prize.quantity + 1):
            print(f"Currently drawing the {ordinal(position)} winner of '{prize.name}'...")

            if read_command is not None:
                command = read_command("Press Enter to draw, or type 'pause' / 'terminate': ")
                command = command.strip().lower()
                if command == "pause":
                    command = self._wait_for_resume(read_command)
                if command == "terminate":
                    self.last_round_status = "terminated"
                    print("Round terminated by operator; skipping remaining draws.")
                    break

            pool = self._get_eligible_pool(prize)
            if not pool:
                self.last_round_status = "exhausted"
                print("No eligible participants remain for this prize.")
                break

            user = random.choice(pool)
            winner = self.result_manager.add_winner(user, prize)
            winners.append(winner)
            if on_winner is not None:
                on_winner(winner)

        self._update_fallback_state(prize, winners)
        return winners

    def _wait_for_resume(self, read_command: Callable[[str], str]) -> str:
        while True:
            print("Lottery paused.")
            command = read_command(
                "Type 'continue' to resume or 'terminate' to end this round: "
            ).strip().lower()
            if command in ("continue", "terminate"):
                return command
            print("Unknown command. Please type 'continue' or 'terminate'.")

    def _update_fallback_state(self, prize: Prize, winners: list[Winner]) -> None:
        drawer = prize.associated_drawer
        if drawer in FALLBACK_TRIGGER_DRAWERS:
            hit = any(is_cheng_ru_member(w.user) for w in winners)
            self.last_two_draw_results.append(hit)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == FALLBACK_TARGET_DRAWER:
            # The protection window restarts after Ma Jiaqi's round.
            self.last_two_draw_results = []
