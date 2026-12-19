"""Command-line interaction for the team building lottery."""
from __future__ import annotations

import queue
import re
import sys
import threading
import time

from lottery_system.models import LI_BIN, LOTTERY_PERSONS, MA_JIAQI, Prize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

DRAW_INTERVAL_SECONDS = 1.0
COMMAND_POLL_SECONDS = 0.1
_LIST_SPLIT_PATTERN = re.compile(r"[,;]")


class InputReader:
    """Reads stdin in a background thread so commands can arrive mid-lottery."""

    def __init__(self):
        self._queue: queue.Queue = queue.Queue()
        thread = threading.Thread(target=self._run, daemon=True)
        thread.start()

    def _run(self) -> None:
        while True:
            try:
                line = sys.stdin.readline()
            except (OSError, ValueError):
                line = ""
            if line == "":
                self._queue.put(None)
                return
            self._queue.put(line.rstrip("\n"))

    def poll(self) -> str | None:
        """Non-blocking read. Returns None when no line is available."""
        try:
            line = self._queue.get_nowait()
        except queue.Empty:
            return None
        return self._check_eof(line)

    def get(self, timeout: float | None = None) -> str:
        """Blocking read. Raises queue.Empty on timeout, EOFError on end of input."""
        line = self._queue.get(timeout=timeout)
        return self._check_eof(line)

    def _check_eof(self, line):
        if line is None:
            # Keep the sentinel so every later reader also sees end of input.
            self._queue.put(None)
            raise EOFError
        return line


def ordinal(number: int) -> str:
    if 11 <= number % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def describe_prize(prize: Prize) -> str:
    parts = []
    if prize.associated_drawer:
        parts.append(f"Lottery person: {prize.associated_drawer}")
    else:
        parts.append("Lottery person: any")
    if prize.associated_drawer == LI_BIN:
        parts.append("only previous winners excluded")
    else:
        parts.append("previous winners excluded")
        if prize.avoid_groups:
            parts.append("avoid groups (drawn last): " + ", ".join(prize.avoid_groups))
        if prize.associated_drawer == MA_JIAQI:
            parts.append("Cheng Ru group protection applies if triggered")
    return "; ".join(parts)


def parse_list(text: str) -> list[str]:
    return [item.strip() for item in _LIST_SPLIT_PATTERN.split(text) if item.strip()]


class LotteryApp:
    """Interactive application controlling setup, lottery and results."""

    def __init__(self, reader: InputReader):
        self.reader = reader
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list = []
        self.lottery: LotteryManager | None = None
        self.paused = False

    # ----- input helpers -------------------------------------------------
    def _ask(self, prompt: str) -> str:
        print(prompt, end="", flush=True)
        return self.reader.get().strip()

    # ----- main flow -----------------------------------------------------
    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building Smart Lottery System")
        print("=" * 60)
        self._setup_list()
        self._show_groups()
        self._setup_prizes()
        self._start_lottery()
        self._show_summary()
        self._export_menu()

    # ----- list setup ----------------------------------------------------
    def _setup_list(self) -> None:
        while True:
            print("\n--- List Setup ---")
            print("1. Load built-in default list")
            print("2. Upload custom txt list")
            choice = self._ask("Select option: ")
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = self._ask("Enter txt file path: ")
                users, errors = self.list_manager.load_custom_list(path)
            else:
                print("Invalid option.")
                continue
            valid = self._verify_list(users, errors)
            if valid is None:
                print("List upload terminated. Please load a list again.")
                continue
            self.users = valid
            print(f"Loaded {len(self.users)} valid participants.")
            return

    def _verify_list(self, users, errors):
        if errors:
            print("Invalid data found:")
            for error in errors:
                print(f"  {error}")
            answer = self._ask("Enter 'r' to remove invalid lines and continue, "
                               "or 'q' to terminate upload: ").lower()
            if answer != "r":
                return None
        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names found (later entries):")
            for user in duplicates:
                print(f"  {user.name} ({user.department})")
            answer = self._ask("Enter 'r' to keep first occurrences and remove duplicates, "
                               "or 'q' to terminate upload: ").lower()
            if answer != "r":
                return None
        if not valid:
            print("No valid participants found.")
            return None
        return valid

    def _show_groups(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        print("\n--- Department Groups ---")
        for group, count in info.items():
            print(f"  {group}: {count} people")
        print(f"  Total: {len(self.users)} people")
        self._groups = list(info.keys())

    # ----- prize setup ---------------------------------------------------
    def _setup_prizes(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            print("1. Load preset prizes")
            print("2. Add custom prize")
            print("3. Set avoidance groups / lottery person for a prize")
            print("4. Reorder lottery rounds")
            print("5. View prizes")
            print("6. Finish configuration and start lottery")
            choice = self._ask("Select option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"  {error}")
                if not errors:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._configure_prize_rules()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                self._show_prizes()
            elif choice == "6":
                if not self.prize_manager.get_prizes():
                    print("Please add at least one prize first.")
                    continue
                return
            else:
                print("Invalid option.")

    def _ask_groups(self) -> list[str]:
        print(f"Known groups: {', '.join(self._groups)}")
        return parse_list(self._ask("Avoidance groups (comma-separated, blank for none): "))

    def _ask_drawer(self) -> str | None:
        print("Associated lottery person:")
        print("  0. None")
        for index, person in enumerate(LOTTERY_PERSONS, start=1):
            print(f"  {index}. {person}")
        text = self._ask("Select number or type a name (blank for none): ").strip()
        if not text or text == "0":
            return None
        if text.isdigit():
            index = int(text)
            if 1 <= index <= len(LOTTERY_PERSONS):
                return LOTTERY_PERSONS[index - 1]
            print("Invalid selection; no lottery person assigned.")
            return None
        return text

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Quantity: ")
        if not quantity_text.isdigit() or int(quantity_text) < 1:
            print("Quantity must be a positive integer.")
            return
        groups = self._ask_groups()
        drawer = self._ask_drawer()
        try:
            self.prize_manager.add_prize(name, int(quantity_text), groups, drawer)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print("Prize added.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\n--- Prizes ---")
        for index, prize in enumerate(prizes, start=1):
            print(f"{index}. {prize.name} x{prize.quantity}")
            print(f"     {describe_prize(prize)}")

    def _configure_prize_rules(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask("Select prize number: ")
        if not text.isdigit() or not 1 <= int(text) <= len(prizes):
            print("Invalid prize number.")
            return
        prize = prizes[int(text) - 1]
        groups = self._ask_groups()
        drawer = self._ask_drawer()
        self.prize_manager.update_prize_rules(prize.name, groups, drawer)
        print("Prize rules updated.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask("Enter new order as serial numbers separated by spaces: ")
        try:
            order = [int(item) for item in text.split()]
        except ValueError:
            print("Invalid input: please enter numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # ----- lottery process -----------------------------------------------
    def _start_lottery(self) -> None:
        prizes = self.prize_manager.get_prizes()
        self.lottery = LotteryManager(self.users)
        self._ask("\nPress Enter to start the lottery "
                  "(commands during lottery: pause / continue / terminate): ")
        round_results: list = []
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, prize, round_results)
        print("\nAll lottery rounds completed.")

    def _run_round(self, index: int, prize: Prize, round_results: list) -> None:
        print("\n" + "=" * 60)
        print(f"Round {index}: {prize.name} | Quantity: {prize.quantity}")
        print(f"Rule: {describe_prize(prize)}")
        print("=" * 60)
        round_winners = []
        drawn = 0
        terminated = False
        while drawn < prize.quantity:
            command = self._handle_commands()
            if command == "terminate":
                terminated = True
                break
            print(f"Currently drawing the {ordinal(drawn + 1)} winner...")
            winner = self.lottery.draw_winner(prize)
            if winner is None:
                print("No eligible candidates remain for this prize.")
                break
            drawn += 1
            self.result_manager.add_winner(winner, prize)
            round_winners.append(winner)
            print(f"Congratulations {winner.name} ({winner.department}) "
                  f"for winning {prize.name}!")
            if drawn < prize.quantity:
                command = self._wait(DRAW_INTERVAL_SECONDS)
                if command == "terminate":
                    terminated = True
                    break
        self.lottery.end_round(prize)
        if terminated:
            print("Current round terminated by command.")
        print(f"\nRound {index} results ({prize.name}):")
        if not round_winners:
            print("  No winners in this round.")
        for position, winner in enumerate(round_winners, start=1):
            print(f"  {position}. {winner.name} ({winner.department})")
        round_results.extend(round_winners)

    def _apply_command(self, line: str) -> str | None:
        command = line.strip().lower()
        if not command:
            return None
        if command == "pause":
            if not self.paused:
                self.paused = True
                print("Lottery paused. Type 'continue' to resume.")
        elif command == "continue":
            if self.paused:
                self.paused = False
                print("Lottery resumed.")
        elif command == "terminate":
            print("Terminating current round...")
            return "terminate"
        else:
            print(f"Unknown command '{line.strip()}'. Use: pause, continue, terminate.")
        return None

    def _handle_commands(self) -> str | None:
        """Process pending commands; blocks while paused.
        Returns 'terminate' if the current round must end."""
        while True:
            line = self.reader.poll()
            if line is None:
                break
            if self._apply_command(line) == "terminate":
                self.paused = False
                return "terminate"
        while self.paused:
            print("Lottery is paused. Type 'continue' to resume or 'terminate' to end this round.")
            line = self.reader.get()
            if self._apply_command(line) == "terminate":
                self.paused = False
                return "terminate"
        return None

    def _wait(self, seconds: float) -> str | None:
        """Pause between draws while still honoring commands."""
        end = time.monotonic() + seconds
        while True:
            command = self._handle_commands()
            if command:
                return command
            remaining = end - time.monotonic()
            if remaining <= 0:
                return None
            try:
                line = self.reader.get(timeout=min(COMMAND_POLL_SECONDS, remaining))
            except queue.Empty:
                continue
            if self._apply_command(line) == "terminate":
                self.paused = False
                return "terminate"

    # ----- results -------------------------------------------------------
    def _show_summary(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n" + "=" * 60)
        print("Final Winner List (by prize level, then winning order)")
        print("=" * 60)
        if not any(grouped.values()):
            print("No winners.")
            return
        for prize_name, winners in grouped.items():
            if not winners:
                continue
            print(f"\n{prize_name}:")
            for position, winner in enumerate(winners, start=1):
                print(f"  {position}. {winner.user.name} ({winner.user.department}) "
                      f"at {winner.won_at:%H:%M:%S}")

    def _export_menu(self) -> None:
        answer = self._ask("\nExport winner list to file? (y/n): ").lower()
        if answer != "y":
            print("Export skipped.")
            return
        success, message = self.result_manager.export_to_csv(
            self.prize_manager.get_prizes()
        )
        print(message)


def main() -> int:
    reader = InputReader()
    app = LotteryApp(reader)
    try:
        app.run()
    except EOFError:
        print("\nInput closed. Exiting.")
        return 0
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting.")
        return 130
    return 0
