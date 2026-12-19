"""Interactive lottery round control: draw, pause, continue, terminate."""

from __future__ import annotations

from typing import Callable

from lottery_system.models import Prize, User
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.result_manager import ResultManager

CMD_DRAW = "draw"
CMD_PAUSE = "pause"
CMD_CONTINUE = "continue"
CMD_TERMINATE = "terminate"


def ordinal(number: int) -> str:
    if 11 <= number % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryProcess:
    """Runs a single lottery round with manual control commands."""

    def __init__(self, input_func: Callable[[str], str] = input, output: Callable[[str], None] = print):
        self._input = input_func
        self._output = output
        self.status = "idle"

    def _say(self, message: str) -> None:
        self._output(message)

    def _read_command(self) -> str:
        while True:
            raw = self._input(
                "Press Enter to draw the next winner, or type 'pause' / 'terminate': "
            ).strip().lower()
            if raw in ("", CMD_DRAW):
                return CMD_DRAW
            if raw == CMD_TERMINATE:
                return CMD_TERMINATE
            if raw == CMD_PAUSE:
                self.status = "paused"
                self._say("Lottery paused.")
                while True:
                    resume = self._input(
                        "Type 'continue' to resume or 'terminate' to end this round: "
                    ).strip().lower()
                    if resume == CMD_CONTINUE:
                        self.status = "running"
                        self._say("Lottery resumed.")
                        break
                    if resume == CMD_TERMINATE:
                        return CMD_TERMINATE
                    self._say("Unknown command.")
                continue
            self._say("Unknown command.")

    def run_round(
        self,
        lottery: LotteryManager,
        results: ResultManager,
        prize: Prize,
        round_number: int,
        total_rounds: int,
    ) -> list[User]:
        self.status = "running"
        self._say("")
        self._say(f"===== Round {round_number}/{total_rounds}: {prize.name} =====")
        self._say(f"Quantity: {prize.quantity}")
        self._say(f"Rules: {lottery.describe_rules(prize)}")

        eligible = len(lottery.get_eligible_pool(prize))
        if eligible < prize.quantity:
            self._say(f"Warning: only {eligible} eligible candidate(s) available for this prize.")

        winners: list[User] = []
        while len(winners) < prize.quantity:
            if not lottery.get_eligible_pool(prize):
                self._say("No eligible candidates remain; this round ends early.")
                break

            command = self._read_command()
            if command == CMD_TERMINATE:
                self._say("Round terminated manually; skipping remaining draws.")
                break

            self._say(f"Currently drawing the {ordinal(len(winners) + 1)} winner...")
            user = lottery.draw_one(prize)
            if user is None:
                self._say("No eligible candidates remain; this round ends early.")
                break

            results.add_winner(user, prize)
            winners.append(user)
            self._say(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        lottery.end_round(prize, winners)
        self.status = "completed"
        return winners
