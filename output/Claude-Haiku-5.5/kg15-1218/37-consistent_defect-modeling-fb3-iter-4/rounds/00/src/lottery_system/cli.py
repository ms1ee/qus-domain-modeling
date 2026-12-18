"""Command-line interaction for the lottery process."""

import queue
import sys
import threading
import time

from lottery_system.constants import (
    CMD_CONTINUE,
    CMD_PAUSE,
    CMD_TERMINATE,
    LOTTERY_COMMANDS,
)
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner

_EOF = object()


class InputReader:
    """Reads stdin in a background thread so commands can be received during the lottery."""

    def __init__(self, stream=None) -> None:
        self._stream = stream if stream is not None else sys.stdin
        self._queue: queue.Queue = queue.Queue()
        self._eof = False
        self._thread = threading.Thread(target=self._run, daemon=True)

    @property
    def eof(self) -> bool:
        return self._eof

    def start(self) -> None:
        self._thread.start()

    def _run(self) -> None:
        try:
            for line in self._stream:
                self._queue.put(line.strip())
        except (OSError, ValueError):
            pass
        self._queue.put(_EOF)

    def readline(self, prompt: str = "") -> str:
        """Blocking prompt for menu input. Raises EOFError when input is closed."""
        print(prompt, end="", flush=True)
        if self._eof:
            raise EOFError
        item = self._queue.get()
        if item is _EOF:
            self._eof = True
            raise EOFError
        return item

    def poll(self, timeout: float | None) -> str | None:
        """Return the next input line, or None on timeout / end of input."""
        if self._eof:
            return None
        try:
            item = self._queue.get(timeout=timeout)
        except queue.Empty:
            return None
        if item is _EOF:
            self._eof = True
            return None
        return item


def ordinal(number: int) -> str:
    if 11 <= number % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryApp:
    """Interactive application controller."""

    def __init__(self, reader: InputReader | None = None, delay: float = 0.8) -> None:
        self.reader = reader or InputReader()
        self.delay = delay
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.results = ResultManager()
        self.lottery: LotteryManager | None = None
        self.lottery_done = False

    # ------------------------------------------------------------------ main loop
    def run(self) -> None:
        self.reader.start()
        print("=== Company Team Building Smart Lottery System ===")
        try:
            while True:
                self._print_main_menu()
                choice = self.reader.readline("Select an option: ").strip()
                if choice == "1":
                    self._load_default_list()
                elif choice == "2":
                    self._upload_custom_list()
                elif choice == "3":
                    self._show_groups()
                elif choice == "4":
                    self._prize_menu()
                elif choice == "5":
                    self._start_lottery()
                elif choice == "6":
                    self._print_winner_summary()
                elif choice == "7":
                    self._export_results()
                elif choice == "0":
                    break
                else:
                    print("Invalid option, please try again.")
        except EOFError:
            print("\nInput closed.")
        print("Goodbye.")

    def _print_main_menu(self) -> None:
        print("\n--- Main Menu ---")
        print("1. Load built-in default participant list")
        print("2. Upload custom participant list (txt)")
        print("3. View department groups and member counts")
        print("4. Prize configuration")
        print("5. Start lottery")
        print("6. View winner summary")
        print("7. Export winner list")
        print("0. Exit")

    # ------------------------------------------------------------- participants
    def _set_participants(self, users: list[User]) -> None:
        self.users = list(users)
        self.results = ResultManager()
        self.lottery = None
        self.lottery_done = False

    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        valid, _ = self.list_manager.validate_users(users)
        self._set_participants(valid)
        print(f"Loaded {len(valid)} participants from the built-in default list.")
        for error in errors:
            print(f"  - {error}")

    def _upload_custom_list(self) -> None:
        raw = self.reader.readline("Enter the path of the txt list: ").strip()
        path = raw.strip('"').strip("'")
        if not path:
            print("No path entered. Upload cancelled.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        if not users:
            print("No valid participants could be loaded.")
            for error in errors:
                print(f"  - {error}")
            return

        valid, duplicates = self.list_manager.validate_users(users)
        issues = list(errors)
        issues.extend(
            f"Duplicate Name: {user.name} ({user.department}) appears more than once; "
            "only the first occurrence is kept."
            for user in duplicates
        )
        if issues:
            print("Validation issues found:")
            for issue in issues:
                print(f"  - {issue}")
            choice = self.reader.readline(
                "Enter 'r' to remove invalid/duplicate entries and continue, "
                "or 'q' to terminate the upload: "
            ).strip().lower()
            if choice != "r":
                print("Upload terminated. Participant list unchanged.")
                return

        self._set_participants(valid)
        print(f"Loaded {len(valid)} participants from {path}.")

    def _require_participants(self) -> bool:
        if not self.users:
            print("No participant list loaded. Please load a list first (options 1 or 2).")
            return False
        return True

    def _show_groups(self) -> None:
        if not self._require_participants():
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for department, count in info.items():
            print(f"  {department}: {count} member(s)")
        print(f"Total: {len(self.users)} participant(s)")

    # ------------------------------------------------------------------ prizes
    def _prize_menu(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            print("1. View prizes")
            print("2. Load preset prizes")
            print("3. Add custom prize")
            print("4. Set avoidance groups for a prize")
            print("5. Set associated lottery person for a prize")
            print("6. Reorder lottery rounds")
            print("0. Back")
            choice = self.reader.readline("Select an option: ").strip()
            if choice == "1":
                self._show_prizes()
            elif choice == "2":
                for error in self.prize_manager.load_default_prizes():
                    print(f"  - {error}")
                print("Preset prizes loaded.")
            elif choice == "3":
                self._add_custom_prize()
            elif choice == "4":
                self._set_avoid_groups()
            elif choice == "5":
                self._set_drawer()
            elif choice == "6":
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
        print("\nLottery rounds (in order):")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "None"
            print(f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                  f"Avoidance groups: {avoid} | Lottery person: {drawer}")

    def _select_prize_name(self) -> str | None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return None
        self._show_prizes()
        raw = self.reader.readline("Enter the serial number of the prize: ").strip()
        if not raw.isdigit() or not (1 <= int(raw) <= len(prizes)):
            print("Invalid serial number.")
            return None
        return prizes[int(raw) - 1].name

    def _add_custom_prize(self) -> None:
        name = self.reader.readline("Prize name: ").strip()
        quantity_raw = self.reader.readline("Quantity: ").strip()
        if not quantity_raw.isdigit() or int(quantity_raw) <= 0:
            print("Quantity must be a positive integer.")
            return
        if self.users:
            print("Available groups: " + ", ".join(self.list_manager.get_group_info(self.users)))
        groups_raw = self.reader.readline(
            "Avoidance groups (comma separated, empty for none): ").strip()
        groups = [item for item in groups_raw.split(",")] if groups_raw else []
        drawer = self.reader.readline(
            "Associated lottery person (empty for none): ").strip()
        try:
            prize = self.prize_manager.add_prize(
                name, int(quantity_raw), groups, drawer or None)
        except ValueError as exc:
            print(f"Unable to add prize: {exc}")
            return
        print(f"Prize added: {prize.name}")

    def _set_avoid_groups(self) -> None:
        name = self._select_prize_name()
        if name is None:
            return
        groups_raw = self.reader.readline(
            "Avoidance groups (comma separated, empty to clear): ").strip()
        groups = [item for item in groups_raw.split(",")] if groups_raw else []
        if self.prize_manager.set_avoid_groups(name, groups):
            print("Avoidance groups updated.")
        else:
            print("Prize not found.")

    def _set_drawer(self) -> None:
        name = self._select_prize_name()
        if name is None:
            return
        drawer = self.reader.readline("Associated lottery person (empty to clear): ").strip()
        if self.prize_manager.set_associated_drawer(name, drawer):
            print("Associated lottery person updated.")
        else:
            print("Prize not found.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = self.reader.readline(
            "Enter the new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        tokens = raw.split()
        if not all(token.isdigit() for token in tokens):
            print("Invalid input: please enter serial numbers only.")
            return
        order = [int(token) for token in tokens]
        if self.prize_manager.reorder_prizes(order):
            print("Lottery order updated.")
            self._show_prizes()
        else:
            print("Invalid order: every prize serial number must appear exactly once.")

    # ---------------------------------------------------------------- lottery
    def _start_lottery(self) -> None:
        if not self._require_participants():
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Please configure prizes first (option 4).")
            return
        if self.lottery_done:
            print("The lottery has already been completed. Reload the participant list to restart.")
            return

        self.lottery = LotteryManager(self.users)
        print("\nType 'Enter' to start the lottery.")
        print("During the lottery you may type: pause | continue | terminate")
        self.reader.readline("Press Enter to start: ")

        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, len(prizes), prize)

        self.lottery_done = True
        print("\nAll lottery rounds completed.")
        self._print_winner_summary()

    def _run_round(self, index: int, total: int, prize: Prize) -> None:
        assert self.lottery is not None
        print(f"\n=== Round {index}/{total}: {prize.name} | Quantity: {prize.quantity} ===")
        print(f"Rule: {self.lottery.describe_rule(prize)}")

        round_winners: list[Winner] = []
        for draw_number in range(1, prize.quantity + 1):
            print(f"Currently drawing the {ordinal(draw_number)} winner...")
            command = self._wait_for_command(self.delay)
            if command == CMD_PAUSE:
                command = self._wait_while_paused()
            if command == CMD_TERMINATE:
                print("Round terminated. Skipping the remaining draws of this round.")
                break

            user = self.lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize. Skipping the rest of this round.")
                break

            winner = self.results.add_winner(user, prize)
            round_winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        self.lottery.record_prize_result(prize, [w.user for w in round_winners])

        print(f"Round results for {prize.name}:")
        if not round_winners:
            print("  (no winners)")
        for winner in round_winners:
            print(f"  {winner.order_in_prize}. {winner.user.name} ({winner.user.department})")

    def _wait_for_command(self, delay: float) -> str | None:
        """Wait up to delay seconds, returning 'pause' or 'terminate' if typed meanwhile."""
        end = time.monotonic() + delay
        while True:
            remaining = end - time.monotonic()
            if remaining <= 0:
                return None
            if self.reader.eof:
                time.sleep(remaining)
                return None
            command = self.reader.poll(remaining)
            if command in (CMD_PAUSE, CMD_TERMINATE):
                return command
            if command is not None and command in LOTTERY_COMMANDS:
                print(f"'{command}' ignored: the lottery is not paused.")

    def _wait_while_paused(self) -> str:
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            if self.reader.eof:
                print("Input closed; resuming the lottery.")
                return CMD_CONTINUE
            command = self.reader.poll(None)
            if command is None:
                continue
            if command == CMD_CONTINUE:
                print("Lottery resumed.")
                return CMD_CONTINUE
            if command == CMD_TERMINATE:
                return CMD_TERMINATE
            if command == CMD_PAUSE:
                print("Lottery is already paused.")
            else:
                print("Unknown command. Use 'continue' or 'terminate'.")

    # ---------------------------------------------------------------- results
    def _print_winner_summary(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.results.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            print("No winners yet.")
            return
        print("\n=== Winner List ===")
        for prize_name, winners in grouped.items():
            if not winners:
                continue
            print(f"\n{prize_name}")
            for winner in winners:
                print(f"  {winner.order_in_prize}. {winner.user.name} ({winner.user.department})")

    def _export_results(self) -> None:
        if not self.results.get_all_winners():
            print("No winners to export yet.")
            return
        success, message = self.results.export_to_csv(self.prize_manager.get_prizes())
        print(message if success else message)


def main() -> None:
    app = LotteryApp()
    try:
        app.run()
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting.")
