"""Command-line interaction for the lottery process."""
from __future__ import annotations

import re

from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import (
    ResultManager,
    Winner,
    sort_prizes_by_level,
)
from lottery_system.models import Prize, User

MENU = """
========== Main Menu ==========
1. Load participant list
2. View department groups
3. Load preset prizes
4. Add custom prize
5. View prizes
6. Reorder prizes
7. Start lottery
8. Exit
"""


def ordinal(number: int) -> str:
    """Return the English ordinal form of a number, e.g. 1st, 2nd, 11th."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryCLI:
    """Interactive command-line application."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ----- input helpers -------------------------------------------------

    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    # ----- main loop -----------------------------------------------------

    def run(self) -> None:
        print("=" * 60)
        print("Company Team Building - Smart Lottery System")
        print("=" * 60)
        handlers = {
            "1": self._load_list,
            "2": self._show_groups,
            "3": self._load_default_prizes,
            "4": self._add_prize,
            "5": self._show_prizes,
            "6": self._reorder_prizes,
            "7": self._start_lottery,
        }
        while True:
            print(MENU)
            choice = self._ask("Select an option: ")
            if choice in ("8", "exit", "quit"):
                print("Goodbye!")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    # ----- list management -----------------------------------------------

    def _load_list(self) -> None:
        print("Choose list source:")
        print("  1. Built-in default team building list")
        print("  2. Custom txt file (each line: Name,Department Group)")
        choice = self._ask("Select 1 or 2: ")

        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter the txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Invalid choice. List not loaded.")
            return

        valid, duplicates = self.list_manager.validate_users(users)

        if errors or duplicates:
            for error in errors:
                print(error)
            for dup in duplicates:
                print(f"Duplicate Name: '{dup.name}' ({dup.department}) was ignored.")
            print(
                "Type 'remove' to discard invalid/duplicate entries and continue, "
                "or 'terminate' to abort the upload."
            )
            while True:
                command = self._ask("Your choice (remove/terminate): ").lower()
                if command == "remove":
                    break
                if command == "terminate":
                    print("Upload terminated. Previous list (if any) is kept.")
                    return

        if not valid:
            print("No valid participants found. List not loaded.")
            return

        self.users = valid
        self.lottery = LotteryManager(valid)
        print(f"Loaded {len(valid)} participants.")
        self._show_groups()

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        groups = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for department in sorted(groups):
            print(f"  {department}: {groups[department]} people")
        print(f"Total: {len(self.users)} people")

    # ----- prize configuration -------------------------------------------

    def _load_default_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        if errors:
            for error in errors:
                print(f"Skipped: {error}")
        else:
            print("Preset prizes loaded.")

    def _add_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer. Prize not added.")
            return
        groups_text = self._ask(
            "Avoidance groups (comma-separated, leave empty for none): "
        )
        groups = [group.strip() for group in groups_text.split(",") if group.strip()]
        drawer = self._ask("Associated lottery person (leave empty for none): ")
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer or None)
        except ValueError as exc:
            print(f"Prize not added: {exc}")
            return
        print(f"Prize '{name}' added.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Prizes (lottery order):")
        for index, prize in enumerate(prizes, start=1):
            print(f"  {index}. {self._format_prize(prize)}")

    @staticmethod
    def _format_prize(prize: Prize) -> str:
        groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
        drawer = prize.associated_drawer or "None"
        return (
            f"{prize.name} | Quantity: {prize.quantity} | "
            f"Avoid groups: {groups} | Lottery person: {drawer}"
        )

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask(
            "Enter the new order as serial numbers separated by spaces (e.g. 2 1 3): "
        )
        tokens = [token for token in re.split(r"[\s,]+", text) if token]
        try:
            order = [int(token) for token in tokens]
        except ValueError:
            print("Invalid input: serial numbers must be integers. Order unchanged.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
        else:
            print("Invalid order: each serial number must appear exactly once. Order unchanged.")

    # ----- lottery process -----------------------------------------------

    def _start_lottery(self) -> None:
        if not self.users or self.lottery is None:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        print(f"\nLottery started with {len(prizes)} round(s).")
        print("Commands during a draw: [Enter]=draw next winner, 'pause', 'terminate' (skip round).")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, prize)

        self._print_final_summary(prizes)
        answer = self._ask("Export the winner list to a file? (y/n): ").lower()
        if answer in ("y", "yes"):
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)

    def _run_round(self, index: int, prize: Prize) -> list[Winner]:
        assert self.lottery is not None
        print(f"\n--- Round {index}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {self.lottery.describe_rules(prize)}")

        round_winners: list[Winner] = []
        while len(round_winners) < prize.quantity:
            command = self._ask("[Enter]=draw | pause | terminate: ").lower()

            if command == "terminate":
                print("Round terminated and skipped.")
                break
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                if not self._wait_while_paused():
                    print("Round terminated and skipped.")
                    break
                continue
            if command == "continue":
                print("Lottery is not paused.")
                continue
            if command != "":
                print("Unknown command. Press Enter to draw, or type pause / terminate.")
                continue

            position = len(round_winners) + 1
            print(f"Currently drawing the {ordinal(position)} winner...")
            user = self.lottery.draw(prize)
            if user is None:
                print("No eligible participants remain for this prize.")
                break
            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        print(f"Round {index} results:")
        if not round_winners:
            print("  (no winners)")
        for winner in round_winners:
            print(f"  {winner.order}. {winner.user.name} ({winner.user.department})")
        return round_winners

    @staticmethod
    def _wait_while_paused() -> bool:
        """Block while paused. Returns True on 'continue', False on 'terminate'."""
        while True:
            command = input("(paused) ").strip().lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            print("Type 'continue' to resume or 'terminate' to end this round.")

    def _print_final_summary(self, prizes: list[Prize]) -> None:
        print("\n========== Final Winner List ==========")
        grouped = self.result_manager.get_winners_by_prize(prizes)
        for prize in sort_prizes_by_level(prizes):
            winners = grouped.get(prize.name, [])
            print(f"\n{prize.name}")
            if not winners:
                print("  (no winners)")
            for position, winner in enumerate(winners, start=1):
                print(f"  {position}. {winner.user.name} ({winner.user.department})")


def main() -> int:
    """Application entry point."""
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the lottery system.")
    return 0
