"""Command-line interface: list setup, prize configuration and lottery control."""

from __future__ import annotations

import queue
import sys
import threading
import time
from typing import TextIO

from lottery_system.models import LOTTERY_PERSONS, Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager

_EOF = object()


class InputClosedError(Exception):
    """Raised when standard input is exhausted during a required prompt."""


class InputReader:
    """Reads stdin in a background thread so commands can arrive during a draw."""

    def __init__(self, stream: TextIO | None = None) -> None:
        self._stream = stream if stream is not None else sys.stdin
        self._queue: queue.Queue = queue.Queue()
        self._eof = False
        self._thread = threading.Thread(target=self._pump, name="stdin-reader", daemon=True)
        self._thread.start()

    def _pump(self) -> None:
        try:
            for line in self._stream:
                self._queue.put(line.rstrip("\r\n"))
        except (OSError, ValueError):
            pass
        finally:
            self._queue.put(_EOF)

    def get(self, block: bool) -> str | None:
        if self._eof:
            return None
        try:
            item = self._queue.get(block=block)
        except queue.Empty:
            return None
        if item is _EOF:
            self._eof = True
            return None
        return item

    def prompt(self, text: str) -> str:
        print(text, end="", flush=True)
        line = self.get(block=True)
        if line is None:
            raise InputClosedError()
        return line


def _ordinal(n: int) -> str:
    if 11 <= n % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _parse_numbers(raw: str, upper: int) -> list[int] | None:
    """Parse numbers separated by commas/spaces; None if any token is invalid."""
    tokens = [t for t in raw.replace(",", " ").split() if t]
    numbers: list[int] = []
    for token in tokens:
        if not token.isdigit():
            return None
        value = int(token)
        if not 1 <= value <= upper:
            return None
        numbers.append(value)
    return numbers


class LotteryCLI:
    """Interactive controller for the whole lottery session."""

    def __init__(self, reader: InputReader | None = None, draw_delay: float = 0.5) -> None:
        self.reader = reader if reader is not None else InputReader()
        self.draw_delay = draw_delay
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self._paused = False

    # ------------------------------------------------------------------ entry
    def run(self) -> int:
        print("=" * 60)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 60)
        try:
            if self._load_participants():
                self._main_menu()
        except InputClosedError:
            print("\nInput closed. Exiting.")
        except KeyboardInterrupt:
            print("\nInterrupted. Exiting.")
        return 0

    # ------------------------------------------------------- participant list
    def _load_participants(self) -> bool:
        while True:
            print("\n--- Participant List ---")
            print("1. Load built-in default team building list")
            print("2. Upload custom txt list")
            print("0. Exit")
            choice = self.reader.prompt("Select an option: ").strip()
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
                if self._verify_list(users, errors):
                    return True
            elif choice == "2":
                path = self.reader.prompt(
                    "Enter the txt file path (each line: Name,Department Group): "
                ).strip().strip('"')
                if not path:
                    print("No path entered.")
                    continue
                users, errors = self.list_manager.load_custom_list(path)
                if self._verify_list(users, errors):
                    return True
            elif choice == "0":
                return False
            else:
                print("Invalid option.")

    def _verify_list(self, users: list[User], errors: list[str]) -> bool:
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            if not valid:
                print("The list is empty; nothing was loaded.")
                return False
            self.users = valid
            self._print_list_summary()
            return True

        print(f"\nVerification found {len(errors)} format error(s) "
              f"and {len(duplicates)} duplicate(s):")
        for error in errors:
            print("  " + error)
        for dup in duplicates:
            print(f"  Duplicate Name: '{dup.name}' ({dup.department}) - already listed")
        if not valid:
            print("No valid participants remain.")
            return False
        print(f"Valid participants: {len(valid)}")

        while True:
            choice = self.reader.prompt(
                "Type 'remove' to discard invalid/duplicate data and continue, "
                "or 'terminate' to abort the upload: "
            ).strip().lower()
            if choice == "remove":
                self.users = valid
                self._print_list_summary()
                return True
            if choice == "terminate":
                print("Upload terminated.")
                return False
            print("Please type 'remove' or 'terminate'.")

    def _print_list_summary(self) -> None:
        print(f"Loaded {len(self.users)} participant(s). Department groups:")
        for department, count in self.list_manager.get_group_info(self.users).items():
            print(f"  {department}: {count} person(s)")

    # ------------------------------------------------------------- main menu
    def _main_menu(self) -> None:
        while True:
            print("\n--- Main Menu ---")
            print("1. View participant groups")
            print("2. Load default prize library")
            print("3. Add custom prize")
            print("4. View prizes (lottery sequence)")
            print("5. Reorder prizes")
            print("6. Start lottery")
            print("0. Exit")
            choice = self.reader.prompt("Select an option: ").strip()
            if choice == "1":
                self._print_list_summary()
            elif choice == "2":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print("  " + error)
                else:
                    print("Default prize library loaded.")
                self._show_prizes()
            elif choice == "3":
                self._add_custom_prize()
            elif choice == "4":
                self._show_prizes()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "6":
                if self._start_lottery():
                    return
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Prize sequence:")
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) or "None"
            print(f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                  f"Lottery person: {prize.associated_drawer or 'None'} | "
                  f"Avoid groups: {groups}")

    def _add_custom_prize(self) -> None:
        name = self.reader.prompt("Prize name (blank to cancel): ").strip()
        if not name:
            print("Cancelled.")
            return
        quantity = self._ask_positive_int("Quantity (blank to cancel): ")
        if quantity is None:
            print("Cancelled.")
            return
        groups = self._select_avoid_groups()
        drawer = self._select_drawer()
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize added: {prize.name} (quantity {prize.quantity}).")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _ask_positive_int(self, text: str) -> int | None:
        while True:
            raw = self.reader.prompt(text).strip()
            if not raw:
                return None
            if raw.isdigit() and int(raw) >= 1:
                return int(raw)
            print("Please enter a positive integer.")

    def _select_avoid_groups(self) -> list[str]:
        groups = list(self.list_manager.get_group_info(self.users).keys())
        print("Department groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        while True:
            raw = self.reader.prompt(
                "Avoidance groups (numbers separated by commas, blank for none): "
            ).strip()
            if not raw:
                return []
            numbers = _parse_numbers(raw, len(groups))
            if numbers is None:
                print("Invalid group number.")
                continue
            return list(dict.fromkeys(groups[n - 1] for n in numbers))

    def _select_drawer(self) -> str | None:
        print("Associated lottery person:")
        for index, person in enumerate(LOTTERY_PERSONS, start=1):
            print(f"  {index}. {person}")
        print("  0. None")
        while True:
            raw = self.reader.prompt("Select lottery person (blank for none): ").strip()
            if raw in ("", "0"):
                return None
            if raw.isdigit() and 1 <= int(raw) <= len(LOTTERY_PERSONS):
                return LOTTERY_PERSONS[int(raw) - 1]
            print("Invalid choice.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are needed to reorder.")
            return
        self._show_prizes()
        while True:
            raw = self.reader.prompt(
                "Enter new order as serial numbers (e.g. '2 1 3'), blank to cancel: "
            ).strip()
            if not raw:
                print("Cancelled.")
                return
            order = _parse_numbers(raw, len(prizes))
            if order is None:
                print("Invalid serial number.")
                continue
            if self.prize_manager.reorder_prizes(order):
                print("Prize order updated.")
                self._show_prizes()
                return
            print("The order must include every serial number exactly once.")

    # --------------------------------------------------------------- lottery
    def _start_lottery(self) -> bool:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Load the default library or add a custom prize first.")
            return False
        if self.lottery is not None:
            print("A lottery session has already been run.")
            return False
        self.lottery = LotteryManager(self.users)
        self._paused = False
        print(f"\nLottery starts with {len(prizes)} round(s).")
        for number, prize in enumerate(prizes, start=1):
            self._run_round(number, prize)
        self._show_final_results(prizes)
        self._export_prompt(prizes)
        return True

    def _run_round(self, number: int, prize: Prize) -> None:
        lottery = self.lottery
        assert lottery is not None
        print("\n" + "=" * 60)
        print(f"Round {number}: {prize.name}")
        print(f"Prize quantity: {prize.quantity}")
        print(f"Lottery person: {prize.associated_drawer or 'None'}")
        print(f"Rule: {lottery.describe_rule(prize)}")
        print("Commands: pause | continue | terminate")
        print("=" * 60)

        round_winners: list[User] = []
        status = "completed"
        self._paused = False
        for position in range(1, prize.quantity + 1):
            if self._process_commands() == "terminate":
                status = "terminated"
                break
            print(f"Currently drawing the {_ordinal(position)} winner...", flush=True)
            if self.draw_delay > 0:
                time.sleep(self.draw_delay)
            user = lottery.draw(prize)
            if user is None:
                status = "exhausted"
                print("No eligible participants remain for this prize.")
                break
            round_winners.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        if status == "terminated":
            print("Round terminated by operator; remaining winners are skipped.")
        print(f"Round {number} results ({len(round_winners)} winner(s)) in winning order:")
        if not round_winners:
            print("  (no winners)")
        for index, user in enumerate(round_winners, start=1):
            print(f"  {index}. {user.name} ({user.department})")

    def _process_commands(self) -> str:
        """Handle pending operator commands. Returns 'terminate' or 'ok'."""
        while True:
            command = self._poll_command(block=self._paused)
            if command is None:
                if self._paused:
                    # Input closed while paused: resume so the lottery can finish.
                    self._paused = False
                return "ok"
            if command == "pause":
                if not self._paused:
                    self._paused = True
                    print("Lottery paused. Type 'continue' to resume or "
                          "'terminate' to skip the rest of this round.")
            elif command == "continue":
                if self._paused:
                    self._paused = False
                    print("Lottery resumed.")
                else:
                    print("Lottery is already running.")
            elif command == "terminate":
                self._paused = False
                return "terminate"
            else:
                print(f"Unknown command '{command}'. "
                      f"Available commands: pause, continue, terminate.")

    def _poll_command(self, block: bool) -> str | None:
        while True:
            line = self.reader.get(block=block)
            if line is None:
                return None
            command = line.strip().lower()
            if command:
                return command

    def _show_final_results(self, prizes: list[Prize]) -> None:
        assert self.lottery is not None
        rm = self.lottery.result_manager
        ordered = rm.sort_prizes_by_level(prizes)
        grouped = rm.get_winners_by_prize(ordered)
        print("\n" + "=" * 60)
        print("FINAL WINNER LIST (by prize level, then winning order)")
        print("=" * 60)
        for prize in ordered:
            print(f"\n[{prize.name}] (quantity: {prize.quantity})")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  {winner.prize_sequence}. {winner.user.name} "
                      f"({winner.user.department})")

    def _export_prompt(self, prizes: list[Prize]) -> None:
        assert self.lottery is not None
        answer = self.reader.prompt("\nExport the winner list to a txt (CSV) file? [y/N]: ")
        if answer.strip().lower() in ("y", "yes"):
            _, message = self.lottery.result_manager.export_to_csv(prizes)
            print(message)
        print("Thank you for taking part. Good luck!")


def main() -> int:
    return LotteryCLI().run()
