"""Command-line interface for the lottery system."""

from typing import List, Optional, Tuple

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.lottery_process import (
    STATE_PAUSED,
    LotteryProcess,
)
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: List[User] = []
        self.result_manager = ResultManager()
        self.lottery_manager: Optional[LotteryManager] = None
        self.process = LotteryProcess()
        self.lottery_done = False

    # ----- main loop -------------------------------------------------------

    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 60)
        try:
            while True:
                self._print_main_menu()
                choice = input("Select an option: ").strip()
                if choice == "1":
                    self.load_list()
                elif choice == "2":
                    self.show_groups()
                elif choice == "3":
                    self.manage_prizes()
                elif choice == "4":
                    self.start_lottery()
                elif choice == "5":
                    self.show_results()
                elif choice == "6":
                    self.export_results()
                elif choice == "0":
                    print("Goodbye!")
                    break
                else:
                    print("Invalid option, please try again.")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")

    def _print_main_menu(self) -> None:
        print("\n----- Main Menu -----")
        print("1. Load participant list")
        print("2. View department groups")
        print("3. Manage prizes")
        print("4. Start lottery")
        print("5. View winner results")
        print("6. Export winner list")
        print("0. Exit")

    def _ask_choice(self, prompt: str, options: Tuple[str, ...]) -> str:
        while True:
            value = input(prompt).strip().lower()
            if value in options:
                return value
            print(f"Please enter one of: {', '.join(options)}")

    # ----- list management -------------------------------------------------

    def load_list(self) -> None:
        print("1. Built-in default team building list")
        print("2. Custom txt file (each line: Name,Department Group)")
        choice = input("Select source: ").strip()
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = input("Enter txt file path: ").strip().strip('"')
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Invalid selection.")
            return

        if errors:
            print("Validation problems found:")
            for err in errors:
                print("  " + err)
            print(f"{len(users)} valid record(s) parsed.")
            decision = self._ask_choice(
                "Enter 'r' to remove invalid data and continue, 't' to terminate upload: ",
                ("r", "t"),
            )
            if decision == "t":
                print("Upload terminated. Current list unchanged.")
                return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names found (later entries):")
            for user in duplicates:
                print(f"  {user.name} ({user.department})")
            decision = self._ask_choice(
                "Enter 'r' to remove duplicate entries and continue, 't' to terminate upload: ",
                ("r", "t"),
            )
            if decision == "t":
                print("Upload terminated. Current list unchanged.")
                return

        if not valid:
            print("No valid participants loaded.")
            return
        self.users = valid
        print(f"Loaded {len(valid)} participant(s).")

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for group, count in info.items():
            print(f"  {group}: {count} person(s)")
        print(f"Total: {len(self.users)} participant(s) in {len(info)} group(s).")

    # ----- prize management ------------------------------------------------

    def manage_prizes(self) -> None:
        while True:
            print("\n----- Prize Management -----")
            print("1. View prizes")
            print("2. Load preset prize library")
            print("3. Add custom prize")
            print("4. Reorder lottery sequence")
            print("0. Back")
            choice = input("Select option: ").strip()
            if choice == "1":
                self._show_prizes()
            elif choice == "2":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for err in errors:
                        print("  " + err)
                else:
                    print("Preset prizes loaded.")
            elif choice == "3":
                self._add_prize_interactive()
            elif choice == "4":
                self._reorder_interactive()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for idx, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) or "-"
            drawer = prize.associated_drawer or "-"
            print(f"{idx}. {prize.name} | quantity: {prize.quantity} | "
                  f"lottery person: {drawer} | avoid groups: {avoid}")

    def _add_prize_interactive(self) -> None:
        name = input("Prize name: ").strip()
        try:
            quantity = int(input("Quantity: ").strip())
        except ValueError:
            print("Quantity must be an integer.")
            return
        drawer = input("Associated lottery person (blank for none): ").strip() or None

        groups = self._unique_groups()
        avoid: List[str] = []
        if groups:
            print("Available department groups:")
            for i, g in enumerate(groups, start=1):
                print(f"  {i}. {g}")
        raw = input("Avoidance groups (comma-separated numbers or names, blank for none): ").strip()
        if raw:
            for token in [t.strip() for t in raw.split(",") if t.strip()]:
                if token.isdigit() and groups and 1 <= int(token) <= len(groups):
                    avoid.append(groups[int(token) - 1])
                elif token.isdigit():
                    print(f"Ignored invalid group number: {token}")
                else:
                    avoid.append(token)

        try:
            self.prize_manager.add_prize(name, quantity, avoid, drawer)
            print("Prize added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _unique_groups(self) -> List[str]:
        seen = []
        for user in self.users:
            if user.department not in seen:
                seen.append(user.department)
        return seen

    def _reorder_interactive(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes to reorder.")
            return
        self._show_prizes()
        raw = input("Enter new order as serial numbers separated by spaces (blank to cancel): ").strip()
        if not raw:
            return
        try:
            order = [int(x) for x in raw.split()]
        except ValueError:
            print("Invalid input: use integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
            self._show_prizes()
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # ----- lottery ---------------------------------------------------------

    def start_lottery(self) -> None:
        if not self.users:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.result_manager.get_winners():
            confirm = self._ask_choice("Previous results will be cleared. Continue? (y/n): ", ("y", "n"))
            if confirm == "n":
                return

        self.result_manager = ResultManager()
        self.lottery_manager = LotteryManager(self.users)
        self.process = LotteryProcess()
        self.process.start()
        self.lottery_done = False

        print("\n========== Lottery Started ==========")
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, total, prize)
        self.process.finish()
        self.lottery_done = True
        print("\n========== Lottery Finished ==========")
        self._print_summary(prizes)

    def _run_round(self, index: int, total: int, prize: Prize) -> None:
        assert self.lottery_manager is not None
        print(f"\n--- Round {index}/{total}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        print(f"Lottery person: {prize.associated_drawer or 'None (general draw)'}")
        print(f"Rules: {self.lottery_manager.describe_rules(prize)}")
        print("Commands: Enter = draw next, 'pause', 'continue', 'terminate' (skip round)")

        self.process.start_round(index)
        drawn = 0
        while drawn < prize.quantity and not self.process.terminate_requested:
            if self.process.is_paused:
                raw = input("Paused - type 'continue' to resume or 'terminate' to skip: ")
            else:
                raw = input(f"[{drawn}/{prize.quantity}] Press Enter to draw, or type a command: ")
            raw = raw.strip()

            if raw:
                print(self.process.apply_command(raw))
                continue
            if self.process.is_paused:
                print("Lottery is paused. Type 'continue' to resume.")
                continue

            position = self.process.next_winner()
            print(f"Currently drawing the {ordinal(position)} winner...")
            user = self.lottery_manager.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize; round ends early.")
                break
            drawn += 1
            self.result_manager.add_winner(user, prize)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        terminated = self.process.terminate_requested
        self.process.end_round()
        if terminated:
            print(f"Round terminated by operator. Drawn {drawn} of {prize.quantity}.")
        else:
            print(f"Round finished. Drawn {drawn} of {prize.quantity}.")

    def _print_summary(self, prizes: List[Prize]) -> None:
        winners = self.result_manager.get_sorted_winners(prizes)
        print("\n========== Winner List ==========")
        if not winners:
            print("No winners.")
            return
        current = None
        for w in winners:
            if w.prize_name != current:
                current = w.prize_name
                print(f"\n[{current}]")
            print(f"  #{w.winning_order} {w.name} ({w.department})")

    def show_results(self) -> None:
        if not self.lottery_done and not self.result_manager.get_winners():
            print("No lottery results yet.")
            return
        self._print_summary(self.prize_manager.get_prizes())

    def export_results(self) -> None:
        if not self.result_manager.get_winners():
            print("No winners to export.")
            return
        _, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> None:
    LotteryCLI().run()
