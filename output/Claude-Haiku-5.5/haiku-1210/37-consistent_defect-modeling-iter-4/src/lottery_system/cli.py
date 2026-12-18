"""Command-line interaction for the lottery system."""
from __future__ import annotations

import queue
import sys
import threading
import time

from lottery_system.models import LOTTERY_PERSONS, Prize, same_text
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

DRAW_DELAY_SECONDS = 0.5


class InputReader:
    """Reads stdin in a background thread so lottery commands can be polled without blocking."""

    def __init__(self, stream=None):
        self._stream = stream if stream is not None else sys.stdin
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._pump, daemon=True)
        self._thread.start()

    def _pump(self) -> None:
        while True:
            try:
                line = self._stream.readline()
            except (OSError, ValueError):
                line = ""
            if not line:
                self._queue.put(None)
                return
            self._queue.put(line.strip())

    def readline(self, prompt: str = "") -> str:
        """Blocking read for menus. Raises EOFError when input is closed."""
        if prompt:
            print(prompt, end="", flush=True)
        item = self._queue.get()
        if item is None:
            self._queue.put(None)
            raise EOFError
        return item

    def poll(self) -> str:
        """Non-blocking read. Returns '' when no command is waiting."""
        try:
            item = self._queue.get_nowait()
        except queue.Empty:
            return ""
        if item is None:
            self._queue.put(None)
            return ""
        return item

    def wait(self) -> str:
        """Blocking read used while paused. Returns 'terminate' on EOF."""
        item = self._queue.get()
        if item is None:
            self._queue.put(None)
            return "terminate"
        return item

    def clear(self) -> None:
        """Discard pending commands."""
        while True:
            try:
                item = self._queue.get_nowait()
            except queue.Empty:
                return
            if item is None:
                self._queue.put(None)
                return


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryApp:
    """Interactive application controller."""

    def __init__(self, reader: InputReader | None = None):
        self.reader = reader or InputReader()
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users = []
        self.lottery_done = False

    # ----- input helpers -------------------------------------------------
    def _ask(self, prompt: str) -> str:
        return self.reader.readline(prompt).strip()

    def _group_names(self) -> list[str]:
        names: list[str] = []
        seen: set[str] = set()
        for user in self.users:
            key = same_text(user.department)
            if key not in seen:
                seen.add(key)
                names.append(user.department)
        return names

    # ----- main loop -----------------------------------------------------
    def run(self) -> None:
        print("=" * 60)
        print("Company Team Building - Smart Lottery System")
        print("=" * 60)
        try:
            while True:
                self._print_main_menu()
                choice = self._ask("Select an option: ")
                if choice == "1":
                    self.load_participants()
                elif choice == "2":
                    self.show_groups()
                elif choice == "3":
                    self.prize_menu()
                elif choice == "4":
                    self.run_lottery()
                elif choice == "5":
                    self.export_results()
                elif choice == "0":
                    print("Goodbye!")
                    return
                else:
                    print("Invalid option, please try again.")
        except EOFError:
            print("\nInput closed. Exiting.")

    def _print_main_menu(self) -> None:
        print("\n--- Main Menu ---")
        print("1. Load participant list")
        print("2. View department groups")
        print("3. Prize configuration")
        print("4. Start lottery")
        print("5. Export winner list")
        print("0. Exit")

    # ----- participants --------------------------------------------------
    def load_participants(self) -> None:
        print("1. Built-in team building list")
        print("2. Upload custom txt list (format: Name,Department Group)")
        choice = self._ask("Select list source: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Invalid choice.")
            return

        if errors:
            print(f"Found {len(errors)} problem(s) in the list:")
            for error in errors:
                print(f"  - {error}")
            while True:
                action = self._ask("[R] Remove invalid entries and continue / [T] Terminate upload: ").lower()
                if action == "r":
                    break
                if action == "t":
                    print("Upload terminated. Previous list kept.")
                    return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"Found {len(duplicates)} duplicate name(s):")
            for user in duplicates:
                print(f"  - {user.name} ({user.department}) is a duplicate")
            while True:
                action = self._ask("[R] Remove duplicates and continue / [T] Terminate upload: ").lower()
                if action == "r":
                    break
                if action == "t":
                    print("Upload terminated. Previous list kept.")
                    return
            users = valid

        if not users:
            print("No valid participants loaded.")
            return

        self.users = users
        print(f"Loaded {len(self.users)} participant(s).")
        self.show_groups()

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for index, (group, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {group}: {count} member(s)")
        print(f"Total: {len(self.users)} participant(s)")

    # ----- prizes --------------------------------------------------------
    def _print_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("(no prizes configured)")
            return
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "-"
            avoid = ", ".join(prize.avoid_groups) or "-"
            print(f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                  f"lottery person: {drawer} | avoid groups: {avoid}")

    def _ask_groups(self) -> list[str]:
        known = self._group_names()
        if known:
            print("Available groups: " + ", ".join(known))
        raw = self._ask("Avoidance group(s), comma-separated (blank for none): ")
        groups: list[str] = []
        for item in raw.split(","):
            item = item.strip()
            if not item:
                continue
            if known:
                match = next((g for g in known if same_text(g) == same_text(item)), None)
                if match is None:
                    print(f"  Unknown group '{item}', ignored.")
                    continue
                groups.append(match)
            else:
                groups.append(item)
        return groups

    def _choose_drawer(self) -> str | None:
        print("Associated lottery person:")
        print("  0. None")
        for index, person in enumerate(LOTTERY_PERSONS, start=1):
            print(f"  {index}. {person}")
        raw = self._ask("Select number: ")
        try:
            number = int(raw)
        except ValueError:
            print("Invalid selection, no lottery person set.")
            return None
        if 1 <= number <= len(LOTTERY_PERSONS):
            return LOTTERY_PERSONS[number - 1]
        return None

    def prize_menu(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            self._print_prizes()
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. Set avoidance groups for a prize")
            print("4. Set associated lottery person for a prize")
            print("5. Reorder lottery rounds")
            print("0. Back")
            choice = self._ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(f"  - {error}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                name = self._ask("Prize name: ")
                raw_qty = self._ask("Quantity: ")
                try:
                    quantity = int(raw_qty)
                except ValueError:
                    print("Quantity must be an integer.")
                    continue
                groups = self._ask_groups()
                drawer = self._choose_drawer()
                try:
                    prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
                    print(f"Prize added: {prize.name}")
                except ValueError as exc:
                    print(f"Cannot add prize: {exc}")
            elif choice == "3":
                index = self._ask_index("Prize number: ")
                if index is None:
                    continue
                groups = self._ask_groups()
                if self.prize_manager.set_avoid_groups(index, groups):
                    print("Avoidance groups updated.")
                else:
                    print("Invalid prize number.")
            elif choice == "4":
                index = self._ask_index("Prize number: ")
                if index is None:
                    continue
                drawer = self._choose_drawer()
                if self.prize_manager.set_associated_drawer(index, drawer):
                    print("Lottery person updated.")
                else:
                    print("Invalid prize number.")
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _ask_index(self, prompt: str):
        raw = self._ask(prompt)
        try:
            return int(raw)
        except ValueError:
            print("Invalid number.")
            return None

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes to reorder.")
            return
        raw = self._ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(x) for x in raw.split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery order updated.")
            self._print_prizes()
        else:
            print("Invalid order: must contain every serial number exactly once.")

    # ----- lottery -------------------------------------------------------
    def run_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return
        if self.lottery_done:
            print("The lottery has already been completed in this session.")
            return

        lottery = LotteryManager(self.users)
        self.reader.clear()
        print("\nLottery started. Commands: 'pause', 'continue', 'terminate'.")
        for sequence, prize in enumerate(prizes, start=1):
            self._run_round(lottery, prize, sequence)
            lottery.finish_round(prize)
        self.lottery_done = True

        print("\n" + "=" * 60)
        print("Final winner list")
        print("=" * 60)
        for prize_name, winners in self.result_manager.get_winners_by_prize(prizes).items():
            print(f"\n{prize_name}:")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  {winner.winning_order}. {winner.user.name} ({winner.user.department})")

    def _run_round(self, lottery: LotteryManager, prize: Prize, sequence: int) -> None:
        print(f"\n=== Round {sequence}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {LotteryManager.describe_rule(prize)}")

        round_winners = []
        drawn = 0
        while drawn < prize.quantity:
            command = self._check_command()
            if command == "terminate":
                print("Round terminated. Skipping to the next round.")
                break
            print(f"Currently drawing the {ordinal(drawn + 1)} winner...")
            time.sleep(DRAW_DELAY_SECONDS)
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize.")
                break
            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            drawn += 1
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        print(f"Round {sequence} results ({len(round_winners)} winner(s)):")
        for winner in round_winners:
            print(f"  {winner.winning_order}. {winner.user.name} ({winner.user.department})")

    def _check_command(self) -> str:
        """Process pending lottery commands. Returns 'terminate' or ''."""
        command = self.reader.poll()
        if not command:
            return ""
        command = command.lower()
        if command == "pause":
            print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
            while True:
                command = self.reader.wait().lower()
                if command == "continue":
                    print("Lottery resumed.")
                    return ""
                if command == "terminate":
                    return "terminate"
                if command == "pause":
                    print("Already paused.")
                else:
                    print("Paused: type 'continue' or 'terminate'.")
        if command == "terminate":
            return "terminate"
        if command == "continue":
            print("Lottery is not paused.")
            return ""
        print(f"Unknown command '{command}'. Available: pause, continue, terminate.")
        return ""

    # ----- export --------------------------------------------------------
    def export_results(self) -> None:
        if not self.lottery_done:
            print("No results yet. Run the lottery first.")
            return
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> None:
    try:
        LotteryApp().run()
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting.")
