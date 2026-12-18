"""Command-line interface: menus, list/prize configuration and lottery process control."""

from __future__ import annotations

import queue
import sys
import threading
import time

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner, sort_prizes_by_level

_EOF = object()


class _InputClosed(Exception):
    """Raised when standard input is closed."""


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def _split_csv(text: str) -> list[str]:
    return [part.strip() for part in text.split(",") if part.strip()]


class ConsoleReader:
    """Reads stdin in a background thread so commands can be polled during drawing."""

    def __init__(self, stream):
        self._stream = stream
        self._queue: queue.Queue = queue.Queue()
        self._closed = False
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self) -> None:
        while True:
            line = self._stream.readline()
            if not line:
                break
            self._queue.put(line.rstrip("\r\n"))
        self._queue.put(_EOF)

    def wait_line(self, prompt: str = "") -> str | None:
        """Blocking read. Returns None when input is closed."""
        if self._closed:
            return None
        if prompt:
            print(prompt, end="", flush=True)
        item = self._queue.get()
        if item is _EOF:
            self._closed = True
            return None
        return item

    def poll_line(self) -> str | None:
        """Non-blocking read. Returns None if no input is pending."""
        if self._closed:
            return None
        try:
            item = self._queue.get_nowait()
        except queue.Empty:
            return None
        if item is _EOF:
            self._closed = True
            return None
        return item


class LotteryApp:
    """Interactive lottery application."""

    def __init__(self, reader: ConsoleReader, draw_delay: float = 0.8):
        self._reader = reader
        self._draw_delay = draw_delay
        self._lists = ListManager()
        self._prizes = PrizeManager()
        self._users: list[User] = []
        self._results = ResultManager()
        self._lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ helpers
    def _ask(self, prompt: str) -> str:
        line = self._reader.wait_line(prompt)
        if line is None:
            raise _InputClosed()
        return line.strip()

    def _ask_int(self, prompt: str) -> int | None:
        text = self._ask(prompt)
        try:
            return int(text)
        except ValueError:
            return None

    @staticmethod
    def _describe_prize(index: int, prize: Prize) -> str:
        groups = ", ".join(prize.avoid_groups) or "none"
        drawer = prize.associated_drawer or "none"
        return (
            f"{index}. {prize.name} | quantity: {prize.quantity} | "
            f"avoid groups: {groups} | lottery person: {drawer}"
        )

    def _print_prizes(self, prizes: list[Prize]) -> None:
        for index, prize in enumerate(prizes, start=1):
            print("  " + self._describe_prize(index, prize))

    # --------------------------------------------------------------- main loop
    def run(self) -> None:
        print("=" * 64)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 64)
        handlers = {
            "1": self._load_default_list,
            "2": self._upload_custom_list,
            "3": self._show_groups,
            "4": self._add_custom_prize,
            "5": self._load_default_prizes,
            "6": self._configure_prize_rules,
            "7": self._show_prizes,
            "8": self._reorder_prizes,
            "9": self._start_lottery,
            "10": self._show_results,
            "11": self._export_results,
        }
        try:
            while True:
                self._print_menu()
                choice = self._ask("Select an option: ")
                if choice == "0":
                    print("Goodbye!")
                    return
                handler = handlers.get(choice)
                if handler is None:
                    print("Invalid option, please try again.")
                    continue
                handler()
        except _InputClosed:
            print("\nInput closed. Exiting.")

    @staticmethod
    def _print_menu() -> None:
        print()
        print("-" * 64)
        print(" 1. Load built-in default participant list")
        print(" 2. Upload custom participant list (.txt)")
        print(" 3. View department groups and headcount")
        print(" 4. Add custom prize")
        print(" 5. Load preset prizes")
        print(" 6. Configure prize avoidance groups / lottery person")
        print(" 7. View prize list")
        print(" 8. Reorder prizes (lottery sequence)")
        print(" 9. Start lottery")
        print("10. View winners")
        print("11. Export winner list (CSV)")
        print(" 0. Exit")
        print("-" * 64)

    # ------------------------------------------------------------ list actions
    def _load_default_list(self) -> None:
        users, errors = self._lists.load_default_list()
        for error in errors:
            print(error)
        valid, duplicates = self._lists.validate_users(users)
        self._accept_users(valid, duplicates)

    def _upload_custom_list(self) -> None:
        path = self._ask("Enter the path of the .txt list file (empty to cancel): ").strip("\"'")
        if not path:
            print("Upload cancelled.")
            return

        users, errors = self._lists.load_custom_list(path)
        if errors:
            print(f"Found {len(errors)} problem(s):")
            for error in errors:
                print("  - " + error)
            if not users:
                print("No valid data could be read. Upload terminated.")
                return
            choice = self._ask(
                "[c] continue without the invalid lines / [t] terminate upload: "
            ).lower()
            if choice != "c":
                print("Upload terminated.")
                return

        while True:
            valid, duplicates = self._lists.validate_users(users)
            if not duplicates:
                break
            print(f"Found {len(duplicates)} duplicate name(s):")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")
            choice = self._ask(
                "[r] remove duplicates (keep first occurrence) / "
                "[m] remove names manually / [t] terminate upload: "
            ).lower()
            if choice == "r":
                break
            if choice == "m":
                names = self._ask("Enter names to remove, separated by commas: ")
                remove = {" ".join(n.split()).casefold() for n in _split_csv(names)}
                users = [u for u in users if " ".join(u.name.split()).casefold() not in remove]
                continue
            if choice == "t":
                print("Upload terminated.")
                return
            print("Unrecognized option.")

        valid, duplicates = self._lists.validate_users(users)
        self._accept_users(valid, [])

    def _accept_users(self, users: list[User], duplicates: list[User]) -> None:
        if duplicates:
            print(f"Ignored {len(duplicates)} duplicate entries.")
        if not users:
            print("No participants available. The list was not changed.")
            return
        self._users = list(users)
        self._lottery = None
        print(f"Loaded {len(self._users)} valid participants.")
        self._show_groups()

    def _show_groups(self) -> None:
        if not self._users:
            print("No participant list loaded.")
            return
        info = self._lists.get_group_info(self._users)
        print("Department groups:")
        for department, count in info.items():
            print(f"  - {department}: {count} people")
        print(f"Total: {len(self._users)} people in {len(info)} groups.")

    # ----------------------------------------------------------- prize actions
    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity = self._ask_int("Quantity: ")
        if quantity is None:
            print("Quantity must be an integer. Prize not added.")
            return
        groups = _split_csv(self._ask("Avoid groups (comma-separated, empty for none): "))
        drawer = self._ask("Associated lottery person (empty for none): ")
        try:
            self._prizes.add_prize(name, quantity, groups, drawer or None)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize '{name}' added.")

    def _load_default_prizes(self) -> None:
        errors = self._prizes.load_default_prizes()
        if errors:
            for error in errors:
                print(error)
        else:
            print("Preset prizes loaded.")

    def _configure_prize_rules(self) -> None:
        prizes = self._prizes.get_prizes()
        if not prizes:
            print("No prizes configured yet.")
            return
        self._print_prizes(prizes)
        position = self._ask_int("Enter the serial number of the prize to configure (0 to cancel): ")
        if not position:
            print("Cancelled.")
            return
        if not 1 <= position <= len(prizes):
            print("Invalid serial number.")
            return
        if self._users:
            info = self._lists.get_group_info(self._users)
            print("Available groups: " + ", ".join(info.keys()))
        groups = _split_csv(self._ask("Avoid groups (comma-separated, empty to clear): "))
        drawer = self._ask("Associated lottery person (empty to clear): ")
        if self._prizes.update_prize_rules(position, groups, drawer or None):
            print("Prize rules updated.")
        else:
            print("Failed to update prize rules.")

    def _show_prizes(self) -> None:
        prizes = self._prizes.get_prizes()
        if not prizes:
            print("No prizes configured yet.")
            return
        print("Prize list (lottery order):")
        self._print_prizes(prizes)

    def _reorder_prizes(self) -> None:
        prizes = self._prizes.get_prizes()
        if not prizes:
            print("No prizes configured yet.")
            return
        print("Current order:")
        self._print_prizes(prizes)
        text = self._ask("Enter the new order as serial numbers, e.g. '3 1 2': ")
        try:
            order = [int(item) for item in text.replace(",", " ").split()]
        except ValueError:
            print("Invalid input. Order not changed.")
            return
        if self._prizes.reorder_prizes(order):
            print("Prize order updated:")
            self._print_prizes(self._prizes.get_prizes())
        else:
            print("Invalid order. Each serial number must appear exactly once.")

    # ---------------------------------------------------------- lottery process
    def _start_lottery(self) -> None:
        if not self._users:
            print("Please load a participant list first.")
            return
        prizes = self._prizes.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self._results.get_all_winners():
            confirm = self._ask("A lottery has already been run. Start a new one and reset results? (y/n): ")
            if confirm.lower() != "y":
                print("Cancelled.")
                return

        self._results = ResultManager()
        self._lottery = LotteryManager(self._users)

        print()
        print("=" * 64)
        print("  Lottery started")
        print("  Commands during drawing: pause / continue / terminate")
        print("=" * 64)
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, prize)

        print()
        print("=" * 64)
        print("  Lottery finished - complete winner list")
        print("=" * 64)
        self._print_winner_summary(prizes)

    def _run_round(self, round_no: int, prize: Prize) -> None:
        lottery = self._lottery
        assert lottery is not None
        print()
        print("-" * 64)
        print(f"Round {round_no}: {prize.name} (quantity: {prize.quantity})")
        for rule in lottery.describe_rules(prize):
            print("  - " + rule)
        print("-" * 64)

        round_winners: list[Winner] = []
        for index in range(1, prize.quantity + 1):
            if not self._check_controls():
                break
            print(f"Currently drawing the {ordinal(index)} winner...")
            time.sleep(self._draw_delay)
            winner_user = lottery.draw_one(prize)
            if winner_user is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            winner = self._results.add_winner(winner_user, prize)
            round_winners.append(winner)
            print(
                f"Congratulations {winner_user.name} ({winner_user.department}) "
                f"for winning {prize.name}!"
            )

        lottery.finish_round(prize)

        print(f"Round {round_no} results ({prize.name}):")
        if not round_winners:
            print("  (no winners)")
        for winner in round_winners:
            print(f"  #{winner.order} {winner.user.name} ({winner.user.department})")

    def _check_controls(self) -> bool:
        """Process pending operator commands. Returns False if the round must end."""
        while True:
            command = self._reader.poll_line()
            if command is None:
                return True
            command = command.strip().lower()
            if not command:
                continue
            if command == "pause":
                if not self._pause_loop():
                    return False
            elif command == "terminate":
                print("Round terminated by operator.")
                return False
            elif command == "continue":
                print("Lottery is already running.")
            else:
                print(f"Unknown command '{command}'. Available: pause, continue, terminate.")

    def _pause_loop(self) -> bool:
        """Block until 'continue' (True) or 'terminate' (False)."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            line = self._reader.wait_line("> ")
            if line is None:
                raise _InputClosed()
            command = line.strip().lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                print("Round terminated by operator.")
                return False
            if command == "pause":
                print("Lottery is already paused.")
            else:
                print("While paused, type 'continue' or 'terminate'.")

    # ------------------------------------------------------------- results
    def _print_winner_summary(self, prizes: list[Prize]) -> None:
        grouped = self._results.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            print("No winners yet.")
            return
        for prize_name, winners in grouped.items():
            print(f"{prize_name}:")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  #{winner.order} {winner.user.name} ({winner.user.department})"
                )

    def _show_results(self) -> None:
        self._print_winner_summary(self._prizes.get_prizes())

    def _export_results(self) -> None:
        if not self._results.get_all_winners():
            print("No winners to export. Run the lottery first.")
            return
        _, message = self._results.export_to_csv(self._prizes.get_prizes())
        print(message)


def main() -> None:
    reader = ConsoleReader(sys.stdin)
    app = LotteryApp(reader)
    try:
        app.run()
    except KeyboardInterrupt:
        print("\nExited.")
