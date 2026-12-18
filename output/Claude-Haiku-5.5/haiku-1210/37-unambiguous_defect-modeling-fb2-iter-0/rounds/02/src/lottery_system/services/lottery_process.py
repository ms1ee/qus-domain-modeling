"""Lottery process control: rounds, draws, pause / continue / terminate."""

from __future__ import annotations

from typing import Callable

from lottery_system.models import Prize
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.result_manager import ResultManager, Winner

CMD_PAUSE = "pause"
CMD_CONTINUE = "continue"
CMD_TERMINATE = "terminate"


def ordinal(number: int) -> str:
    """Return the English ordinal form of a positive integer (1st, 2nd, 11th...)."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryProcess:
    """Runs the multi-round lottery process.

    Each winner is drawn after the operator presses Enter. At the prompt the
    operator may type:
      * ``pause``     - interrupt the lottery; type ``continue`` to resume
                        or ``terminate`` to skip the round.
      * ``terminate`` - end the current round immediately and skip it.
    """

    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    FINISHED = "finished"

    def __init__(
        self,
        lottery_manager: LotteryManager,
        result_manager: ResultManager,
        input_func: Callable[[str], str] = input,
        output_func: Callable[[str], None] = print,
    ) -> None:
        self._lottery_manager = lottery_manager
        self._result_manager = result_manager
        self._ask = input_func
        self._print = output_func
        self.state = self.IDLE
        self.current_draw_index = 0

    def run(self, prizes: list[Prize]) -> list[Winner]:
        """Run every prize round in the given order and return all winners drawn."""
        self.state = self.RUNNING
        all_winners: list[Winner] = []
        for round_number, prize in enumerate(prizes, start=1):
            self.state = self.RUNNING
            all_winners.extend(self.run_round(prize, round_number))
        self.state = self.FINISHED
        self._print("\nAll lottery rounds completed.")
        return all_winners

    def run_round(self, prize: Prize, round_number: int) -> list[Winner]:
        """Run a single prize round and return the winners drawn in it."""
        self._print(f"\n=== Round {round_number}: {prize.name} ===")
        self._print(f"Quantity: {prize.quantity}")
        self._print(f"Rules: {self._lottery_manager.describe_rules(prize)}")
        self._print("Commands: Enter = draw next | 'pause' = interrupt | 'terminate' = skip this round")

        winners: list[Winner] = []
        while len(winners) < prize.quantity:
            position = len(winners) + 1
            self._print(f"Currently drawing the {ordinal(position)} winner ({position}/{prize.quantity})")
            command = self._ask("Press Enter to draw, or type 'pause' / 'terminate': ").strip().lower()

            if command == CMD_PAUSE:
                if not self._pause_until_resumed():
                    break
                continue
            if command == CMD_TERMINATE:
                self._print("Current round terminated by operator.")
                break
            if command not in ("", "draw"):
                self._print("Unknown command. Press Enter to draw, or type 'pause' / 'terminate'.")
                continue

            user = self._lottery_manager.draw(prize)
            if user is None:
                self._print("No eligible participants remain for this prize. Round ends.")
                break

            winner = self._result_manager.add_winner(user, prize)
            winners.append(winner)
            self.current_draw_index += 1
            self._print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        self._print(f"\nRound {round_number} results for {prize.name}:")
        if not winners:
            self._print("  (no winners)")
        for winner in winners:
            self._print(f"  {winner.winning_order}. {winner.user.name} ({winner.user.department})")
        return winners

    def _pause_until_resumed(self) -> bool:
        """Block while paused. Returns False if the round was terminated."""
        self.state = self.PAUSED
        self._print("Lottery paused.")
        while True:
            command = self._ask("[paused] type 'continue' to resume or 'terminate' to skip the round: ").strip().lower()
            if command == CMD_CONTINUE:
                self.state = self.RUNNING
                self._print("Lottery resumed.")
                return True
            if command == CMD_TERMINATE:
                self.state = self.RUNNING
                self._print("Current round terminated by operator.")
                return False
            self._print("Please type 'continue' or 'terminate'.")
