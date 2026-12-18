"""Command-line interface for the lottery process."""

import queue
import sys
import threading
import time

from lottery_system.models import normalize_text
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import TIME_FORMAT, ResultManager


class ConsoleInput:
    """Single background reader of stdin so that commands can be polled
    while the lottery is running without blocking the draw loop."""

    _EOF = object()

    def __init__(self, stream=None):
        self._stream = stream if stream is not None else sys.stdin
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._reader, name="console-reader", daemon=True)
        self._thread.start()

    def _reader(self):
        try:
            for line in self._stream:
                self._queue.put(line.rstrip("\r\n"))
        except (OSError, ValueError):
            pass
        self._queue.put(self._EOF)

    def _next_item(self, block: bool):
        item = self._queue.get() if block else self._queue.get_nowait()
        if item is self._EOF:
            self._queue.put(self._EOF)
            raise EOFError
        return item

    def read(self, prompt: str = "") -> str:
        if prompt:
            print(prompt, end="", flush=True)
        return self._next_item(True).strip()

    def poll(self):
        """Return the next typed line (lowercased) or None if nothing is waiting."""
        try:
            item = self._next_item(False)
        except queue.Empty:
            return None
        return item.strip().lower()


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive menu-driven lottery controller."""

    def __init__(self, console=None, delay: float = 0.5):
        self.console = console if console is not None else ConsoleInput()
        self.delay = delay
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.lottery_manager = None
        self.completed_prizes: set[str] = set()

    # ----- main loop -----
    def run(self):
        print("=" * 60)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 60)
        while True:
            self._print_main_menu()
            choice = self.console.read("Select an option: ")
            if choice == "1":
                self._list_menu()
            elif choice == "2":
                self._show_groups()
            elif choice == "3":
                self._prize_menu()
            elif choice == "4":
                self._start_lottery()
            elif choice == "5":
                self._results_menu()
            elif choice == "0":
                print("Goodbye!")
                break
            else:
                print("Invalid option, please try again.")

    def _print_main_menu(self):
        print("\n--- Main Menu ---")
        print("1. Load participant list")
        print("2. View department groups")
        print("3. Prize configuration")
        print("4. Start lottery")
        print("5. Results")
        print("0. Exit")

    # ----- participant list -----
    def _list_menu(self):
        print("\n-- Participant List --")
        print("1. Built-in default list")
        print("2. Upload custom txt list (format: Name,Department or Name;Department)")
        print("0. Back")
        choice = self.console.read("Select an option: ")
        if choice == "1":
            users, _ = self.list_manager.load_default_list()
            self._apply_new_list(users, "built-in default list")
        elif choice == "2":
            path = self.console.read("Enter txt file path: ").strip().strip('"')
            users, errors = self.list_manager.load_custom_list(path)
            if any(error.startswith("File Error") for error in errors):
                for error in errors:
                    print(error)
                return
            if errors:
                print(f"Found {len(errors)} format error(s); these lines are excluded:")
                for error in errors:
                    print("  " + error)
                if not self._confirm_removal("Type 'remove' to drop invalid data and continue, "
                                             "or 'cancel' to terminate upload: "):
                    print("Upload terminated.")
                    return
            valid, duplicates = self.list_manager.validate_users(users)
            if duplicates:
                print(f"Found {len(duplicates)} duplicate name(s) (first occurrence kept):")
                for user in duplicates:
                    print(f"  {user.name} ({user.department})")
                if not self._confirm_removal("Type 'remove' to drop duplicates and continue, "
                                             "or 'cancel' to terminate upload: "):
                    print("Upload terminated.")
                    return
            if not valid:
                print("No valid participants found. Upload terminated.")
                return
            self._apply_new_list(valid, f"file '{path}'")

    def _confirm_removal(self, prompt: str) -> bool:
        while True:
            answer = self.console.read(prompt).lower()
            if answer == "remove":
                return True
            if answer == "cancel":
                return False
            print("Please type 'remove' or 'cancel'.")

    def _apply_new_list(self, users, label: str):
        self.list_manager.commit(users)
        # A new participant list starts a new lottery session.
        self.lottery_manager = None
        self.result_manager = ResultManager()
        self.completed_prizes = set()
        print(f"Loaded {len(users)} participant(s) from {label}.")
        self._show_groups()

    def _show_groups(self):
        users = self.list_manager.users
        if not users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(users)
        print("\nDepartment groups:")
        for department, count in info.items():
            print(f"  {department}: {count} member(s)")
        print(f"Total: {len(users)} participant(s) in {len(info)} group(s)")

    def _print_available_groups(self):
        users = self.list_manager.users
        if users:
            groups = list(self.list_manager.get_group_info(users).keys())
            print("Available groups: " + ", ".join(groups))

    # ----- prizes -----
    def _prize_menu(self):
        while True:
            print("\n-- Prize Configuration --")
            print("1. View prizes")
            print("2. Load preset prizes")
            print("3. Add custom prize")
            print("4. Configure avoidance groups for a prize")
            print("5. Configure associated lottery person for a prize")
            print("6. Reorder prizes (lottery sequence)")
            print("0. Back")
            choice = self.console.read("Select an option: ")
            if choice == "1":
                self._show_prizes()
            elif choice == "2":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print("Error: " + error)
                else:
                    print("Preset prizes loaded.")
            elif choice == "3":
                self._add_custom_prize()
            elif choice == "4":
                self._configure_avoid_groups()
            elif choice == "5":
                self._configure_drawer()
            elif choice == "6":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _show_prizes(self) -> bool:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return False
        print("\nPrize sequence:")
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "None"
            groups = ", ".join(prize.avoid_groups) or "None"
            print(f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                  f"Lottery person: {drawer} | Avoidance groups: {groups}")
        return True

    def _ask_groups(self, prompt: str) -> list[str]:
        self._print_available_groups()
        text = self.console.read(prompt)
        return [group.strip() for group in text.split(",") if group.strip()]

    def _read_position(self, prompt: str):
        text = self.console.read(prompt)
        try:
            position = int(text)
        except ValueError:
            print("Please enter a valid serial number.")
            return None
        if not 1 <= position <= len(self.prize_manager.get_prizes()):
            print("Serial number out of range.")
            return None
        return position

    def _add_custom_prize(self):
        name = self.console.read("Prize name: ")
        quantity_text = self.console.read("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        groups = self._ask_groups("Avoidance groups (comma-separated, blank for none): ")
        drawer = self.console.read(
            "Associated lottery person (blank for none; e.g. Chen Qixian, Jin Duo, Ma Jiaqi, Li Bin): "
        )
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer or None)
            position = len(self.prize_manager.get_prizes())
            print(f"Prize '{prize.name}' added at position {position}.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _configure_avoid_groups(self):
        if not self._show_prizes():
            return
        position = self._read_position("Prize serial number: ")
        if position is None:
            return
        groups = self._ask_groups("Avoidance groups (comma-separated, blank for none): ")
        self.prize_manager.set_avoid_groups(position, groups)
        print("Avoidance groups updated.")

    def _configure_drawer(self):
        if not self._show_prizes():
            return
        position = self._read_position("Prize serial number: ")
        if position is None:
            return
        drawer = self.console.read("Associated lottery person (blank for none): ")
        self.prize_manager.set_associated_drawer(position, drawer or None)
        print("Associated lottery person updated.")

    def _reorder_prizes(self):
        if not self._show_prizes():
            return
        text = self.console.read("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(item) for item in text.split()]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._show_prizes()
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # ----- lottery process -----
    def _start_lottery(self):
        if not self.list_manager.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.lottery_manager is None:
            self.lottery_manager = LotteryManager(self.list_manager.users)

        pending = [prize for prize in prizes if prize.name not in self.completed_prizes]
        if not pending:
            print("All prize rounds have already been completed.")
            return

        print("\nLottery started. Commands: 'pause' / 'continue' / 'terminate' (ends current round).")
        total = len(pending)
        for number, prize in enumerate(pending, start=1):
            self._run_round(prize, number, total)
            self.completed_prizes.add(prize.name)
        print("\nAll lottery rounds finished. Check the Results menu for the full list.")

    def _run_round(self, prize, number: int, total: int):
        print(f"\n=== Round {number}/{total}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {self.lottery_manager.describe_rules(prize)}")

        round_winners = []
        for position in range(1, prize.quantity + 1):
            if self._control_check():
                break
            print(f"Currently drawing the {_ordinal(position)} winner...")
            user = self.lottery_manager.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize.")
                break
            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
            self._sleep()

        print(f"--- Round {number} summary: {len(round_winners)}/{prize.quantity} winner(s) ---")
        for winner in round_winners:
            print(f"  #{winner.winning_order}: {winner.user.name} ({winner.user.department})")

    def _control_check(self) -> bool:
        """Process pending commands. Returns True if the current round must end."""
        command = self.console.poll()
        while command is not None:
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    reply = self.console.read("> ").lower()
                    if reply == "continue":
                        print("Lottery resumed.")
                        break
                    if reply == "terminate":
                        print("Current round terminated.")
                        return True
                    print("Please type 'continue' or 'terminate'.")
            elif command == "terminate":
                print("Current round terminated.")
                return True
            command = self.console.poll()
        return False

    def _sleep(self):
        if self.delay > 0:
            time.sleep(self.delay)

    # ----- results -----
    def _results_menu(self):
        print("\n-- Results --")
        print("1. Show complete winner list")
        print("2. Export winner list (txt, CSV format)")
        print("0. Back")
        choice = self.console.read("Select an option: ")
        if choice == "1":
            self._show_results()
        elif choice == "2":
            _, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
            print(message)
        else:
            print("Invalid option, please try again.")

    def _show_results(self):
        prizes = sorted(self.prize_manager.get_prizes(), key=lambda p: p.level)
        if not prizes:
            print("No prizes configured.")
            return
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n=== Winner List (by prize level, then winning order) ===")
        for prize in prizes:
            winners = grouped.get(prize.name, [])
            print(f"\n{prize.name} ({len(winners)} winner(s))")
            for winner in winners:
                print(f"  {winner.winning_order}. {winner.user.name} ({winner.user.department}) "
                      f"- {prize.name} at {winner.winning_time.strftime(TIME_FORMAT)}")


def main():
    cli = LotteryCLI()
    try:
        cli.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
