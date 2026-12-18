"""Command-line interface for the team building lottery system."""

from __future__ import annotations

from lottery_system.config import DRAWER_CHOICES
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

SEPARATOR = "=" * 64


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotterySystemCLI:
    """Interactive command-line controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery_manager: LotteryManager | None = None
        self.result_manager: ResultManager | None = None

    # ------------------------------------------------------------------ helpers
    def _ask(self, prompt: str) -> str:
        return input(prompt).strip()

    @staticmethod
    def _print_menu() -> None:
        print()
        print(SEPARATOR)
        print("  Company Team Building Smart Lottery System")
        print(SEPARATOR)
        print("  1. Load participant list")
        print("  2. View department groups")
        print("  3. Prize configuration")
        print("  4. Start lottery")
        print("  5. View results")
        print("  6. Export results (txt/CSV)")
        print("  0. Exit")

    @staticmethod
    def _print_prizes(prizes: list[Prize]) -> None:
        if not prizes:
            print("  (no prizes configured)")
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "None"
            avoid = ", ".join(prize.avoid_groups) or "None"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Drawer: {drawer} | Avoid groups: {avoid}"
            )

    # ------------------------------------------------------------- main loop
    def run(self) -> None:
        print("Welcome to the Smart Lottery System.")
        while True:
            self._print_menu()
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._load_list()
            elif choice == "2":
                self._show_groups()
            elif choice == "3":
                self._prize_menu()
            elif choice == "4":
                self._start_lottery()
            elif choice == "5":
                self._show_results()
            elif choice == "6":
                self._export_results()
            elif choice == "0":
                print("Goodbye!")
                break
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------- list management
    def _load_list(self) -> None:
        print("  1. Built-in default team building list")
        print("  2. Upload custom txt list (format: Name,Department Group per line)")
        print("  0. Cancel")
        choice = self._ask("Select list source: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        if not users and errors:
            self._report_errors(errors)
            print("No data could be loaded.")
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if errors or duplicates:
            self._report_errors(errors)
            for dup in duplicates:
                print(
                    f"Duplicate Name: '{dup.name}' ({dup.department}) "
                    "- later occurrence will be removed"
                )
            print("  1. Remove invalid/duplicate data and continue")
            print("  2. Terminate upload")
            decision = self._ask("Select an option: ")
            if decision != "1":
                print("Upload terminated. Previous list (if any) is unchanged.")
                return

        if not valid:
            print("No valid participants found. List not loaded.")
            return

        self.users = valid
        print(f"Loaded {len(valid)} participants successfully.")

    @staticmethod
    def _report_errors(errors: list[str]) -> None:
        for error in errors:
            print(error)

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded. Please load a list first.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for department, count in info.items():
            print(f"  {department}: {count} people")
        print(f"Total: {len(self.users)} people in {len(info)} groups")

    # ------------------------------------------------------ prize management
    def _prize_menu(self) -> None:
        while True:
            print()
            print("Current prize sequence:")
            self._print_prizes(self.prize_manager.get_prizes())
            print("  1. Load preset prize library")
            print("  2. Add custom prize")
            print("  3. Reorder prizes")
            print("  0. Back")
            choice = self._ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"Skipped: {error}")
                print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            print("Prize name must not be empty.")
            return
        raw_quantity = self._ask("Quantity: ")
        try:
            quantity = int(raw_quantity)
        except ValueError:
            print("Quantity must be an integer.")
            return

        raw_groups = self._ask("Avoid groups (comma-separated, blank for none): ")
        groups = [g.strip() for g in raw_groups.split(",") if g.strip()]

        print("Associated lottery person:")
        for index, drawer in enumerate(DRAWER_CHOICES, start=1):
            print(f"  {index}. {drawer}")
        print("  0. None")
        raw_drawer = self._ask("Select a person (number or name, blank for none): ")
        drawer: str | None
        if not raw_drawer or raw_drawer == "0":
            drawer = None
        elif raw_drawer.isdigit() and 1 <= int(raw_drawer) <= len(DRAWER_CHOICES):
            drawer = DRAWER_CHOICES[int(raw_drawer) - 1]
        else:
            drawer = raw_drawer

        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize added: {prize.name}")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes to reorder.")
            return
        raw = self._ask(
            "Enter new order as serial numbers separated by spaces (e.g. 2 1 3): "
        )
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            print("Invalid input: serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
        else:
            print(f"Invalid order: please enter each of 1..{len(prizes)} exactly once.")

    # ---------------------------------------------------------- lottery flow
    def _start_lottery(self) -> None:
        if not self.users:
            print("No participant list loaded. Please load a list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Please configure prizes first.")
            return
        if self.result_manager and self.result_manager.get_all_winners():
            confirm = self._ask("A previous lottery exists. Start a new session? (y/n): ")
            if confirm.lower() != "y":
                return

        self.lottery_manager = LotteryManager(self.users)
        self.result_manager = ResultManager()

        print()
        print(SEPARATOR)
        print("Lottery started!")
        print(SEPARATOR)
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, len(prizes), prize)

        print()
        print(SEPARATOR)
        print("All rounds completed. Final winner list:")
        print(SEPARATOR)
        self._show_results()

    def _run_round(self, index: int, total: int, prize: Prize) -> None:
        lottery = self.lottery_manager
        results = self.result_manager
        assert lottery is not None and results is not None

        print()
        print(SEPARATOR)
        print(f"Round {index}/{total}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {lottery.describe_rules(prize)}")
        print(SEPARATOR)

        if lottery.eligible_count(prize) == 0:
            print("No eligible candidates for this round. Round skipped.")
            lottery.finish_round(prize)
            return

        drawn = 0
        while drawn < prize.quantity:
            prompt = (
                f"Currently drawing the {_ordinal(drawn + 1)} winner "
                f"({drawn}/{prize.quantity} done). "
                "[Enter] draw / 'pause' / 'terminate': "
            )
            command = self._ask(prompt).lower()
            if command == "terminate":
                print("Round terminated by operator.")
                break
            if command == "pause":
                if not self._pause_loop():
                    print("Round terminated by operator.")
                    break
            elif command not in ("", "continue", "draw"):
                print("Unknown command. Use Enter, 'pause' or 'terminate'.")
                continue

            user = lottery.draw_one(prize)
            if user is None:
                print("No more eligible candidates. Round ends.")
                break
            results.add_winner(user, prize)
            drawn += 1
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        round_winners = lottery.finish_round(prize)
        print()
        print(f"Results of round {index} ({prize.name}):")
        if not round_winners:
            print("  (no winners)")
        for position, user in enumerate(round_winners, start=1):
            print(f"  {position}. {user.name} ({user.department})")

    def _pause_loop(self) -> bool:
        """Hold the lottery until 'continue' (True) or 'terminate' (False)."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = self._ask("(paused) > ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            print("Please enter 'continue' or 'terminate'.")

    # ---------------------------------------------------------------- results
    def _show_results(self) -> None:
        if not self.result_manager or not self.result_manager.get_all_winners():
            print("No lottery results yet.")
            return
        grouped = self.result_manager.get_winners_by_prize(self.prize_manager.get_prizes())
        for prize_name, winners in grouped.items():
            if not winners:
                continue
            print(f"[{prize_name}]")
            for winner in winners:
                print(
                    f"  {winner.name}, {winner.department}, {winner.prize_name} "
                    f"(won at {winner.won_at:%H:%M:%S})"
                )

    def _export_results(self) -> None:
        if not self.result_manager or not self.result_manager.get_all_winners():
            print("No lottery results to export.")
            return
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message if success else message)


def main() -> None:
    """Entry point for the interactive lottery program."""
    cli = LotterySystemCLI()
    try:
        cli.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting lottery system.")


if __name__ == "__main__":
    main()
