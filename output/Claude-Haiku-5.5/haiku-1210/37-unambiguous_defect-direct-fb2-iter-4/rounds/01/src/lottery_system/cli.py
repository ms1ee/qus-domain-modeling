"""Command-line interface: list setup, prize configuration, lottery control and results."""

import queue
import sys
import threading
import time

from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

_EOF = object()


class InputReader:
    """Reads stdin in a background thread so lottery commands can be polled without blocking."""

    def __init__(self, stream=None) -> None:
        self._stream = stream if stream is not None else sys.stdin
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._pump, name="stdin-reader", daemon=True)
        self._thread.start()

    def _pump(self) -> None:
        while True:
            try:
                line = self._stream.readline()
            except (OSError, ValueError):
                line = ""
            if not line:
                self._queue.put(_EOF)
                return
            self._queue.put(line.rstrip("\r\n"))

    def readline(self) -> str | None:
        """Block until a line is available. Returns None when input is closed."""
        item = self._queue.get()
        if item is _EOF:
            self._queue.put(_EOF)
            return None
        return item

    def poll(self) -> str | None:
        """Return a pending line without blocking, or None if none is available."""
        try:
            item = self._queue.get_nowait()
        except queue.Empty:
            return None
        if item is _EOF:
            self._queue.put(_EOF)
            return None
        return item


def _ordinal(number: int) -> str:
    if 11 <= number % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemCLI:
    """Interactive command-line application."""

    def __init__(self, reader: InputReader | None = None, round_delay: float = 0.6) -> None:
        self.reader = reader if reader is not None else InputReader()
        self.round_delay = round_delay
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users = []
        self.result_manager = ResultManager()
        self.lottery: LotteryManager | None = None
        self._round_prizes = []
        self._has_results = False

    # ----- input helpers -------------------------------------------------

    def ask(self, prompt: str) -> str:
        print(prompt, end="", flush=True)
        value = self.reader.readline()
        if value is None:
            raise EOFError
        return value.strip()

    # ----- main loop -----------------------------------------------------

    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 60)
        try:
            while True:
                self._print_main_menu()
                choice = self.ask("Select an option: ")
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
                elif choice == "0":
                    print("Goodbye!")
                    break
                else:
                    print("Invalid option, please try again.")
        except EOFError:
            print("\nInput closed. Exiting.")

    def _print_main_menu(self) -> None:
        print()
        print("----- Main Menu -----")
        print("1. Load participant list")
        print("2. View department groups")
        print("3. Configure prizes")
        print("4. Start lottery")
        print("5. View results / export")
        print("0. Exit")

    # ----- list management -----------------------------------------------

    def _load_list(self) -> None:
        print("1. Built-in default team building list")
        print("2. Custom txt list (format per line: Name,Department)")
        choice = self.ask("Select source: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self.ask("Enter txt file path: ").strip('"')
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Cancelled.")
            return

        valid, duplicates = self.list_manager.validate_users(users)
        problems = list(errors) + [
            f"Duplicate name: {user.name} ({user.department})" for user in duplicates
        ]
        if problems:
            print(f"Found {len(problems)} problem(s):")
            for problem in problems:
                print(f"  - {problem}")
            print("Type 'remove' to delete invalid/duplicate data and keep valid entries,")
            decision = self.ask("or 'terminate' to cancel the upload: ").lower()
            if decision != "remove":
                print("Upload terminated. No changes were made.")
                return

        if not valid:
            print("No valid users found. The list was not loaded.")
            return

        self.users = valid
        print(f"Loaded {len(valid)} participant(s).")
        self._show_groups()

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for department, count in info.items():
            print(f"  {department}: {count} people")
        print(f"Total: {len(self.users)} people in {len(info)} group(s).")

    # ----- prize configuration -------------------------------------------

    def _prize_menu(self) -> None:
        while True:
            print()
            print("----- Prize Configuration -----")
            print("1. Load default prize library")
            print("2. Add custom prize")
            print("3. View prizes")
            print("4. Reorder prizes")
            print("0. Back")
            choice = self.ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(error)
                if not errors:
                    print("Default prize library loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._show_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Lottery order:")
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Avoid groups: {groups} | Lottery person: {drawer}"
            )

    def _add_custom_prize(self) -> None:
        name = self.ask("Prize name: ")
        if not name:
            print("Prize name cannot be empty.")
            return
        quantity_text = self.ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be a positive integer.")
            return
        if quantity < 1:
            print("Quantity must be a positive integer.")
            return

        if self.users:
            groups = sorted({user.department for user in self.users})
            print("Available groups: " + ", ".join(groups))
        groups_text = self.ask("Avoidance groups (comma-separated, blank for none): ")
        avoid_groups = [part.strip() for part in groups_text.split(",") if part.strip()]
        drawer = self.ask("Associated lottery person (blank for none): ")

        try:
            self.prize_manager.add_prize(
                name, quantity, avoid_groups=avoid_groups, associated_drawer=drawer or None
            )
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize '{name}' added.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = self.ask(
            "Enter new order as serial numbers separated by spaces (e.g. 2 1 3): "
        )
        try:
            order = [int(part) for part in text.replace(",", " ").split()]
        except ValueError:
            print("Invalid input: serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._show_prizes()
        else:
            print("Invalid order: every prize number must appear exactly once.")

    # ----- lottery -------------------------------------------------------

    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self._has_results:
            confirm = self.ask("Starting a new lottery clears previous results. Continue? (y/n): ")
            if confirm.lower() not in ("y", "yes"):
                print("Cancelled.")
                return

        self.result_manager = ResultManager()
        self.lottery = LotteryManager(self.users)
        self._round_prizes = prizes
        self._has_results = True

        print()
        print(f"Lottery ready: {len(prizes)} round(s).")
        self.ask("Press Enter to start the lottery...")

        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, prize)

        self._print_summary(prizes)
        answer = self.ask("Export results to file now? (y/n): ")
        if answer.lower() in ("y", "yes"):
            self._export(prizes)

    def _run_round(self, round_no: int, prize) -> list:
        print()
        print(f"===== Round {round_no}: {prize.name} =====")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {self.lottery.describe_rules(prize)}")
        print("Commands: 'pause' to interrupt, 'continue' to resume, 'terminate' to end this round.")

        winners = []
        drawn = 0
        paused = False
        terminated = False

        while drawn < prize.quantity and not terminated:
            command = self.reader.poll()
            while command is not None:
                action = command.strip().lower()
                if action == "pause":
                    if not paused:
                        paused = True
                        print("[Paused] Type 'continue' to resume or 'terminate' to end this round.")
                elif action == "continue":
                    if paused:
                        paused = False
                        print("[Resumed]")
                elif action == "terminate":
                    terminated = True
                    break
                command = self.reader.poll()
            if terminated:
                break

            if paused:
                command = self.reader.readline()
                if command is None:
                    terminated = True
                    break
                action = command.strip().lower()
                if action == "continue":
                    paused = False
                    print("[Resumed]")
                elif action == "terminate":
                    terminated = True
                continue

            user = self.lottery.draw(prize)
            if user is None:
                print("No eligible candidates remain for this prize; the round ends early.")
                break

            drawn += 1
            print(f"Currently drawing the {_ordinal(drawn)} winner...")
            winner = self.result_manager.add_winner(user, prize)
            winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
            if self.round_delay > 0 and drawn < prize.quantity:
                time.sleep(self.round_delay)

        if terminated:
            print("Round terminated by operator.")
        print(f"Round {round_no} results:")
        for index, winner in enumerate(winners, start=1):
            print(f"  {index}. {winner.user.name} ({winner.user.department}) - {prize.name}")
        if not winners:
            print("  (no winners in this round)")
        return winners

    # ----- results -------------------------------------------------------

    def _print_summary(self, prizes) -> None:
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print()
        print("=" * 60)
        print("  Final Winner List (high to low prize level)")
        print("=" * 60)
        for prize_name, winners in grouped.items():
            print(prize_name)
            if not winners:
                print("  (no winners)")
            for index, winner in enumerate(winners, start=1):
                print(f"  {index}. {winner.user.name} ({winner.user.department})")

    def _show_results(self) -> None:
        if not self._has_results:
            print("No lottery results yet.")
            return
        self._print_summary(self._round_prizes)
        answer = self.ask("Export results to file? (y/n): ")
        if answer.lower() in ("y", "yes"):
            self._export(self._round_prizes)

    def _export(self, prizes) -> None:
        success, message = self.result_manager.export_to_csv(prizes)
        print(message)


def main() -> None:
    """Application entry point."""
    cli = LotterySystemCLI()
    try:
        cli.run()
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting.")
