"""Command-line interface for the lottery system."""

from __future__ import annotations

import queue
import sys
import threading
import time

from .models import Prize, User
from .services.list_manager import ListManager
from .services.lottery_manager import LotteryManager
from .services.prize_manager import PrizeManager
from .services.result_manager import ResultManager


class InputReader:
    """Reads stdin in a background thread so lottery control commands can be polled."""

    _EOF = object()

    def __init__(self, stream=None) -> None:
        self._stream = stream or sys.stdin
        self._queue: queue.Queue = queue.Queue()
        thread = threading.Thread(target=self._pump, daemon=True)
        thread.start()

    def _pump(self) -> None:
        try:
            for line in self._stream:
                self._queue.put(line.rstrip("\r\n"))
        except (OSError, ValueError):
            pass
        self._queue.put(self._EOF)

    def readline(self, prompt: str = "") -> str:
        print(prompt, end="", flush=True)
        item = self._queue.get()
        if item is self._EOF:
            self._queue.put(self._EOF)
            raise EOFError
        return item

    def poll(self, block: bool = False) -> str | None:
        """Return the next queued line, or None if none is available (when not blocking)."""
        try:
            item = self._queue.get(block=block)
        except queue.Empty:
            return None
        if item is self._EOF:
            self._queue.put(self._EOF)
            raise EOFError
        return item


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryApp:
    """Interactive application controller."""

    def __init__(self, reader: InputReader | None = None, delay: float = 0.5) -> None:
        self.reader = reader or InputReader()
        self.delay = delay
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery_done = False

    # ------------------------------------------------------------------ menus

    def run(self) -> None:
        while True:
            self._print_main_menu()
            choice = self.reader.readline("Select an option: ").strip()
            if choice == "1":
                self._menu_load_list()
            elif choice == "2":
                self._menu_view_groups()
            elif choice == "3":
                self._menu_prizes()
            elif choice == "4":
                self._run_lottery()
            elif choice == "5":
                self._print_winner_summary()
            elif choice == "6":
                self._menu_export()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    def _print_main_menu(self) -> None:
        print()
        print("==== Company Team Building Smart Lottery System ====")
        print(f"Participants loaded: {len(self.users)} | Prizes configured: {len(self.prize_manager.get_prizes())}")
        print("1. Load member list")
        print("2. View department groups")
        print("3. Manage prizes")
        print("4. Start lottery")
        print("5. Show winner summary")
        print("6. Export results to file")
        print("0. Exit")

    # --------------------------------------------------------- list management

    def _menu_load_list(self) -> None:
        print("1. Load built-in default list")
        print("2. Upload custom txt list")
        choice = self.reader.readline("Select: ").strip()
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
            self._accept_users(users, errors)
        elif choice == "2":
            path = self.reader.readline("Enter txt file path (Name,Department Group per line): ").strip().strip('"')
            users, errors = self.list_manager.load_custom_list(path)
            self._accept_users(users, errors)
        else:
            print("Invalid option.")

    def _accept_users(self, users: list[User], errors: list[str]) -> None:
        valid, duplicates = self.list_manager.validate_users(users)
        problems = list(errors)
        problems.extend(f"Duplicate name: '{u.name}' ({u.department})" for u in duplicates)

        if not problems:
            self.users = valid
            print(f"Loaded {len(valid)} participants successfully.")
            return

        print("Validation found the following problems:")
        for problem in problems:
            print(f"  - {problem}")
        print(f"Valid participants: {len(valid)}")
        choice = self.reader.readline(
            "[r] Remove invalid/duplicate data and load the rest, [t] Terminate upload: "
        ).strip().lower()
        if choice == "r":
            self.users = valid
            print(f"Loaded {len(valid)} participants (invalid and duplicate entries removed).")
            if not valid:
                print("Warning: no valid participants are loaded.")
        else:
            print("Upload terminated; the current list is unchanged.")

    def _menu_view_groups(self) -> None:
        if not self.users:
            print("No participants loaded yet.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for group, count in info.items():
            print(f"  {group}: {count} people")

    # ----------------------------------------------------------- prize config

    def _menu_prizes(self) -> None:
        print("-- Prize management --")
        print("1. Load default prizes")
        print("2. Add custom prize")
        print("3. Edit avoidance groups / lottery person of a prize")
        print("4. Change prize drawing order")
        print("5. View prizes")
        choice = self.reader.readline("Select: ").strip()
        if choice == "1":
            errors = self.prize_manager.load_default_prizes()
            for error in errors:
                print(error)
            print("Default prizes loaded.")
        elif choice == "2":
            self._add_prize()
        elif choice == "3":
            self._edit_prize_rules()
        elif choice == "4":
            self._reorder_prizes()
        elif choice == "5":
            self._print_prizes()
        else:
            print("Invalid option.")

    def _print_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"{index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Avoid groups: {groups} | Lottery person: {drawer}"
            )

    def _add_prize(self) -> None:
        name = self.reader.readline("Prize name: ").strip()
        quantity = self._read_int("Quantity: ", 1, 10_000)
        if quantity is None:
            return
        drawer = self.reader.readline("Associated lottery person (blank for none): ").strip() or None
        groups_raw = self.reader.readline("Avoidance groups (comma separated, blank for none): ")
        groups = [g.strip() for g in groups_raw.split(",") if g.strip()]
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _edit_prize_rules(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prizes()
        index = self._read_int("Select prize number: ", 1, len(prizes))
        if index is None:
            return
        groups_raw = self.reader.readline("Avoidance groups (comma separated, blank for none): ")
        groups = [g.strip() for g in groups_raw.split(",") if g.strip()]
        drawer = self.reader.readline("Associated lottery person (blank for none): ").strip() or None
        if self.prize_manager.update_rules(index - 1, groups, drawer):
            print("Prize rules updated.")
        else:
            print("Failed to update prize rules.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prizes()
        raw = self.reader.readline(
            f"Enter new order as serial numbers 1-{len(prizes)} separated by spaces: "
        )
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            print("Invalid input: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._print_prizes()
        else:
            print("Invalid order: each serial number must appear exactly once.")

    def _read_int(self, prompt: str, low: int, high: int) -> int | None:
        raw = self.reader.readline(prompt).strip()
        try:
            value = int(raw)
        except ValueError:
            print("Invalid number.")
            return None
        if value < low or value > high:
            print(f"Number must be between {low} and {high}.")
            return None
        return value

    # --------------------------------------------------------------- lottery

    def _poll_control(self) -> str:
        """Process pending control commands. Returns 'run' or 'terminate'."""
        paused = False
        while True:
            command = self.reader.poll(block=paused)
            if command is None:
                return "run"
            command = command.strip().lower()
            if command == "":
                continue
            if command == "pause":
                if paused:
                    print("Lottery is already paused.")
                else:
                    paused = True
                    print("Lottery paused. Type 'continue' to resume or 'terminate' to skip this round.")
            elif command == "continue":
                if paused:
                    print("Lottery resumed.")
                    return "run"
                print("Lottery is not paused.")
            elif command == "terminate":
                return "terminate"
            else:
                print("Unknown command. Available commands: pause, continue, terminate.")

    def _run_lottery(self) -> None:
        if not self.users:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.lottery_done:
            print("The lottery has already been completed in this session.")
            return

        manager = LotteryManager(self.users)
        print()
        print("Lottery started. Commands: pause / continue / terminate")

        for position, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "None"
            print()
            print(
                f"=== Round {position}: {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} ==="
            )
            print(f"Rules: {manager.describe_rules(prize)}")

            for draw_index in range(1, prize.quantity + 1):
                if self._poll_control() == "terminate":
                    print(f"Round {position} terminated; skipping to the next round.")
                    break
                print(f"Currently drawing the {_ordinal(draw_index)} winner...")
                winner = manager.draw_one(prize)
                if winner is None:
                    print("No eligible candidates remain for this prize; round ends.")
                    break
                self.result_manager.add_winner(winner, prize)
                print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}")
                time.sleep(self.delay)

        self.lottery_done = True
        print()
        print("Lottery finished.")
        self._print_winner_summary()

    def _print_winner_summary(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            print("No winners yet.")
            return
        print()
        print("==== Winner list ====")
        for prize in prizes:
            winners = grouped.get(prize.name, [])
            print(f"{prize.name}:")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  {winner.user.name} ({winner.user.department})")

    # ---------------------------------------------------------------- export

    def _menu_export(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not self.result_manager.get_winners():
            print("No results to export yet.")
            return
        _, message = self.result_manager.export_to_csv(prizes)
        print(message)


def main() -> int:
    app = LotteryApp()
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
    return 0
