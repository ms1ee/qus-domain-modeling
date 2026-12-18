"""Command-line interaction for the team building lottery system."""
from __future__ import annotations

import queue
import sys
import threading
import time

from lottery_system.models import DRAWERS, Prize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager, describe_rules
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner

DRAW_INTERVAL_SECONDS = 1.0

BANNER = "=" * 60 + "\n   Team Building Smart Lottery System\n" + "=" * 60

MENU_ITEMS = [
    ("1", "Load built-in default participant list"),
    ("2", "Upload custom participant list (txt)"),
    ("3", "View department groups and member counts"),
    ("4", "Load default prize library"),
    ("5", "Add custom prize"),
    ("6", "Edit prize settings (lottery person / avoidance groups)"),
    ("7", "View and reorder prizes"),
    ("8", "Start lottery"),
    ("9", "Export winner list to txt (CSV format)"),
    ("0", "Exit"),
]


class CommandReader:
    """Reads stdin in a background thread so commands can be polled during a lottery."""

    def __init__(self, stream=None) -> None:
        self._stream = stream if stream is not None else sys.stdin
        self._queue: "queue.Queue[str | None]" = queue.Queue()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        try:
            for line in self._stream:
                self._queue.put(line.rstrip("\r\n"))
        except (OSError, ValueError):
            pass
        finally:
            self._queue.put(None)

    def readline(self) -> str:
        """Blocking read of one line. Raises EOFError at end of input."""
        item = self._queue.get()
        if item is None:
            raise EOFError
        return item

    def poll(self, timeout: float | None) -> str | None:
        """Wait up to ``timeout`` seconds (None = block) for a line. Returns None if nothing arrived."""
        try:
            item = self._queue.get(timeout=timeout)
        except queue.Empty:
            return None
        if item is None:
            raise EOFError
        return item.strip()


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def parse_positive_int(text: str) -> int | None:
    try:
        value = int(text.strip())
    except ValueError:
        return None
    return value if value > 0 else None


class LotteryApp:
    """Interactive application controller."""

    def __init__(self, reader: CommandReader | None = None) -> None:
        self.reader = reader if reader is not None else CommandReader()
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.results = ResultManager()
        self.users: list = []
        self.handlers = {
            "1": self.load_default_participants,
            "2": self.upload_custom_participants,
            "3": self.show_groups,
            "4": self.load_default_prizes,
            "5": self.add_custom_prize,
            "6": self.edit_prize,
            "7": self.reorder_prizes,
            "8": self.start_lottery,
            "9": self.export_results,
        }

    # ------------------------------------------------------------------ helpers
    def _ask(self, prompt: str) -> str:
        print(prompt, end="", flush=True)
        return self.reader.readline().strip()

    @staticmethod
    def _show_errors(errors: list[str]) -> None:
        for error in errors:
            print(f"  ! {error}")

    def _known_groups(self) -> list[str]:
        if not self.users:
            return []
        return list(self.list_manager.get_group_info(self.users).keys())

    def _print_menu(self) -> None:
        print()
        print("-" * 60)
        for key, label in MENU_ITEMS:
            print(f"  {key}. {label}")
        print("-" * 60)

    @staticmethod
    def _print_prizes(prizes: list[Prize]) -> None:
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "None"
            avoid = ", ".join(prize.avoid_groups) or "None"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {drawer} | avoid groups: {avoid}"
            )

    def _choose_drawer(self) -> str | None:
        print("Associated lottery person:")
        print("  0. None")
        for index, drawer in enumerate(DRAWERS, start=1):
            print(f"  {index}. {drawer}")
        while True:
            choice = self._ask("Select lottery person: ")
            if choice.isdigit() and 0 <= int(choice) <= len(DRAWERS):
                index = int(choice)
                return None if index == 0 else DRAWERS[index - 1]
            print("Invalid choice, please try again.")

    def _choose_avoid_groups(self) -> list[str]:
        groups = self._known_groups()
        if groups:
            print("Known groups: " + ", ".join(groups))
        text = self._ask("Avoidance groups (comma-separated, blank for none): ")
        result: list[str] = []
        for part in text.split(","):
            group = part.strip()
            if not group or group in result:
                continue
            if groups and group not in groups:
                print(f"Warning: '{group}' is not a current participant group; kept anyway.")
            result.append(group)
        return result

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            value = parse_positive_int(self._ask(prompt))
            if value is not None:
                return value
            print("Please enter a positive integer.")

    def _ask_index(self, prompt: str, count: int) -> int | None:
        text = self._ask(prompt)
        if text.isdigit() and 1 <= int(text) <= count:
            return int(text) - 1
        print("Invalid prize number.")
        return None

    # ----------------------------------------------------------- menu handlers
    def load_default_participants(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._show_errors(errors)
        self.users = users
        print(f"Loaded {len(users)} participants from the default list.")

    def upload_custom_participants(self) -> None:
        path = self._ask("Enter the path of the txt file: ")
        if not path:
            print("No path given. Upload cancelled.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        if not errors:
            self.users = users
            print(f"Loaded {len(users)} participants from '{path}'.")
            return
        print(f"Found {len(errors)} problem(s) in the uploaded list:")
        self._show_errors(errors)
        print("  1 = remove invalid/duplicate data and continue")
        print("  2 = terminate upload")
        choice = self._ask("Select: ")
        if choice == "1":
            if not users:
                print("No valid participants remain. Upload cancelled.")
                return
            self.users = users
            print(f"Loaded {len(users)} valid participants (invalid data removed).")
        else:
            print("Upload terminated. Participant list unchanged.")

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for department, count in info.items():
            print(f"  {department}: {count} member(s)")
        print(f"Total: {len(self.users)} participant(s) in {len(info)} group(s).")

    def load_default_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        self._show_errors(errors)
        print("Default prize library loaded.")

    def add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            print("Prize name must not be empty.")
            return
        quantity = self._ask_positive_int("Quantity: ")
        drawer = self._choose_drawer()
        avoid_groups = self._choose_avoid_groups()
        try:
            self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize '{name}' added.")

    def edit_prize(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prizes(prizes)
        index = self._ask_index("Select prize number to edit: ", len(prizes))
        if index is None:
            return
        prize = prizes[index]
        prize.associated_drawer = self._choose_drawer()
        prize.avoid_groups = self._choose_avoid_groups()
        print(f"Prize '{prize.name}' updated.")

    def reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Current lottery sequence:")
        self._print_prizes(prizes)
        if len(prizes) < 2:
            return
        text = self._ask("Enter new order as serial numbers (e.g. 3 1 2), blank to keep: ")
        if not text:
            return
        try:
            numbers = [int(item) for item in text.replace(",", " ").split()]
        except ValueError:
            print("Invalid input. Please enter serial numbers only.")
            return
        if not self.prize_manager.reorder_prizes(numbers):
            print(f"Invalid order. Please use each serial number 1-{len(prizes)} exactly once.")
            return
        print("New lottery sequence:")
        self._print_prizes(self.prize_manager.get_prizes())

    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return
        if self.results.get_all_winners():
            print("Previous lottery results are cleared for this new lottery.")
        self.results = ResultManager()
        lottery = LotteryManager(self.users)
        print("=== Lottery started. Commands: pause / continue / terminate ===")
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(lottery, prize, round_no, len(prizes))
        self._print_final_summary(prizes)

    def export_results(self) -> None:
        if not self.results.get_all_winners():
            print("No results to export. Run a lottery first.")
            return
        _, message = self.results.export_to_csv(self.prize_manager.get_prizes())
        print(message)

    # ---------------------------------------------------------- lottery engine
    def _wait_with_commands(self, seconds: float) -> str | None:
        """Wait for the draw interval while handling pause/terminate commands.

        Returns "terminate" if the current round must end, otherwise None.
        """
        deadline = time.monotonic() + seconds
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            command = self.reader.poll(min(remaining, 0.1))
            if command is None:
                continue
            command = command.lower()
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume_command = (self.reader.poll(None) or "").lower()
                    if resume_command == "continue":
                        print("Lottery resumed.")
                        break
                    if resume_command == "terminate":
                        return "terminate"
            elif command == "terminate":
                return "terminate"

    def _run_round(
        self, lottery: LotteryManager, prize: Prize, round_no: int, total_rounds: int
    ) -> None:
        print()
        print(f"--- Round {round_no}/{total_rounds}: {prize.name} | Quantity: {prize.quantity} ---")
        for rule in describe_rules(prize):
            print(f"  Rule: {rule}")

        round_winners: list[Winner] = []
        for _ in range(prize.quantity):
            draw_no = len(self.results.get_all_winners()) + 1
            print(f"Currently drawing the {ordinal(draw_no)} winner...")
            if self._wait_with_commands(DRAW_INTERVAL_SECONDS) == "terminate":
                print("Current round terminated and skipped.")
                break
            winner_user = lottery.draw(prize)
            if winner_user is None:
                print("No eligible candidates remain for this prize.")
                break
            winner = self.results.add_winner(winner_user, prize)
            round_winners.append(winner)
            print(
                f"Congratulations {winner_user.name} ({winner_user.department}) "
                f"for winning {prize.name}!"
            )

        print(f"Round results for {prize.name}:")
        if not round_winners:
            print("  (no winners)")
        for winner in round_winners:
            print(
                f"  {winner.draw_order}. {winner.user.name} ({winner.user.department})"
            )

    def _print_final_summary(self, prizes: list[Prize]) -> None:
        print()
        print("=== Final Winner List (by prize level, then winning order) ===")
        grouped = self.results.get_winners_by_prize(prizes)
        for prize in sorted(prizes, key=lambda item: item.level):
            print(f"[{prize.name}]")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  {winner.draw_order}. {winner.user.name} "
                    f"({winner.user.department}) - {winner.prize_name}"
                )
        print("Lottery finished. Use menu option 9 to export the winner list.")

    # ---------------------------------------------------------------- main loop
    def run(self) -> None:
        print(BANNER_TEXT)
        handlers = self.handlers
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


BANNER_TEXT = BANNER


def main() -> None:
    app = LotteryApp()
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting lottery system.")
