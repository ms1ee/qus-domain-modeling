"""Command-line interaction for the lottery system."""

from __future__ import annotations

import queue
import sys
import threading
import time

from lottery_system.config import DRAW_DELAY_SECONDS, POLL_INTERVAL_SECONDS
from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


class InputReader:
    """Reads stdin in a background thread so commands can be polled during the lottery."""

    _EOF = object()

    def __init__(self, stream=None) -> None:
        self._stream = stream or sys.stdin
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._pump, name="stdin-reader", daemon=True)
        self._thread.start()

    def _pump(self) -> None:
        try:
            for line in iter(self._stream.readline, ""):
                self._queue.put(line.rstrip("\r\n"))
        except (OSError, ValueError):
            pass
        finally:
            self._queue.put(self._EOF)

    def poll(self) -> str | None:
        """Non-blocking read of a pending line. Returns None if nothing is available."""
        try:
            item = self._queue.get_nowait()
        except queue.Empty:
            return None
        if item is self._EOF:
            self._queue.put(self._EOF)
            return None
        return item

    def read(self, prompt: str) -> str:
        """Blocking read after printing the prompt. Raises EOFError when input is closed."""
        print(prompt, end="", flush=True)
        item = self._queue.get()
        if item is self._EOF:
            self._queue.put(self._EOF)
            raise EOFError
        return item


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryCLI:
    """Interactive command-line application."""

    def __init__(self, reader: InputReader | None = None) -> None:
        self.reader = reader or InputReader()
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.result_manager = ResultManager()

    # ------------------------------------------------------------------ main loop
    def run(self) -> int:
        self._print_banner()
        try:
            while True:
                self._print_main_menu()
                choice = self._ask("Select an option: ").strip()
                if choice == "1":
                    self._list_menu()
                elif choice == "2":
                    self._show_groups()
                elif choice == "3":
                    self._prize_menu()
                elif choice == "4":
                    self._start_lottery()
                elif choice == "0":
                    print("Goodbye!")
                    return 0
                else:
                    print("Invalid option, please try again.")
        except EOFError:
            print("\nInput closed. Exiting.")
            return 0
        except KeyboardInterrupt:
            print("\nInterrupted. Exiting.")
            return 130

    def _ask(self, prompt: str) -> str:
        return self.reader.read(prompt)

    @staticmethod
    def _print_banner() -> None:
        print("=" * 60)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 60)

    @staticmethod
    def _print_main_menu() -> None:
        print("\n--- Main Menu ---")
        print("1. Load participant list")
        print("2. Show department groups")
        print("3. Prize configuration")
        print("4. Start lottery")
        print("0. Exit")

    # ------------------------------------------------------------ list management
    def _list_menu(self) -> None:
        print("\nList source:")
        print("  1) Built-in default list")
        print("  2) Custom txt list (format per line: Name,Department)")
        print("  0) Back")
        choice = self._ask("Select: ").strip()
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter txt file path: ").strip().strip('"')
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        if errors:
            print(f"\n{len(errors)} invalid line(s) found:")
            for error in errors:
                print(f"  - {error}")
            answer = self._ask(
                "Enter 'r' to remove invalid data and continue, 't' to terminate upload: "
            ).strip().lower()
            if answer != "r":
                print("Upload terminated.")
                return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"\n{len(duplicates)} duplicate name(s) found:")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")
            answer = self._ask(
                "Enter 'r' to keep first occurrences and remove duplicates, "
                "'t' to terminate upload: "
            ).strip().lower()
            if answer != "r":
                print("Upload terminated.")
                return
        users = valid

        if not users:
            print("No valid participants loaded.")
            return

        self.users = users
        print(f"\nLoaded {len(self.users)} participant(s).")
        self._show_groups()

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        groups = self.list_manager.get_group_info(self.users)
        print("\nCurrent department groups:")
        for index, (group, count) in enumerate(groups.items(), start=1):
            print(f"  {index}. {group}: {count} people")

    # --------------------------------------------------------- prize configuration
    def _prize_menu(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            print("1. Load preset prizes")
            print("2. Add custom prize")
            print("3. Set avoidance groups for a prize")
            print("4. Reorder prizes (lottery sequence)")
            print("5. Show prizes")
            print("0. Back")
            choice = self._ask("Select: ").strip()
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(f"  - {error}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._set_avoid_groups()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                self._show_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize sequence:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"avoid groups: {avoid} | lottery person: {drawer}"
            )

    def _select_groups(self) -> list[str] | None:
        """Ask the user to pick avoidance groups. Returns None on invalid input."""
        groups = list(self.list_manager.get_group_info(self.users).keys())
        if not groups:
            return []
        print("Available groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        text = self._ask("Enter group numbers separated by commas (blank for none): ").strip()
        if not text:
            return []
        selected: list[str] = []
        for part in text.replace(" ", "").split(","):
            if not part.isdigit() or not 1 <= int(part) <= len(groups):
                print(f"Invalid group number: '{part}'")
                return None
            group = groups[int(part) - 1]
            if group not in selected:
                selected.append(group)
        return selected

    def _add_custom_prize(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        name = self._ask("Prize name: ").strip()
        quantity_text = self._ask("Quantity: ").strip()
        if not quantity_text.isdigit() or int(quantity_text) <= 0:
            print("Quantity must be a positive integer.")
            return
        groups = self._select_groups()
        if groups is None:
            return
        drawer_text = self._ask("Associated lottery person (blank for none): ").strip()
        drawer: str | None = None
        if drawer_text:
            if not any(user.name == drawer_text for user in self.users):
                print(f"Lottery person '{drawer_text}' is not in the participant list.")
                return
            drawer = drawer_text
        try:
            prize = self.prize_manager.add_prize(name, int(quantity_text), groups, drawer)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print(f"Prize added: {prize.name} (quantity {prize.quantity}).")

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        if not self.users:
            print("Please load a participant list first.")
            return
        self._show_prizes()
        text = self._ask("Enter prize number: ").strip()
        if not text.isdigit() or not 1 <= int(text) <= len(prizes):
            print("Invalid prize number.")
            return
        groups = self._select_groups()
        if groups is None:
            return
        self.prize_manager.set_avoid_groups(int(text) - 1, groups)
        print("Avoidance groups updated.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask(
            f"Enter new order as serial numbers separated by spaces (1-{len(prizes)}): "
        ).strip()
        try:
            order = [int(part) for part in text.split()]
        except ValueError:
            print("Invalid input: please enter numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._show_prizes()
        else:
            print("Invalid order: every prize number must appear exactly once.")

    # ------------------------------------------------------------ lottery process
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Please configure prizes first.")
            return

        self.result_manager = ResultManager()
        lottery = LotteryManager(self.users)
        print("\n" + "=" * 60)
        print(f"Lottery starts! Total rounds: {len(prizes)}")
        print("Commands during the lottery: pause / continue / terminate")
        print("=" * 60)

        for index, prize in enumerate(prizes, start=1):
            self._run_round(lottery, prize, index, len(prizes))

        self._print_final_results(prizes)
        answer = self._ask("\nExport results to a txt (CSV) file? (y/n): ").strip().lower()
        if answer in ("y", "yes"):
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)

    def _run_round(
        self,
        lottery: LotteryManager,
        prize,
        round_index: int,
        total_rounds: int,
    ) -> list[User]:
        print(f"\n=== Round {round_index}/{total_rounds}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {lottery.describe_rules(prize)}")

        winners: list[User] = []
        paused = False
        terminated = False
        position = 1

        while position <= prize.quantity and not terminated:
            # Process all pending commands before the next draw.
            while True:
                command = self.reader.poll()
                if command is None:
                    break
                command = command.strip().lower()
                if command == "pause":
                    if paused:
                        print("Lottery is already paused.")
                    else:
                        paused = True
                        print("[Paused] Type 'continue' to resume or 'terminate' to skip this round.")
                elif command == "continue":
                    if paused:
                        paused = False
                        print("[Resumed] Lottery continues.")
                    else:
                        print("Lottery is not paused.")
                elif command == "terminate":
                    terminated = True
                    print("[Terminated] Current round ended early.")
                    break
                elif command == "":
                    continue
                else:
                    print(f"Unknown command '{command}'. Available: pause, continue, terminate.")

            if terminated:
                break
            if paused:
                time.sleep(POLL_INTERVAL_SECONDS)
                continue

            print(f"Currently drawing the {ordinal(position)} winner...")
            time.sleep(DRAW_DELAY_SECONDS)
            user = lottery.draw(prize)
            if user is None:
                print("No eligible participants remain for this prize. Round ends early.")
                break
            self.result_manager.add_winner(user, prize)
            winners.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
            position += 1

        lottery.complete_prize(prize, winners)

        print(f"\n--- Round {round_index} results ({len(winners)}/{prize.quantity} awarded) ---")
        if winners:
            for order, user in enumerate(winners, start=1):
                print(f"  {order}. {user.name} ({user.department})")
        else:
            print("  (no winners)")
        return winners

    def _print_final_results(self, prizes) -> None:
        print("\n" + "=" * 60)
        print("Final winner list (by prize level, then winning order)")
        print("=" * 60)
        winners_by_prize = self.result_manager.get_winners_by_prize(prizes)
        for prize_name, winners in winners_by_prize.items():
            print(f"\n[{prize_name}]")
            if not winners:
                print("  (no winners)")
                continue
            for winner in winners:
                print(
                    f"  {winner.winning_order}. {winner.user.name} "
                    f"({winner.user.department}) - {prize_name}"
                )


def main() -> int:
    return LotteryCLI().run()
