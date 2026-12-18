"""Command-line interface and lottery process control."""

from __future__ import annotations

import queue
import sys
import threading
import time

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager, describe_prize_rules
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

DRAW_DELAY_SECONDS = 0.3
BANNER = "=" * 60 + "\n  Company Team Building Smart Lottery System\n" + "=" * 60


def ordinal(number: int) -> str:
    """Return an English ordinal such as 1st, 2nd, 11th."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class InputReader:
    """Reads stdin in a background thread so commands can be polled during a draw."""

    def __init__(self, stream=None) -> None:
        self._stream = stream or sys.stdin
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while True:
            try:
                line = self._stream.readline()
            except (OSError, ValueError):
                line = ""
            if line == "":
                self._queue.put(None)
                return
            self._queue.put(line.rstrip("\r\n"))

    @staticmethod
    def _convert(item: str | None) -> str:
        if item is None:
            raise EOFError
        return item.strip().lower()

    def ask(self, prompt: str = "") -> str:
        """Print a prompt and wait for one line of input (stripped)."""
        print(prompt, end="", flush=True)
        item = self._queue.get()
        if item is None:
            raise EOFError
        return item.strip()

    def poll(self) -> str | None:
        """Return a pending command without blocking, or None if none is waiting."""
        try:
            item = self._queue.get_nowait()
        except queue.Empty:
            return None
        return self._convert(item)

    def wait(self) -> str:
        """Block until a command line is entered."""
        return self._convert(self._queue.get())


class LotteryCLI:
    """Interactive menu-driven application."""

    def __init__(self, reader: InputReader) -> None:
        self.reader = reader
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.results = ResultManager()
        self.users: list[User] = []
        self.list_loaded = False

    # ----- main menu -------------------------------------------------------

    def run(self) -> None:
        print(BANNER)
        while True:
            print("\n----- Main Menu -----")
            print("1. Load participant list")
            print("2. View department groups")
            print("3. Configure prizes")
            print("4. Start lottery")
            print("5. View results / export")
            print("0. Exit")
            choice = self.reader.ask("Select an option: ")
            if choice == "1":
                self.load_list()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.configure_prizes()
            elif choice == "4":
                self.start_lottery()
            elif choice == "5":
                self.show_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ----- list management -------------------------------------------------

    def load_list(self) -> None:
        print("\n-- Load participant list --")
        print("1. Built-in default team building list")
        print("2. Upload custom txt file (format per line: Name,Department Group)")
        print("0. Back")
        choice = self.reader.ask("Select: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
            self._review_loaded_list(users, errors)
        elif choice == "2":
            path = self.reader.ask("Enter txt file path: ").strip().strip('"')
            users, errors = self.list_manager.load_custom_list(path)
            self._review_loaded_list(users, errors)

    def _review_loaded_list(self, users: list[User], errors: list[str]) -> bool:
        valid, duplicates = self.list_manager.validate_users(users)
        if errors or duplicates:
            print(f"\nFound {len(duplicates)} duplicate name(s) and {len(errors)} format error(s):")
            for error in errors:
                print(f"  - {error}")
            for dup in duplicates:
                print(f"  - Duplicate name: {dup.name} ({dup.department})")
            while True:
                print("Enter 'r' to remove the invalid data and keep the valid participants,")
                answer = self.reader.ask("or 't' to terminate this upload: ").lower()
                if answer == "t":
                    print("Upload terminated. The participant list was not changed.")
                    return False
                if answer == "r":
                    break
                print("Please enter 'r' or 't'.")

        if not valid:
            print("No valid participants available.")
            return False

        self.users = valid
        self.list_loaded = True
        print(f"Participant list loaded: {len(valid)} valid participant(s).")
        return True

    def show_groups(self) -> None:
        if not self.list_loaded:
            print("Please load a participant list first.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\n-- Department groups --")
        for department, count in info.items():
            print(f"  {department}: {count}")
        print(f"Total groups: {len(info)}, total participants: {len(self.users)}")

    # ----- prize configuration ---------------------------------------------

    def configure_prizes(self) -> None:
        while True:
            print("\n-- Prize configuration --")
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. View prize list")
            print("4. Reorder prizes (lottery sequence)")
            print("0. Back")
            choice = self.reader.ask("Select: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"  - {error}")
                if not errors:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._print_prizes(self.prize_manager.get_prizes())
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _add_custom_prize(self) -> None:
        name = self.reader.ask("Prize name: ")
        quantity_text = self.reader.ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        if self.list_loaded:
            print("Available department groups: " + ", ".join(self.list_manager.get_group_info(self.users)))
        groups_text = self.reader.ask("Avoidance groups (comma-separated, blank for none): ")
        groups = [group.strip() for group in groups_text.split(",") if group.strip()]
        drawer = self.reader.ask("Associated lottery person (blank for none): ")
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer or None)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print(f"Prize added at position {len(self.prize_manager.get_prizes())}.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are needed to change the order.")
            return
        self._print_prizes(prizes)
        text = self.reader.ask("Enter new order as serial numbers (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in text.replace(",", " ").split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
        else:
            print(f"Invalid order. Please enter each number 1-{len(prizes)} exactly once.")

    @staticmethod
    def _print_prizes(prizes: list) -> None:
        if not prizes:
            print("No prizes configured.")
            return
        for position, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"{position}. {prize.name} | quantity: {prize.quantity} | "
                f"avoid groups: {groups} | lottery person: {drawer}"
            )

    # ----- lottery process -------------------------------------------------

    def start_lottery(self) -> None:
        if not self.list_loaded:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Please configure prizes first.")
            return

        self.results = ResultManager()
        lottery = LotteryManager(self.users)
        print("\n===== Lottery started =====")
        print("Commands: 'pause' to interrupt, 'continue' to resume, 'terminate' to skip this round.")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(lottery, prize, index, len(prizes))
        print("\n===== Lottery finished =====")

        self._show_summary(prizes)
        answer = self.reader.ask("Export results to txt file now? (y/n): ").lower()
        if answer in ("y", "yes"):
            self._export(prizes)

    def _run_round(self, lottery: LotteryManager, prize, index: int, total: int) -> None:
        print(f"\n--- Round {index}/{total}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {describe_prize_rules(prize)}")

        round_winners = []
        drawn = 0
        while drawn < prize.quantity:
            if self._check_controls() == "terminate":
                skipped = prize.quantity - drawn
                print(f"Round terminated manually. {skipped} remaining slot(s) skipped.")
                break

            print(f"Currently drawing the {ordinal(drawn + 1)} winner...", flush=True)
            time.sleep(DRAW_DELAY_SECONDS)
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize. Round ends early.")
                break

            winner = self.results.add_winner(user, prize)
            round_winners.append(winner)
            drawn += 1
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        print(f"Round {index} results ({len(round_winners)}/{prize.quantity} drawn):")
        if not round_winners:
            print("  (no winners)")
        for position, winner in enumerate(round_winners, start=1):
            print(f"  {position}. {winner.user.name} ({winner.user.department})")

    def _check_controls(self) -> str:
        """Process pending control commands. Returns 'run' or 'terminate'."""
        while True:
            command = self.reader.poll()
            if command is None:
                return "run"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("[Paused] Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    answer = self.reader.wait()
                    if answer == "continue":
                        print("[Resumed]")
                        break
                    if answer == "terminate":
                        return "terminate"
                    print("Type 'continue' or 'terminate'.")
            elif command == "continue":
                print("The lottery is running; there is nothing to resume.")
            elif command:
                print(f"Unknown command '{command}'. Available: pause, continue, terminate.")

    def _show_summary(self, prizes: list) -> None:
        ordered = sorted(prizes, key=lambda p: p.level)
        grouped = self.results.get_winners_by_prize(ordered)
        print("\n===== Winner list (by prize level, high to low) =====")
        for prize in ordered:
            winners = grouped.get(prize.name, [])
            print(f"\n{prize.name} ({len(winners)}/{prize.quantity})")
            if not winners:
                print("  (no winners)")
            for position, winner in enumerate(winners, start=1):
                print(f"  {position}. {winner.user.name} - {winner.user.department}")

    def show_results(self) -> None:
        if not self.results.get_winners():
            print("No lottery results yet.")
            return
        prizes = self.prize_manager.get_prizes()
        self._show_summary(prizes)
        answer = self.reader.ask("Export results to txt file? (y/n): ").lower()
        if answer in ("y", "yes"):
            self._export(prizes)

    def _export(self, prizes: list) -> None:
        _, message = self.results.export_to_csv(prizes)
        print(message)


def main() -> int:
    """Application entry point."""
    reader = InputReader()
    app = LotteryCLI(reader)
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
    return 0
