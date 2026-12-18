"""Command-line interaction for the lottery system."""

from __future__ import annotations

from collections.abc import Callable

from lottery_system.models import LOTTERY_PERSONS, Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ordinal(number: int) -> str:
    """Return the English ordinal form of a positive integer (1st, 2nd, 11th...)."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryCLI:
    """Interactive text interface controlling list, prize and lottery processes."""

    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[[str], None] = print,
    ) -> None:
        self._input = input_func
        self._print = output_func
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self.results: ResultManager | None = None
        self.last_prizes: list[Prize] = []

    # ----------------------------------------------------------- io helpers
    def ask(self, prompt: str) -> str:
        return self._input(prompt).strip()

    def say(self, message: str = "") -> None:
        self._print(message)

    # ------------------------------------------------------------ main loop
    def run(self) -> int:
        self.say("=== Company Team Building Smart Lottery System ===")
        while True:
            self.say("\nMain Menu:")
            self.say("1. Load participant list")
            self.say("2. View department groups")
            self.say("3. Prize configuration")
            self.say("4. Start lottery")
            self.say("5. Export winner list")
            self.say("0. Exit")
            choice = self.ask("Select an option: ")
            if choice == "1":
                self.load_list_menu()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.prize_menu()
            elif choice == "4":
                self.start_lottery()
            elif choice == "5":
                self.export_results()
            elif choice == "0":
                self.say("Goodbye!")
                return 0
            else:
                self.say("Invalid option, please try again.")

    # ------------------------------------------------------------ list menu
    def load_list_menu(self) -> None:
        self.say("\n1. Load built-in default list")
        self.say("2. Upload custom txt list (format: Name,Department Group per line)")
        self.say("0. Back")
        choice = self.ask("Select an option: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self.ask("Enter the txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return
        self._finalize_list(users, errors)

    def _finalize_list(self, users: list[User], errors: list[str]) -> None:
        if errors:
            self.say("Format errors detected:")
            for error in errors:
                self.say(f"  - {error}")

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            self.say("Duplicate names detected (later occurrences):")
            for user in duplicates:
                self.say(f"  - {user.name} ({user.department})")

        if not errors and not duplicates:
            self.users = valid
            self.say(f"Loaded {len(valid)} participants.")
            return

        while True:
            choice = self.ask(
                "Enter 'r' to remove invalid/duplicate data and keep the rest, "
                "or 't' to terminate the upload: "
            ).lower()
            if choice == "r":
                if not valid:
                    self.say("No valid data remains. Upload terminated, previous list kept.")
                    return
                self.users = valid
                removed = len(errors) + len(duplicates)
                self.say(f"Removed {removed} invalid entries. Loaded {len(valid)} participants.")
                return
            if choice == "t":
                self.say("Upload terminated, previous list kept.")
                return
            self.say("Invalid choice, please enter 'r' or 't'.")

    # ---------------------------------------------------------- groups view
    def show_groups(self) -> None:
        if not self.users:
            self.say("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        self.say("\nDepartment groups:")
        for department, count in info.items():
            self.say(f"  {department}: {count} people")
        self.say(f"Total: {len(self.users)} people in {len(info)} groups")

    # --------------------------------------------------------- prize menu
    def prize_menu(self) -> None:
        while True:
            self.say("\nPrize configuration:")
            self.say("1. View prize list")
            self.say("2. Add custom prize")
            self.say("3. Set avoidance groups for a prize")
            self.say("4. Reorder prizes")
            self.say("5. Remove a prize")
            self.say("6. Load preset prize library")
            self.say("0. Back")
            choice = self.ask("Select an option: ")
            if choice == "1":
                self.show_prizes()
            elif choice == "2":
                self.add_prize_interactive()
            elif choice == "3":
                self.set_avoid_groups_interactive()
            elif choice == "4":
                self.reorder_interactive()
            elif choice == "5":
                self.remove_prize_interactive()
            elif choice == "6":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    self.say(f"  - {error}")
                self.say("Preset prizes loaded.")
            elif choice == "0":
                return
            else:
                self.say("Invalid option, please try again.")

    def show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self.say("No prizes configured.")
            return
        self.say("\nLottery order:")
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) or "None"
            drawer = prize.associated_drawer or "None"
            self.say(
                f"{index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Avoid groups: {groups} | Lottery person: {drawer}"
            )

    def _warn_unknown_groups(self, groups: list[str]) -> None:
        if not self.users:
            return
        known = {u.department.casefold() for u in self.users}
        for group in groups:
            if group.casefold() not in known:
                self.say(f"Warning: department group '{group}' does not exist in the current list.")

    def add_prize_interactive(self) -> None:
        name = self.ask("Prize name: ")
        try:
            quantity = int(self.ask("Quantity: "))
        except ValueError:
            self.say("Quantity must be an integer.")
            return
        raw_groups = self.ask("Avoidance groups (comma-separated, empty for none): ")
        groups = [group.strip() for group in raw_groups.split(",") if group.strip()]
        self._warn_unknown_groups(groups)
        self.say("Available lottery persons: " + ", ".join(LOTTERY_PERSONS))
        drawer = self.ask("Associated lottery person (empty for none): ")
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer or None)
            self.say("Prize added.")
        except ValueError as exc:
            self.say(f"Error: {exc}")

    def set_avoid_groups_interactive(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self.say("No prizes configured.")
            return
        self.show_prizes()
        try:
            index = int(self.ask("Prize serial number: ")) - 1
        except ValueError:
            self.say("Invalid serial number.")
            return
        raw_groups = self.ask("Avoidance groups (comma-separated, empty for none): ")
        groups = [group.strip() for group in raw_groups.split(",") if group.strip()]
        self._warn_unknown_groups(groups)
        if self.prize_manager.update_avoid_groups(index, groups):
            self.say("Avoidance groups updated.")
        else:
            self.say("Invalid serial number.")

    def reorder_interactive(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self.say("No prizes configured.")
            return
        self.show_prizes()
        raw = self.ask("Enter new order as serial numbers separated by spaces: ")
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            self.say("Invalid order, each item must be a serial number.")
            return
        if self.prize_manager.reorder_prizes(order):
            self.say("Prize order updated.")
        else:
            self.say("Invalid order: must contain every serial number exactly once.")

    def remove_prize_interactive(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self.say("No prizes configured.")
            return
        self.show_prizes()
        try:
            index = int(self.ask("Prize serial number to remove: ")) - 1
        except ValueError:
            self.say("Invalid serial number.")
            return
        if self.prize_manager.remove_prize(index):
            self.say("Prize removed.")
        else:
            self.say("Invalid serial number.")

    # ------------------------------------------------------------- lottery
    def start_lottery(self) -> None:
        if not self.users:
            self.say("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self.say("No prizes configured. Please configure prizes first.")
            return
        if self.results and self.results.get_winners():
            confirm = self.ask("Previous results will be cleared. Continue? (y/n): ").lower()
            if confirm != "y":
                return

        self.lottery = LotteryManager(self.users)
        self.results = ResultManager()
        self.last_prizes = prizes

        self.say("\nLottery started.")
        self.say("Press Enter to draw the next winner. Commands: 'pause', 'continue', 'terminate'.")
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, prize)

        self.show_final_results()
        if self.ask("Export the winner list now? (y/n): ").lower() == "y":
            self.export_results()

    def _run_round(self, round_no: int, prize: Prize) -> None:
        assert self.lottery is not None and self.results is not None
        rule = self.lottery.get_rule_description(prize)
        self.say(f"\n=== Round {round_no}: {prize.name} | Quantity: {prize.quantity} ===")
        self.say(f"Rule: {rule}")

        winners: list[User] = []
        paused = False
        while len(winners) < prize.quantity:
            if paused:
                command = self.ask(
                    "[PAUSED] Type 'continue' to resume or 'terminate' to end this round: "
                ).lower()
                if command == "continue":
                    paused = False
                    self.say("Lottery resumed.")
                elif command == "terminate":
                    self.say("Round terminated.")
                    break
                else:
                    self.say("Unknown command.")
                    continue

            self.say(f"Currently drawing the {ordinal(len(winners) + 1)} winner...")
            command = self.ask("Press Enter to draw (or 'pause' / 'terminate'): ").lower()
            if command == "pause":
                paused = True
                self.say("Lottery paused.")
                continue
            if command == "terminate":
                self.say("Round terminated.")
                break
            if command:
                self.say("Unknown command.")
                continue

            winner = self.lottery.draw_one(prize)
            if winner is None:
                self.say("No eligible participants remain for this prize.")
                break
            self.results.add_winner(winner, prize)
            winners.append(winner)
            self.say(
                f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!"
            )

        self.lottery.record_round(prize, winners)
        self.say(f"Round {round_no} finished: {len(winners)}/{prize.quantity} winner(s).")

    def show_final_results(self) -> None:
        if self.results is None:
            return
        grouped = self.results.get_winners_by_prize(self.last_prizes)
        self.say("\n=== Final Winner List ===")
        if not any(grouped.values()):
            self.say("No winners.")
            return
        for prize_name, winners in grouped.items():
            if not winners:
                continue
            self.say(f"[{prize_name}]")
            for winner in winners:
                self.say(
                    f"  #{winner.winning_order} {winner.user.name} "
                    f"({winner.user.department}) - {winner.winning_time}"
                )

    # -------------------------------------------------------------- export
    def export_results(self) -> None:
        if self.results is None or not self.results.get_winners():
            self.say("No lottery results to export.")
            return
        _, message = self.results.export_to_csv(self.last_prizes)
        self.say(message)


def main(argv: list[str] | None = None) -> int:
    """Program entry point."""
    cli = LotteryCLI()
    try:
        return cli.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0
