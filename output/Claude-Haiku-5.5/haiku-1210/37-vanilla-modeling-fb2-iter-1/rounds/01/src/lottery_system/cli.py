"""Command-line interface: menus, lottery process control and result display."""

from __future__ import annotations

import queue
import sys
import threading
from typing import Optional, TextIO

from lottery_system.defaults import CHENG_RU_GROUP
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager, describe_rule
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

DRAW_INTERVAL = 0.8  # seconds between draws; control commands are accepted during this window

TIMEOUT = object()
_EOF = object()

GO = "go"
TERMINATE = "terminate"
CLOSED = "closed"


class InputReader:
    """Reads stdin lines in a background thread so commands can be polled
    while the lottery is running."""

    def __init__(self, stream: Optional[TextIO] = None) -> None:
        self._stream = stream if stream is not None else sys.stdin
        self._queue: "queue.Queue[object]" = queue.Queue()
        self._closed = False
        self._thread = threading.Thread(target=self._pump, daemon=True)
        self._thread.start()

    def _pump(self) -> None:
        try:
            for line in self._stream:
                self._queue.put(line.rstrip("\r\n"))
        except (OSError, ValueError):
            pass
        finally:
            self._queue.put(_EOF)

    def read(self, prompt: str = "", timeout: Optional[float] = None):
        """Return a line (str), None on end of input, or TIMEOUT if nothing arrived."""
        if self._closed:
            return None
        if prompt:
            print(prompt, end="", flush=True)
        try:
            item = self._queue.get(timeout=timeout)
        except queue.Empty:
            return TIMEOUT
        if item is _EOF:
            self._closed = True
            return None
        return item


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def parse_group_selection(text: str, groups: list[str]) -> list[str]:
    """Parse comma-separated group numbers or names into a list of group names."""
    selected: list[str] = []
    for token in (part.strip() for part in text.split(",")):
        if not token:
            continue
        if token.isdigit():
            index = int(token)
            if 1 <= index <= len(groups):
                name = groups[index - 1]
            else:
                print(f"  Ignored invalid group number: {token}")
                continue
        else:
            name = token
        if name not in selected:
            selected.append(name)
    return selected


class LotteryApp:
    """Interactive application controller."""

    def __init__(self, reader: InputReader) -> None:
        self.reader = reader
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: Optional[LotteryManager] = None
        self.results: Optional[ResultManager] = None

    # ------------------------------------------------------------------ utils
    def _ask(self, prompt: str) -> Optional[str]:
        line = self.reader.read(prompt)
        if line is None:
            return None
        return line.strip()

    def _ask_positive_int(self, prompt: str) -> Optional[int]:
        while True:
            value = self._ask(prompt)
            if value is None:
                return None
            try:
                number = int(value)
                if number > 0:
                    return number
            except ValueError:
                pass
            print("Please enter a positive integer.")

    def _group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    def _confirm(self, prompt: str) -> bool:
        answer = self._ask(prompt)
        return answer is not None and answer.lower() in ("y", "yes")

    # ------------------------------------------------------------------- main
    def run(self) -> int:
        print("=" * 60)
        print("  Team Building Smart Lottery System")
        print("=" * 60)
        while True:
            self._print_main_menu()
            choice = self._ask("Select an option: ")
            if choice is None:
                print("\nInput closed. Exiting.")
                return 0
            if choice == "1":
                self._menu_participants()
            elif choice == "2":
                self._show_groups()
            elif choice == "3":
                self._menu_prizes()
            elif choice == "4":
                self._start_lottery()
            elif choice == "5":
                self._menu_results()
            elif choice == "0":
                print("Goodbye!")
                return 0
            else:
                print("Invalid option, please try again.")

    @staticmethod
    def _print_main_menu() -> None:
        print("\n=== Main Menu ===")
        print("1. Participant list management")
        print("2. View department groups")
        print("3. Prize configuration")
        print("4. Start lottery")
        print("5. Results & export")
        print("0. Exit")

    # ----------------------------------------------------------- participants
    def _menu_participants(self) -> None:
        while True:
            print("\n-- Participant List --")
            print("1. Load built-in default list")
            print("2. Upload custom txt list (each line: Name,Department Group)")
            print("0. Back")
            choice = self._ask("Select an option: ")
            if choice is None:
                return
            if choice == "1":
                self._load_default_list()
            elif choice == "2":
                self._load_custom_list()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        for error in errors:
            print(f"  - {error}")
        self.users = users
        groups = self.list_manager.get_group_info(users)
        print(f"Default list loaded: {len(users)} participant(s) in {len(groups)} group(s).")

    def _load_custom_list(self) -> None:
        path = self._ask("Enter the path of the txt file: ")
        if not path:
            print("Upload cancelled.")
            return

        users, errors = self.list_manager.load_custom_list(path)
        if errors:
            print(f"Validation found {len(errors)} issue(s):")
            for error in errors:
                print(f"  - {error}")

        if not users:
            print("No valid participants found. Upload terminated; previous list kept.")
            return

        if errors:
            answer = self._ask(
                f"Remove the invalid entries and keep {len(users)} valid participant(s)? "
                f"(y = keep valid data / n = terminate upload): "
            )
            if answer is None or answer.lower() not in ("y", "yes"):
                print("Upload terminated; previous list kept.")
                return

        self.users = users
        groups = self.list_manager.get_group_info(users)
        print(f"Custom list loaded: {len(users)} participant(s) in {len(groups)} group(s).")

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded. Please load a list first.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for index, (department, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {department}: {count} people")

    # ---------------------------------------------------------------- prizes
    def _menu_prizes(self) -> None:
        while True:
            print("\n-- Prize Configuration --")
            print("1. Load default prize library")
            print("2. Add custom prize")
            print("3. Set avoidance groups for a prize")
            print("4. View prizes (lottery sequence)")
            print("5. Reorder prize sequence")
            print("0. Back")
            choice = self._ask("Select an option: ")
            if choice is None:
                return
            if choice == "1":
                self._load_default_prizes()
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._set_avoid_groups()
            elif choice == "4":
                self._view_prizes()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _load_default_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        for error in errors:
            print(f"  - {error}")
        print("Default prize library loaded.")

    def _select_groups(self) -> Optional[list[str]]:
        groups = self._group_names()
        if groups:
            print("Available department groups:")
            for index, group in enumerate(groups, start=1):
                print(f"  {index}. {group}")
        text = self._ask(
            "Avoidance groups (numbers or names, comma-separated; empty for none): "
        )
        if text is None:
            return None
        return parse_group_selection(text, groups)

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            print("Prize name is required.")
            return
        quantity = self._ask_positive_int("Prize quantity: ")
        if quantity is None:
            return
        groups = self._select_groups()
        if groups is None:
            return
        drawer = self._ask("Associated lottery person (empty for none): ")
        if drawer is None:
            return
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer or None)
            print("Prize added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._view_prizes()
        answer = self._ask("Enter the prize number: ")
        if answer is None or not answer.isdigit() or not 1 <= int(answer) <= len(prizes):
            print("Invalid prize number.")
            return
        groups = self._select_groups()
        if groups is None:
            return
        self.prize_manager.set_avoid_groups(int(answer) - 1, groups)
        print(f"Avoidance groups updated for '{prizes[int(answer) - 1].name}'.")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize sequence:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "-"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {prize.associated_drawer or '-'} | avoid: {avoid}"
            )
            print(f"       Rule: {describe_rule(prize)}")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._view_prizes()
        text = self._ask(
            "Enter the new order as serial numbers, e.g. '2 1 3' (empty to cancel): "
        )
        if not text:
            return
        try:
            order = [int(item) for item in text.replace(",", " ").split()]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # --------------------------------------------------------------- lottery
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure the prize library first.")
            return
        if self.results is not None and self.results.get_all_winners():
            if not self._confirm(
                "A previous lottery exists. Starting again clears its results. "
                "Continue? (y/n): "
            ):
                return

        self.lottery = LotteryManager(self.users)
        self.results = ResultManager()

        total = len(prizes)
        print(
            f"\nLottery starts! {total} round(s) in configured order.\n"
            f"Commands during the lottery: 'pause' / 'continue' / 'terminate'."
        )
        for number, prize in enumerate(prizes, start=1):
            outcome = self._run_round(number, total, prize)
            if outcome == CLOSED:
                print("\nInput closed; lottery stopped.")
                break

        print("\nAll rounds completed.")
        self._print_final_results(prizes)

    def _run_round(self, number: int, total: int, prize: Prize) -> str:
        assert self.lottery is not None and self.results is not None
        print(f"\n========== Round {number}/{total}: {prize.name} ==========")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {describe_rule(prize)}")
        if self.lottery.is_fallback_active(prize):
            print(
                f"Fallback mechanism active: only {CHENG_RU_GROUP} members "
                f"are eligible in this round."
            )

        round_winners: list[User] = []
        for position in range(1, prize.quantity + 1):
            control = self._check_control(DRAW_INTERVAL)
            if control == CLOSED:
                self._print_round_results(number, prize, round_winners)
                return CLOSED
            if control == TERMINATE:
                print("Round terminated by operator; remaining draws skipped.")
                break

            print(f"Currently drawing the {ordinal(position)} winner...")
            winner = self.lottery.draw(prize)
            if winner is None:
                print("No eligible participants remain for this prize; round ends early.")
                break
            self.results.add_winner(winner, prize)
            round_winners.append(winner)
            print(
                f"Congratulations {winner.name} ({winner.department}) "
                f"for winning {prize.name}"
            )

        self._print_round_results(number, prize, round_winners)
        return GO

    def _check_control(self, timeout: float) -> str:
        command = self.reader.read(timeout=timeout)
        if command is TIMEOUT:
            return GO
        if command is None:
            return CLOSED
        text = command.strip().lower()
        if text == "pause":
            return self._paused_loop()
        if text == "terminate":
            return TERMINATE
        if text in ("", "continue"):
            return GO
        print(f"Unknown command '{command}' during lottery. Available: pause, terminate.")
        return GO

    def _paused_loop(self) -> str:
        print("Lottery PAUSED. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = self.reader.read(prompt="(paused) > ")
            if command is None:
                return CLOSED
            text = command.strip().lower()
            if text == "continue":
                print("Lottery resumed.")
                return GO
            if text == "terminate":
                return TERMINATE
            if text == "pause":
                print("Lottery is already paused.")
            else:
                print("Type 'continue' to resume or 'terminate' to end this round.")

    @staticmethod
    def _print_round_results(number: int, prize: Prize, winners: list[User]) -> None:
        print(f"\n--- Round {number} results: {prize.name} ---")
        if not winners:
            print("No winners in this round.")
            return
        for index, user in enumerate(winners, start=1):
            print(f"  {index}. {user.name} ({user.department})")

    def _print_final_results(self, prizes: list[Prize]) -> None:
        if self.results is None:
            return
        print("\n==================== Final Winner List ====================")
        by_prize = self.results.get_winners_by_prize(prizes)
        ordered = sorted(enumerate(prizes), key=lambda pair: (pair[1].level, pair[0]))
        any_winner = False
        for _, prize in ordered:
            winners = by_prize.get(prize.name, [])
            print(f"\n[{prize.name}] ({len(winners)}/{prize.quantity} awarded)")
            for winner in winners:
                any_winner = True
                print(
                    f"  {winner.user.name} ({winner.user.department}) "
                    f"- {winner.winning_time:%H:%M:%S}"
                )
        if not any_winner:
            print("No winners were drawn.")

    # ---------------------------------------------------------------- results
    def _menu_results(self) -> None:
        while True:
            print("\n-- Results & Export --")
            print("1. View final winner list")
            print("2. Export winner list (CSV format, current directory)")
            print("0. Back")
            choice = self._ask("Select an option: ")
            if choice is None:
                return
            if choice == "1":
                if self.results is None or not self.results.get_all_winners():
                    print("No lottery results yet.")
                else:
                    self._print_final_results(self.prize_manager.get_prizes())
            elif choice == "2":
                if self.results is None or not self.results.get_all_winners():
                    print("No lottery results yet.")
                else:
                    _, message = self.results.export_to_csv(self.prize_manager.get_prizes())
                    print(message)
            elif choice == "0":
                return
            else:
                print("Invalid option.")


def main() -> int:
    reader = InputReader()
    try:
        return LotteryApp(reader).run()
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 130
