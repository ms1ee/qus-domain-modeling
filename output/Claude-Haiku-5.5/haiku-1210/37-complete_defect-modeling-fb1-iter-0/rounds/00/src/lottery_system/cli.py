"""Command-line interface for the lottery process."""

from __future__ import annotations

import queue
import sys
import threading
import time

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

TERMINATE = "terminate"


class ConsoleReader:
    """Reads stdin in a background thread so commands can be handled during a round."""

    _EOF = object()

    def __init__(self, stream=None):
        self._stream = stream or sys.stdin
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._pump, name="console-reader", daemon=True)
        self._thread.start()

    def _pump(self) -> None:
        while True:
            try:
                line = self._stream.readline()
            except (OSError, ValueError):
                line = ""
            if not line:
                self._queue.put(self._EOF)
                return
            self._queue.put(line.rstrip("\r\n"))

    def next_line(self, timeout: float | None = None) -> str | None:
        """Return next input line, or None if nothing arrived within timeout."""
        try:
            if timeout is None:
                item = self._queue.get()
            elif timeout <= 0:
                item = self._queue.get_nowait()
            else:
                item = self._queue.get(timeout=timeout)
        except queue.Empty:
            return None
        if item is self._EOF:
            self._queue.put(self._EOF)
            raise EOFError("input closed")
        return item

    def read_line(self, prompt: str = "") -> str:
        print(prompt, end="", flush=True)
        return self.next_line(None) or ""


def ordinal(number: int) -> str:
    if 11 <= number % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemApp:
    DRAW_DELAY = 1.0  # seconds between "drawing" notice and the result

    def __init__(self, reader: ConsoleReader):
        self.reader = reader
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self.lottery_done = False
        self.paused = False

    # ------------------------------------------------------------------ menu
    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 60)
        while True:
            self._print_menu()
            choice = self.reader.read_line("Select an option: ").strip()
            if choice == "1":
                self.load_list_menu()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.prize_menu()
            elif choice == "4":
                self.start_lottery()
            elif choice == "5":
                self.show_results()
            elif choice == "6":
                self.export_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    def _print_menu(self) -> None:
        print("\n----- Main Menu -----")
        print("1. Load participant list")
        print("2. View department groups")
        print("3. Configure prizes")
        print("4. Start lottery")
        print("5. View winners")
        print("6. Export winners to file")
        print("0. Exit")

    # ------------------------------------------------------- list management
    def load_list_menu(self) -> None:
        print("1. Built-in default list")
        print("2. Custom txt list (each line: Name,Department Group)")
        mode = self.reader.read_line("Choose loading mode: ").strip()
        if mode == "1":
            users, errors = self.list_manager.load_default_list()
        elif mode == "2":
            path = self.reader.read_line("Enter txt file path: ").strip().strip('"')
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Invalid mode.")
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if errors or duplicates:
            print("\nValidation issues found:")
            for error in errors:
                print(f"  - {error}")
            for dup in duplicates:
                print(f"  - Duplicate Name: '{dup.name}' ({dup.department}) - repeated entry")
            print("Enter 'remove' to discard invalid/duplicate entries and load the rest,")
            print("or 'terminate' to abort this upload.")
            while True:
                answer = self.reader.read_line("> ").strip().lower()
                if answer == "remove":
                    break
                if answer == "terminate":
                    print("Upload terminated. Previous list kept.")
                    return
                print("Please enter 'remove' or 'terminate'.")

        if not valid:
            print("No valid participants found. List not loaded.")
            return

        self.users = valid
        self.lottery = None
        self.lottery_done = False
        print(f"Loaded {len(valid)} participants.")

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for department, count in info.items():
            print(f"  {department}: {count} people")
        print(f"Total: {len(self.users)} people in {len(info)} groups")

    # ------------------------------------------------------- prize management
    def prize_menu(self) -> None:
        while True:
            print("\n----- Prize Configuration -----")
            print("1. View prizes")
            print("2. Load preset prize library")
            print("3. Add custom prize")
            print("4. Set avoidance groups for a prize")
            print("5. Reorder lottery sequence")
            print("0. Back")
            choice = self.reader.read_line("Select an option: ").strip()
            if choice == "1":
                self._print_prizes()
            elif choice == "2":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(f"  - {error}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "3":
                self._add_custom_prize()
            elif choice == "4":
                self._set_avoid_groups()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _print_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nLottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "-"
            drawer = prize.associated_drawer or "-"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Drawer: {drawer} | Avoid: {avoid}"
            )

    def _select_groups(self, prompt: str) -> list[str] | None:
        """Ask user to pick department groups. Returns None on invalid input."""
        if not self.users:
            print("No participant list loaded; avoidance groups unavailable.")
            return []
        departments = list(self.list_manager.get_group_info(self.users).keys())
        for index, department in enumerate(departments, start=1):
            print(f"  {index}. {department}")
        raw = self.reader.read_line(prompt).strip()
        if not raw:
            return []
        chosen: list[str] = []
        for token in raw.split(","):
            token = token.strip()
            if not token.isdigit() or not 1 <= int(token) <= len(departments):
                print(f"Invalid group number: '{token}'")
                return None
            group = departments[int(token) - 1]
            if group not in chosen:
                chosen.append(group)
        return chosen

    def _add_custom_prize(self) -> None:
        name = self.reader.read_line("Prize name: ").strip()
        raw_quantity = self.reader.read_line("Quantity: ").strip()
        if not raw_quantity.isdigit() or int(raw_quantity) <= 0:
            print("Quantity must be a positive integer.")
            return
        drawer = self.reader.read_line("Associated lottery person (Enter to skip): ").strip()
        print("Avoidance groups (enter numbers separated by commas, Enter for none):")
        groups = self._select_groups("Selection: ")
        if groups is None:
            print("Prize not added.")
            return
        try:
            self.prize_manager.add_prize(name, int(raw_quantity), groups, drawer or None)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prizes()
        raw = self.reader.read_line("Prize serial number: ").strip()
        if not raw.isdigit() or not 1 <= int(raw) <= len(prizes):
            print("Invalid serial number.")
            return
        print("Select avoidance groups (Enter for none):")
        groups = self._select_groups("Selection: ")
        if groups is None:
            print("Avoidance groups not changed.")
            return
        if self.prize_manager.set_avoid_groups(int(raw), groups):
            print("Avoidance groups updated.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prizes()
        raw = self.reader.read_line("Enter new order as serial numbers (e.g. 2 1 3): ")
        tokens = raw.replace(",", " ").split()
        try:
            order = [int(token) for token in tokens]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
            self._print_prizes()
        else:
            print("Invalid order: every prize serial number must appear exactly once.")

    # ------------------------------------------------------------ lottery
    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.lottery_done:
            print("The lottery has already been completed. Load a new list to restart.")
            return
        if self.lottery is None:
            self.lottery = LotteryManager(self.users)

        print("\nLottery started.")
        print("Commands: 'pause' (interrupt), 'continue' (resume), 'terminate' (skip this round).")
        for round_number, prize in enumerate(prizes, start=1):
            winners = self._run_round(round_number, prize)
            self.lottery.record_round_result(prize, winners)
            self._print_round_summary(round_number, prize, winners)
        self.lottery_done = True

        print("\n========== Complete Winner List ==========")
        self._print_winners(prizes)

    def _run_round(self, round_number: int, prize: Prize) -> list[User]:
        assert self.lottery is not None
        self.paused = False
        print(f"\n===== Round {round_number}: {prize.name} | Quantity: {prize.quantity} =====")
        print(f"Rules: {self.lottery.describe_rules(prize)}")

        winners: list[User] = []
        for draw_index in range(1, prize.quantity + 1):
            if self._control(0) == TERMINATE:
                print("Round terminated. Skipping remaining draws of this round.")
                break
            print(f"Currently drawing the {ordinal(draw_index)} winner...", flush=True)
            if self._control(self.DRAW_DELAY) == TERMINATE:
                print("Round terminated. Skipping remaining draws of this round.")
                break
            user = self.lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize.")
                break
            winners.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
        return winners

    def _control(self, wait: float) -> str | None:
        """Wait for `wait` seconds while processing control commands.

        Returns TERMINATE if the current round must end, otherwise None.
        While paused, blocks until 'continue' or 'terminate' is received.
        """
        end = time.monotonic() + wait
        while True:
            if self.paused:
                line = self.reader.next_line(None)
            else:
                remaining = max(end - time.monotonic(), 0.0)
                line = self.reader.next_line(remaining)
                if line is None:
                    return None
            command = (line or "").strip().lower()
            if not command:
                continue
            if command == "pause":
                if not self.paused:
                    self.paused = True
                    print("[Paused] Type 'continue' to resume or 'terminate' to skip this round.")
            elif command == "continue":
                if self.paused:
                    self.paused = False
                    print("[Resumed]")
            elif command == "terminate":
                self.paused = False
                return TERMINATE
            else:
                print(f"Unknown command '{command}'. Available: pause, continue, terminate.")

    def _print_round_summary(self, round_number: int, prize: Prize, winners: list[User]) -> None:
        print(f"\n--- Round {round_number} results: {prize.name} ---")
        if not winners:
            print("  (no winners)")
        for index, user in enumerate(winners, start=1):
            print(f"  {index}. {user.name} ({user.department})")

    def _print_winners(self, prizes: list[Prize]) -> None:
        result_manager = self._result_manager()
        grouped = result_manager.get_winners_by_prize(prizes)
        for prize in prizes:
            print(f"{prize.name}:")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  {winner.winning_order}. {winner.user.name} "
                    f"({winner.user.department}) - {prize.name}"
                )

    def _result_manager(self) -> ResultManager:
        return self.lottery.result_manager if self.lottery else ResultManager()

    def show_results(self) -> None:
        if self.lottery is None or not self._result_manager().get_all_winners():
            print("No lottery results yet.")
            return
        self._print_winners(self.prize_manager.get_prizes())

    def export_results(self) -> None:
        success, message = self._result_manager().export_to_csv(self.prize_manager.get_prizes())
        print(message if success else message)


def main() -> int:
    app = LotterySystemApp(ConsoleReader())
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting lottery system.")
    return 0
