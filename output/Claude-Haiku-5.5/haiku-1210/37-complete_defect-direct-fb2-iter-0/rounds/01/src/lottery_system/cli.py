"""Command-line interaction for the team building lottery."""

from __future__ import annotations

from typing import Callable

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

MENU = """
========== Team Building Smart Lottery ==========
1. Load built-in default list
2. Upload custom txt list (Name,Department Group per line)
3. View department groups and counts
4. Load preset prizes
5. Add custom prize
6. View prizes
7. Reorder prizes
8. Start lottery
9. View winner summary
10. Export winner list
0. Exit
"""


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _parse_numbers(raw: str) -> list[int] | None:
    tokens = raw.replace(",", " ").split()
    if not tokens:
        return None
    try:
        return [int(token) for token in tokens]
    except ValueError:
        return None


class LotteryCLI:
    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[[str], None] = print,
    ) -> None:
        self._input = input_func
        self._output = output_func
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self.lottery_completed = False

    # ----- helpers -----
    def _say(self, message: str = "") -> None:
        self._output(message)

    def _ask(self, prompt: str) -> str:
        return self._input(prompt).strip()

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = self._ask(prompt)
            try:
                value = int(raw)
                if value > 0:
                    return value
            except ValueError:
                pass
            self._say("Please enter a positive integer.")

    def _group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    def _apply_users(self, users: list[User]) -> None:
        self.users = users
        self.lottery = None
        self.lottery_completed = False
        self.result_manager = ResultManager()
        self._say(f"List loaded successfully: {len(users)} participants.")

    # ----- main loop -----
    def run(self) -> None:
        actions: dict[str, Callable[[], None]] = {
            "1": self._load_default_list,
            "2": self._upload_custom_list,
            "3": self._view_groups,
            "4": self._load_preset_prizes,
            "5": self._add_custom_prize,
            "6": self._view_prizes,
            "7": self._reorder_prizes,
            "8": self._start_lottery,
            "9": self._show_summary,
            "10": self._export_results,
        }
        while True:
            self._say(MENU)
            choice = self._ask("Select an option: ")
            if choice in ("0", "exit", "quit"):
                self._say("Goodbye.")
                return
            action = actions.get(choice)
            if action is None:
                self._say("Invalid option.")
                continue
            action()

    # ----- list management -----
    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        for error in errors:
            self._say(error)
        if errors:
            return
        self._apply_users(users)

    def _upload_custom_list(self) -> None:
        path = self._ask("Enter path of the txt file: ")
        if not path:
            self._say("No path entered. Upload cancelled.")
            return

        users, errors = self.list_manager.load_custom_list(path)
        if errors:
            self._say(f"Found {len(errors)} invalid entr{'y' if len(errors) == 1 else 'ies'}:")
            for error in errors:
                self._say(f"  {error}")
            choice = self._ask(
                "Type 'remove' to remove invalid data and continue, "
                "or 'terminate' to cancel the upload: "
            ).lower()
            if choice != "remove":
                self._say("Upload terminated.")
                return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            self._say(f"Found {len(duplicates)} duplicate name(s):")
            for dup in duplicates:
                self._say(f"  Duplicate: {dup.name} ({dup.department})")
            choice = self._ask(
                "Type 'remove' to keep only the first occurrence and continue, "
                "or 'terminate' to cancel the upload: "
            ).lower()
            if choice != "remove":
                self._say("Upload terminated.")
                return

        if not valid:
            self._say("No valid users found. Upload cancelled.")
            return
        self._apply_users(valid)

    def _view_groups(self) -> None:
        if not self.users:
            self._say("No list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._say("Department groups:")
        for index, (group, count) in enumerate(info.items(), start=1):
            self._say(f"  {index}. {group}: {count} people")

    # ----- prize management -----
    def _load_preset_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        for error in errors:
            self._say(error)
        if not errors:
            self._say("Preset prizes loaded.")

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            self._say("Prize name must not be empty.")
            return
        quantity = self._ask_positive_int("Quantity: ")

        avoid: list[str] = []
        groups = self._group_names()
        if groups:
            self._say("Available groups:")
            for index, group in enumerate(groups, start=1):
                self._say(f"  {index}. {group}")
            raw = self._ask("Avoid group numbers (comma-separated, blank for none): ")
            if raw:
                numbers = _parse_numbers(raw)
                if numbers is None or any(n < 1 or n > len(groups) for n in numbers):
                    self._say("Invalid group numbers. Prize not added.")
                    return
                avoid = [groups[n - 1] for n in numbers]

        drawer = self._ask("Associated lottery person (blank for none): ") or None
        try:
            self.prize_manager.add_prize(name, quantity, avoid, drawer)
        except ValueError as exc:
            self._say(f"Prize not added: {exc}")
            return
        self._say(f"Prize '{name}' added.")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes configured.")
            return
        self._say("Prizes in lottery order:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            self._say(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"avoid groups: {avoid} | lottery person: {drawer}"
            )

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes configured.")
            return
        self._view_prizes()
        raw = self._ask(
            "Enter new order as serial numbers separated by spaces (e.g. 2 1 3): "
        )
        order = _parse_numbers(raw)
        if order is None or not self.prize_manager.reorder_prizes(order):
            self._say("Invalid order. Each serial number must appear exactly once.")
            return
        self._say("Prize order updated.")

    # ----- lottery process -----
    def _start_lottery(self) -> None:
        if not self.users:
            self._say("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("Please configure prizes first.")
            return
        if self.lottery_completed:
            self._say("The lottery has already been completed for this list. "
                      "Load the list again to restart.")
            return
        if self.lottery is None:
            self.lottery = LotteryManager(self.users)

        self._say("Lottery started. Commands: Enter=draw, 'pause', 'terminate' (skip round), "
                  "'continue' (resume after pause).")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, prize)

        self.lottery_completed = True
        self._say("\nAll rounds completed.")
        self._show_summary()

    def _await_command(self) -> str:
        """Return 'draw' or 'terminate'. Handles pause/continue."""
        while True:
            cmd = self._ask("Press Enter to draw, or type 'pause' / 'terminate': ").lower()
            if cmd == "":
                return "draw"
            if cmd == "terminate":
                return "terminate"
            if cmd == "continue":
                self._say("Lottery is not paused.")
                continue
            if cmd == "pause":
                self._say("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = self._ask("> ").lower()
                    if resume == "continue":
                        self._say("Lottery resumed.")
                        break
                    if resume == "terminate":
                        return "terminate"
                    self._say("Unknown command. Use 'continue' or 'terminate'.")
                continue
            self._say("Unknown command.")

    def _run_round(self, index: int, prize: Prize) -> None:
        assert self.lottery is not None
        self._say(f"\n=== Round {index}: {prize.name} ===")
        self._say(f"Quantity: {prize.quantity}")
        self._say(f"Rule: {self.lottery.describe_rule(prize)}")
        self._say(f"Eligible candidates: {self.lottery.eligible_count(prize)}")

        round_winners: list[User] = []
        for position in range(1, prize.quantity + 1):
            action = self._await_command()
            if action == "terminate":
                self._say("Current round terminated. Skipping remaining winners.")
                break
            self._say(f"Currently drawing the {_ordinal(position)} winner...")
            winner = self.lottery.draw_one(prize)
            if winner is None:
                self._say("No eligible candidates remain for this prize. Round ends.")
                break
            self.result_manager.add_winner(winner, prize)
            round_winners.append(winner)
            self._say(
                f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}"
            )

        self.lottery.record_round_result(prize, round_winners)
        self._say(f"Round '{prize.name}' finished with {len(round_winners)} winner(s).")

    def _show_summary(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes configured.")
            return
        grouped = self.result_manager.get_winners_by_prize(prizes)
        self._say("\n=== Winner Summary ===")
        any_winner = False
        for prize in prizes:
            self._say(f"{prize.name}:")
            winners = grouped.get(prize.name, [])
            if not winners:
                self._say("  (no winners)")
            for winner in winners:
                any_winner = True
                self._say(
                    f"  {winner.user.name} | {winner.user.department} | {prize.name}"
                )
        if not any_winner:
            self._say("No winners yet.")

    def _export_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        _, message = self.result_manager.export_to_csv(prizes)
        self._say(message)


def main() -> None:
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExited.")
