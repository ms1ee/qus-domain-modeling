"""Command-line interface for the lottery system."""

from __future__ import annotations

from typing import Callable

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.lottery_process import LotteryProcess
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


class LotteryCLI:
    """Interactive console application driving all modules."""

    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[[str], None] = print,
    ) -> None:
        self._input = input_func
        self._print = output_func
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery_manager: LotteryManager | None = None
        self.lottery_finished = False

    # ----- helpers -------------------------------------------------------

    def _ask(self, prompt: str) -> str:
        return self._input(prompt).strip()

    def _ask_int(self, prompt: str, minimum: int, maximum: int | None = None) -> int:
        while True:
            raw = self._ask(prompt)
            try:
                value = int(raw)
            except ValueError:
                self._print("Please enter a valid integer.")
                continue
            if value < minimum or (maximum is not None and value > maximum):
                self._print(f"Please enter a number between {minimum} and {maximum if maximum is not None else 'any'}.")
                continue
            return value

    def _show_groups(self) -> None:
        groups = self.list_manager.get_group_info(self.users)
        self._print("\nDepartment groups:")
        if not groups:
            self._print("  (no groups)")
        for department, count in groups.items():
            self._print(f"  {department}: {count} member(s)")

    # ----- entry -----------------------------------------------------------

    def run(self) -> None:
        self._print("=== Company Team Building Smart Lottery System ===")
        if not self._setup_participants():
            self._print("Program ended.")
            return
        self._prize_menu()
        self._print("Goodbye!")

    # ----- participant list -------------------------------------------------

    def _setup_participants(self) -> bool:
        while True:
            self._print("\n[Participant List]")
            self._print("1. Load built-in default list")
            self._print("2. Upload custom txt list")
            self._print("0. Exit")
            choice = self._ask("Select: ")
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
                if self._accept_list(users, errors):
                    return True
            elif choice == "2":
                path = self._ask("Enter path of the txt file (format: name,department per line): ")
                users, errors = self.list_manager.load_custom_list(path)
                if not users and not errors:
                    self._print("The file contains no participants.")
                    continue
                if self._accept_list(users, errors):
                    return True
            elif choice == "0":
                return False
            else:
                self._print("Invalid option.")

    def _accept_list(self, users: list[User], errors: list[str]) -> bool:
        valid, duplicates = self.list_manager.validate_users(users)
        issues = list(errors) + [
            f"Duplicate Name: '{user.name}' ({user.department}) appears more than once"
            for user in duplicates
        ]

        if issues:
            self._print(f"Found {len(issues)} issue(s):")
            for issue in issues:
                self._print(f"  - {issue}")
            while True:
                action = self._ask(
                    "[r] remove invalid/duplicate data and continue, "
                    "[m] manually remove names, [t] terminate upload: "
                ).lower()
                if action == "r":
                    break
                if action == "m":
                    raw = self._ask("Enter names to remove (comma-separated): ")
                    remove = {item.strip().casefold() for item in raw.split(",") if item.strip()}
                    before = len(valid)
                    valid = [user for user in valid if user.name.strip().casefold() not in remove]
                    self._print(f"Removed {before - len(valid)} participant(s) manually.")
                    break
                if action == "t":
                    self._print("Upload terminated.")
                    return False
                self._print("Invalid option.")

        if not valid:
            self._print("No valid participants remain.")
            return False

        self.users = valid
        self.lottery_manager = None
        self._print(f"Loaded {len(valid)} participant(s).")
        self._show_groups()
        return True

    # ----- prize configuration ----------------------------------------------

    def _prize_menu(self) -> None:
        while True:
            self._print("\n[Prize Configuration]")
            self._print("1. Load default prize library")
            self._print("2. Add custom prize")
            self._print("3. Set avoidance groups for a prize")
            self._print("4. Set lottery person for a prize")
            self._print("5. View prizes")
            self._print("6. Reorder lottery sequence")
            self._print("7. View department groups")
            self._print("8. Start lottery")
            self._print("0. Exit")
            choice = self._ask("Select: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        self._print(f"Error: {error}")
                else:
                    self._print("Default prize library loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._set_avoid_groups()
            elif choice == "4":
                self._set_lottery_person()
            elif choice == "5":
                self._show_prizes()
            elif choice == "6":
                self._reorder_prizes()
            elif choice == "7":
                self._show_groups()
            elif choice == "8":
                if self._start_lottery():
                    return
            elif choice == "0":
                return
            else:
                self._print("Invalid option.")

    def _show_prizes(self) -> list[Prize]:
        prizes = self.prize_manager.get_prizes()
        self._print("\nCurrent lottery sequence:")
        if not prizes:
            self._print("  (no prizes configured)")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "-"
            drawer = prize.associated_drawer or "-"
            self._print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {drawer} | avoid groups: {avoid}"
            )
        return prizes

    def _select_groups(self) -> list[str]:
        groups = list(self.list_manager.get_group_info(self.users).keys())
        if not groups:
            return []
        self._print("Available department groups:")
        for index, group in enumerate(groups, start=1):
            self._print(f"  {index}. {group}")
        raw = self._ask("Enter group numbers (comma-separated), or leave blank for none: ")
        selected: list[str] = []
        for token in raw.split(","):
            token = token.strip()
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(groups):
                group = groups[int(token) - 1]
                if group not in selected:
                    selected.append(group)
            else:
                self._print(f"Ignoring invalid group number: '{token}'")
        return selected

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity = self._ask_int("Quantity: ", minimum=1)
        drawer = self._ask("Associated lottery person (leave blank for none): ") or None
        groups = self._select_groups()
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            self._print(f"Prize '{name.strip()}' added.")
        except ValueError as exc:
            self._print(f"Error: {exc}")

    def _set_avoid_groups(self) -> None:
        prizes = self._show_prizes()
        if not prizes:
            return
        index = self._ask_int("Prize number: ", 1, len(prizes))
        groups = self._select_groups()
        if self.prize_manager.set_avoid_groups(index - 1, groups):
            self._print("Avoidance groups updated.")
        else:
            self._print("Failed to update avoidance groups.")

    def _set_lottery_person(self) -> None:
        prizes = self._show_prizes()
        if not prizes:
            return
        index = self._ask_int("Prize number: ", 1, len(prizes))
        drawer = self._ask("Lottery person name (leave blank for none): ")
        if self.prize_manager.set_associated_drawer(index - 1, drawer or None):
            self._print("Lottery person updated.")
        else:
            self._print("Failed to update lottery person.")

    def _reorder_prizes(self) -> None:
        prizes = self._show_prizes()
        if not prizes:
            return
        raw = self._ask(f"Enter new sequence as serial numbers (1-{len(prizes)}) separated by spaces: ")
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            self._print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._print("Lottery sequence updated.")
            self._show_prizes()
        else:
            self._print("Invalid sequence: every prize number must appear exactly once.")

    # ----- lottery ------------------------------------------------------------

    def _start_lottery(self) -> bool:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured. Please load or add prizes first.")
            return False
        if self.lottery_finished:
            self._print("The lottery has already been completed.")
            return False
        if not self.users:
            self._print("No participants loaded.")
            return False

        confirm = self._ask("Start the lottery now? (y/n): ").lower()
        if confirm != "y":
            return False

        if self.lottery_manager is None:
            self.lottery_manager = LotteryManager(self.users)
        process = LotteryProcess(
            self.lottery_manager,
            self.result_manager,
            input_func=self._ask,
            output_func=self._print,
        )
        process.run(prizes)
        self.lottery_finished = True

        self._show_summary(prizes)
        self._export_prompt(prizes)
        return True

    def _show_summary(self, prizes: list[Prize]) -> None:
        self._print("\n=== Final Winner List (by prize level, high to low) ===")
        by_prize = self.result_manager.get_winners_by_prize(prizes)
        for prize_name, winners in by_prize.items():
            self._print(f"\n{prize_name}")
            if not winners:
                self._print("  (no winners)")
            for winner in winners:
                self._print(
                    f"  {winner.winning_order}. {winner.user.name} "
                    f"({winner.user.department}) - {prize_name}"
                )

    def _export_prompt(self, prizes: list[Prize]) -> None:
        answer = self._ask("Export the winner list to a txt file? (y/n): ").lower()
        if answer == "y":
            _, message = self.result_manager.export_to_csv(prizes)
            self._print(message)


def main() -> None:
    """Application entry point."""
    cli = LotteryCLI()
    try:
        cli.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")


if __name__ == "__main__":
    main()
