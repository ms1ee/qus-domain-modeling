"""Interactive command-line interface for the team building lottery system."""

import queue
import sys
import threading
import time

from lottery_system.models import Prize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager

DRAW_DELAY_SECONDS = 0.3

MENU_TEXT = """
==============================================
 Team Building Smart Lottery System
==============================================
 1. Load built-in default participant list
 2. Upload custom participant list (txt)
 3. View department groups
 4. Prize configuration
 5. Start lottery
 6. View results / export results
 0. Exit
"""

PRIZE_MENU_TEXT = """
--- Prize Configuration ---
 1. Load preset prizes
 2. Add custom prize
 3. Edit avoidance groups of a prize
 4. Edit lottery person of a prize
 5. Reorder prizes (lottery sequence)
 6. View prizes
 0. Back to main menu
"""


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class InputHandler:
    """Reads stdin in a background thread so that control commands can be
    checked while the lottery is running."""

    def __init__(self, stream=None) -> None:
        self._stream = stream or sys.stdin
        self._queue: queue.Queue = queue.Queue()
        self._closed = False
        self._thread = threading.Thread(target=self._read_loop, daemon=True)
        self._thread.start()

    def _read_loop(self) -> None:
        try:
            for line in self._stream:
                self._queue.put(line.rstrip("\n"))
        except (OSError, ValueError):
            pass
        self._queue.put(None)

    @property
    def closed(self) -> bool:
        return self._closed

    def _take(self, block: bool) -> str | None:
        if self._closed:
            return None
        try:
            item = self._queue.get(block=block)
        except queue.Empty:
            return None
        if item is None:
            self._closed = True
            return None
        return item.strip()

    def read_line(self, prompt: str = "") -> str | None:
        print(prompt, end="", flush=True)
        return self._take(block=True)

    def poll_command(self) -> str | None:
        """Non-blocking read of a control command (lower-cased)."""
        item = self._take(block=False)
        return item.lower() if item is not None else None

    def wait_command(self) -> str | None:
        """Blocking read of a control command (lower-cased)."""
        item = self._take(block=True)
        return item.lower() if item is not None else None


class LotteryApp:
    """Drives the menu-based lottery process."""

    def __init__(self, io: InputHandler | None = None) -> None:
        self.io = io or InputHandler()
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list = []
        self.lottery: LotteryManager | None = None
        self.draw_delay = DRAW_DELAY_SECONDS

    # ------------------------------------------------------------------ helpers
    def _ask(self, prompt: str) -> str:
        value = self.io.read_line(prompt)
        return "" if value is None else value

    # --------------------------------------------------------------- main loop
    def run(self) -> None:
        print(MENU_TEXT)
        while not self.io.closed:
            choice = self._ask("Select an option: ")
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
                self._view_results()
            elif choice == "0":
                print("Goodbye!")
                break
            else:
                print("Invalid option, please try again.")
            if not self.io.closed:
                print(MENU_TEXT)

    # ------------------------------------------------------------ list module
    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._apply_user_list(users, errors)

    def _upload_custom_list(self) -> None:
        path = self._ask("Enter the txt file path (format per line: Name,Department): ").strip()
        if not path:
            print("Upload cancelled.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        if any(error.startswith("File Error") for error in errors):
            for error in errors:
                print(error)
            print("Upload terminated. Current list unchanged.")
            return
        self._apply_user_list(users, errors)

    def _apply_user_list(self, users: list, errors: list[str]) -> bool:
        valid, duplicates = self.list_manager.validate_users(users)
        issues = list(errors)
        issues.extend(
            f"Duplicate name: {user.name} ({user.department})" for user in duplicates
        )
        if issues:
            print("Validation issues found:")
            for issue in issues:
                print(f"  - {issue}")
            choice = self._ask(
                "Type 'r' to remove invalid/duplicate entries and continue, "
                "or 't' to terminate the upload: "
            ).strip().lower()
            if choice != "r":
                print("Upload terminated. Current list unchanged.")
                return False
        self.users = valid
        if not self.users:
            print("Warning: no valid participants loaded.")
        else:
            print(f"Loaded {len(self.users)} participant(s).")
        self._show_groups()
        return True

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for index, (department, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {department}: {count} member(s)")
        print(f"Total groups: {len(info)}")

    def _choose_groups(self) -> list[str]:
        groups = list(self.list_manager.get_group_info(self.users).keys())
        if not groups:
            print("No participant list loaded; no groups available.")
            return []
        print("Available groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        text = self._ask("Select avoidance groups by number (comma/space separated, blank for none): ")
        selected: list[str] = []
        for token in text.replace(",", " ").split():
            if token.isdigit() and 1 <= int(token) <= len(groups):
                group = groups[int(token) - 1]
                if group not in selected:
                    selected.append(group)
            else:
                print(f"Ignored invalid selection '{token}'.")
        return selected

    # ---------------------------------------------------------- prize module
    def _prize_menu(self) -> None:
        while not self.io.closed:
            print(PRIZE_MENU_TEXT)
            choice = self._ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(error)
                print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._edit_avoid_groups()
            elif choice == "4":
                self._edit_drawer()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "6":
                self._show_prizes()
            elif choice == "0":
                break
            else:
                print("Invalid option.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for index, prize in enumerate(prizes, start=1):
            print(self._format_prize_line(index, prize))

    @staticmethod
    def _format_prize_line(index: int, prize: Prize) -> str:
        avoid = ", ".join(prize.avoid_groups) or "None"
        drawer = prize.associated_drawer or "None"
        return (
            f"{index}. {prize.name} | quantity: {prize.quantity} | "
            f"lottery person: {drawer} | avoid groups: {avoid}"
        )

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ").strip()
        quantity_text = self._ask("Quantity: ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Invalid quantity.")
            return
        drawer = self._ask("Associated lottery person (blank for none): ").strip() or None
        avoid_groups = self._choose_groups()
        try:
            self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
        except ValueError as exc:
            print(f"Could not add prize: {exc}")
            return
        print("Prize added.")

    def _select_prize_position(self) -> int | None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return None
        self._show_prizes()
        text = self._ask("Enter prize number: ").strip()
        if not text.isdigit() or not 1 <= int(text) <= len(prizes):
            print("Invalid prize number.")
            return None
        return int(text)

    def _edit_avoid_groups(self) -> None:
        position = self._select_prize_position()
        if position is None:
            return
        groups = self._choose_groups()
        if self.prize_manager.set_avoid_groups(position, groups):
            print("Avoidance groups updated.")

    def _edit_drawer(self) -> None:
        position = self._select_prize_position()
        if position is None:
            return
        drawer = self._ask("New lottery person (blank for none): ").strip() or None
        if self.prize_manager.set_associated_drawer(position, drawer):
            print("Lottery person updated.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask("Enter new order as serial numbers, e.g. '2 1 3': ")
        tokens = text.replace(",", " ").split()
        try:
            order = [int(token) for token in tokens]
        except ValueError:
            print("Invalid input: please enter numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._show_prizes()
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # ------------------------------------------------------- lottery process
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Please configure prizes first.")
            return
        if self.lottery and self.lottery.result_manager.all_winners():
            answer = self._ask(
                "A previous lottery exists and its results will be discarded. Continue? (y/n): "
            ).strip().lower()
            if answer != "y":
                return

        self.lottery = LotteryManager(self.users)
        print("\n=== Lottery started ===")
        print("Control commands during draws: 'pause', 'continue', 'terminate'")
        for number, prize in enumerate(prizes, start=1):
            if not self._run_round(number, len(prizes), prize):
                print("Input closed; lottery stopped.")
                break
        print("\n=== Lottery finished ===")
        self._print_results(prizes)

    def _run_round(self, number: int, total: int, prize: Prize) -> bool:
        """Run one lottery round. Returns False if input has been closed."""
        drawer = prize.associated_drawer or "None"
        print("-" * 60)
        print(f"Round {number}/{total}: {prize.name}")
        print(f"Quantity: {prize.quantity} | Lottery person: {drawer}")
        print(f"Rule: {self.lottery.describe_rules(prize)}")
        self._ask("Press Enter to start this round...")
        if self.io.closed:
            return False

        round_winners = []
        for position in range(1, prize.quantity + 1):
            if self._check_control():
                print("Round terminated manually; skipping remaining draws.")
                break
            print(f"Currently drawing the {ordinal(position)} winner...")
            time.sleep(self.draw_delay)
            winner = self.lottery.draw_winner(prize)
            if winner is None:
                print("No eligible participants remain for this prize; round ends.")
                break
            round_winners.append(winner)
            print(
                f"Congratulations {winner.user.name} ({winner.user.department}) "
                f"for winning {prize.name}!"
            )

        self.lottery.record_round_result(prize, round_winners)
        print(f"Round {number} result ({len(round_winners)}/{prize.quantity}):")
        for winner in round_winners:
            print(f"  {winner.winning_order}. {winner.user.name} | {winner.user.department}")
        return not self.io.closed

    def _check_control(self) -> bool:
        """Process queued control commands. Returns True if the round must end."""
        while True:
            command = self.io.poll_command()
            if command is None:
                return False
            if command == "":
                continue
            if command == "terminate":
                return True
            if command == "pause":
                print("[PAUSED] Type 'continue' to resume or 'terminate' to end this round.")
                if self._wait_until_resumed():
                    return True
                continue
            if command == "continue":
                print("[INFO] Lottery is already running.")
            else:
                print(f"[INFO] Unknown command '{command}' ignored.")

    def _wait_until_resumed(self) -> bool:
        """Block while paused. Returns True if the round must terminate."""
        while True:
            command = self.io.wait_command()
            if command is None:
                return True
            if command == "":
                continue
            if command == "continue":
                print("[RESUMED] Lottery resumed.")
                return False
            if command == "terminate":
                return True
            print("[PAUSED] Please type 'continue' or 'terminate'.")

    # ------------------------------------------------------------- results
    def _print_results(self, prizes: list[Prize]) -> None:
        if self.lottery is None:
            print("No lottery results yet.")
            return
        grouped = self.lottery.result_manager.get_winners_by_prize(prizes)
        print("\n==== Winner List ====")
        for prize in sorted(prizes, key=lambda item: item.level):
            winners = grouped.get(prize.name, [])
            print(f"[{prize.name}] ({len(winners)}/{prize.quantity})")
            if not winners:
                print("  (no winners)")
            for index, winner in enumerate(winners, start=1):
                print(
                    f"  {index}. {winner.user.name} | {winner.user.department} | {winner.prize_name}"
                )

    def _view_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        self._print_results(prizes)
        if self.lottery is None or not self.lottery.result_manager.all_winners():
            return
        answer = self._ask("Export results to txt file? (y/n): ").strip().lower()
        if answer == "y":
            _, message = self.lottery.result_manager.export_to_csv(prizes)
            print(message)


def main() -> None:
    LotteryApp().run()
