"""Command-line interaction for the lottery process."""

from __future__ import annotations

import queue
import sys
import threading
import time
from typing import TextIO

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, sort_prizes_by_level


class CommandReader:
    """Reads stdin in a background thread so commands can be polled during a draw."""

    def __init__(self, stream: TextIO | None = None) -> None:
        self._stream = stream or sys.stdin
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while True:
            line = self._stream.readline()
            if line == "":
                self._queue.put(None)
                return
            self._queue.put(line.strip())

    def ask(self, prompt: str = "") -> str:
        print(prompt, end="", flush=True)
        return self.wait()

    def wait(self) -> str:
        item = self._queue.get()
        if item is None:
            raise EOFError
        return item

    def poll(self) -> str | None:
        try:
            item = self._queue.get_nowait()
        except queue.Empty:
            return None
        if item is None:
            raise EOFError
        return item


def _ordinal(number: int) -> str:
    if 11 <= number % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryApp:
    """Drives the full lottery process from the command line."""

    DRAW_DELAY = 0.8

    def __init__(self, reader: CommandReader | None = None) -> None:
        self.reader = reader or CommandReader()
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ entry
    def run(self) -> None:
        try:
            self._print_banner()
            self._setup_users()
            self._show_groups()
            self._setup_prizes()
            self._start_lottery()
        except EOFError:
            print("\nInput closed. Exiting.")
        except KeyboardInterrupt:
            print("\nExiting.")

    def _print_banner(self) -> None:
        print("=" * 62)
        print(" Company Team Building Event - Smart Lottery System")
        print("=" * 62)

    # ------------------------------------------------------- step 1: list
    def _setup_users(self) -> None:
        while True:
            print("\n=== Step 1: Participant List ===")
            print("1. Load built-in default team building list")
            print("2. Upload custom txt list (format per line: Name,Department)")
            choice = self.reader.ask("Select option: ")
            if choice == "1":
                users, _ = self.list_manager.load_default_list()
                self.users, _ = self.list_manager.validate_users(users)
                print(f"Loaded {len(self.users)} participants from the default list.")
                return
            if choice == "2":
                if self._load_custom_list():
                    return
            else:
                print("Invalid option, please try again.")

    def _load_custom_list(self) -> bool:
        raw_path = self.reader.ask("Enter txt file path (leave empty to cancel): ")
        path = raw_path.strip().strip('"').strip("'")
        if not path:
            return False

        users, errors = self.list_manager.load_custom_list(path)
        if any(error.startswith("File Error") for error in errors):
            for error in errors:
                print(error)
            return False

        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self.users = valid
            print(f"Loaded {len(self.users)} participants from '{path}'.")
            return True

        print("\nIssues detected in the uploaded list:")
        for error in errors:
            print(f"  - {error}")
        for dup in duplicates:
            print(f"  - Duplicate name: {dup.name} ({dup.department})")
        print("Options:")
        print("  [R] Remove all invalid and duplicate entries and continue")
        print("  [M] Manually remove entries by name (invalid entries are removed too)")
        print("  [T] Terminate this upload")

        while True:
            choice = self.reader.ask("Select option (R/M/T): ").strip().lower()
            if choice == "r":
                self.users = valid
                break
            if choice == "m":
                raw_names = self.reader.ask("Enter names to remove, comma separated: ")
                to_remove = {name.strip() for name in raw_names.split(",") if name.strip()}
                self.users = [user for user in valid if user.name not in to_remove]
                break
            if choice == "t":
                print("Upload terminated.")
                return False
            print("Invalid option, please enter R, M or T.")

        if not self.users:
            print("No valid participants remain. Upload cancelled.")
            return False
        print(f"Continuing with {len(self.users)} valid participants.")
        return True

    def _show_groups(self) -> None:
        print("\n=== Department Groups ===")
        groups = self.list_manager.get_group_info(self.users)
        for index, (department, count) in enumerate(groups.items(), start=1):
            print(f"{index}. {department}: {count} people")
        print(f"Total participants: {len(self.users)}")

    # ------------------------------------------------------- step 2: prizes
    def _setup_prizes(self) -> None:
        while True:
            print("\n=== Step 2: Prize Configuration ===")
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. Configure avoidance groups for a prize")
            print("4. Show current prizes")
            print("5. Adjust lottery order")
            print("6. Finish configuration and proceed to lottery")
            choice = self.reader.ask("Select option: ").strip()
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"Could not load prize - {error}")
                if not errors:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._configure_avoid_groups()
            elif choice == "4":
                self._show_prizes()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "6":
                if not self.prize_manager.get_prizes():
                    print("Please add at least one prize before starting the lottery.")
                    continue
                return
            else:
                print("Invalid option, please try again.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured yet.")
            return
        print("\nCurrent lottery order:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "Any"
            print(
                f"{index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {drawer} | avoid groups: {avoid}"
            )

    def _add_custom_prize(self) -> None:
        name = self.reader.ask("Prize name: ").strip()
        if not name:
            print("Prize name must not be empty.")
            return
        raw_quantity = self.reader.ask("Prize quantity: ").strip()
        try:
            quantity = int(raw_quantity)
        except ValueError:
            print("Quantity must be an integer.")
            return
        drawer = self.reader.ask("Associated lottery person (leave empty for none): ").strip()
        groups = self._select_groups()
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer or None)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Could not add prize: {exc}")

    def _select_groups(self) -> list[str]:
        groups = list(self.list_manager.get_group_info(self.users).keys())
        print("Department groups:")
        for index, department in enumerate(groups, start=1):
            print(f"  {index}. {department}")
        raw = self.reader.ask("Select group numbers to avoid, comma separated (blank for none): ")
        selected: list[str] = []
        for token in raw.split(","):
            token = token.strip()
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(groups):
                selected.append(groups[int(token) - 1])
            else:
                print(f"Ignoring invalid group selection: '{token}'")
        return list(dict.fromkeys(selected))

    def _configure_avoid_groups(self) -> None:
        self._show_prizes()
        if not self.prize_manager.get_prizes():
            return
        raw_index = self.reader.ask("Enter prize serial number: ").strip()
        if not raw_index.isdigit():
            print("Invalid serial number.")
            return
        groups = self._select_groups()
        if self.prize_manager.set_avoid_groups(int(raw_index), groups):
            print("Avoidance groups updated.")
        else:
            print("Serial number out of range.")

    def _reorder_prizes(self) -> None:
        self._show_prizes()
        if not self.prize_manager.get_prizes():
            return
        raw = self.reader.ask("Enter new order as serial numbers separated by spaces: ")
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery order updated.")
            self._show_prizes()
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # ------------------------------------------------------- step 3: lottery
    def _start_lottery(self) -> None:
        self.lottery = LotteryManager(self.users)
        prizes = self.prize_manager.get_prizes()
        print("\n=== Step 3: Lottery Process ===")
        print("Commands during a round: 'pause' / 'continue' / 'terminate'")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, prize)
        self._show_summary()
        self._export_results()

    def _run_round(self, index: int, prize: Prize) -> list[User]:
        assert self.lottery is not None
        print(f"\n--- Round {index}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        print(f"Lottery person: {prize.associated_drawer or 'Any'}")
        print(f"Rules: {self.lottery.describe_rules(prize)}")
        start_cmd = self.reader.ask(
            "Press Enter to start this round (or type 'terminate' to skip): "
        )
        if start_cmd.strip().lower() == "terminate":
            print("Round skipped.")
            self.lottery.finish_round(prize, [])
            return []

        round_winners: list[User] = []
        paused = False
        stop = False

        for position in range(1, prize.quantity + 1):
            paused, stop = self._checkpoint(paused, stop)
            if stop:
                break
            print(f"Currently drawing the {_ordinal(position)} winner...")
            time.sleep(self.DRAW_DELAY)
            paused, stop = self._checkpoint(paused, stop)
            if stop:
                break
            user = self.lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize.")
                break
            self.result_manager.add_winner(user, prize)
            round_winners.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        if stop:
            print("Round terminated.")
        print(f"Results for {prize.name}:")
        if round_winners:
            for order, user in enumerate(round_winners, start=1):
                print(f"  {order}. {user.name} ({user.department})")
        else:
            print("  No winners in this round.")

        self.lottery.finish_round(prize, round_winners)
        return round_winners

    def _checkpoint(self, paused: bool, stop: bool) -> tuple[bool, bool]:
        """Process pending control commands; block while paused."""
        while True:
            command = self.reader.poll()
            if command is None:
                break
            paused, stop = self._apply_command(command, paused, stop)
            if stop:
                return paused, stop
        while paused and not stop:
            command = self.reader.wait()
            paused, stop = self._apply_command(command, paused, stop)
        return paused, stop

    def _apply_command(self, command: str, paused: bool, stop: bool) -> tuple[bool, bool]:
        normalized = command.strip().lower()
        if normalized == "pause":
            if not paused:
                paused = True
                print("[Lottery paused. Type 'continue' to resume or 'terminate' to skip this round]")
        elif normalized == "continue":
            if paused:
                paused = False
                print("[Lottery resumed]")
        elif normalized == "terminate":
            stop = True
            paused = False
            print("[Terminating current round]")
        elif normalized:
            print(f"Unknown command '{command}'. Available: pause, continue, terminate")
        return paused, stop

    # ------------------------------------------------------- step 4: results
    def _show_summary(self) -> None:
        prizes = sort_prizes_by_level(self.prize_manager.get_prizes())
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n=== Final Winner List (by prize level) ===")
        for prize_name, winners in grouped.items():
            print(f"\n[{prize_name}]")
            if not winners:
                print("  (no winners)")
                continue
            for position, winner in enumerate(winners, start=1):
                print(
                    f"  {position}. {winner.user.name} ({winner.user.department}) - "
                    f"{winner.prize_name}"
                )

    def _export_results(self) -> None:
        answer = self.reader.ask("\nExport winner list to file? (y/n): ").strip().lower()
        if answer not in ("y", "yes"):
            print("Export skipped.")
            return
        prizes = sort_prizes_by_level(self.prize_manager.get_prizes())
        _, message = self.result_manager.export_to_csv(prizes)
        print(message)
        print("Thank you for using the Smart Lottery System!")


def main() -> None:
    LotteryApp().run()


if __name__ == "__main__":
    main()
