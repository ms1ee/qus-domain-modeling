"""Command-line interface: menus, list/prize configuration and lottery control."""

import queue
import sys
import threading
import time

from lottery_system.common import (
    FALLBACK_TARGET_DRAWER,
    RELAXED_DRAWER,
    normalize,
    ordinal,
)
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

MENU_TEXT = """
========== Team Building Smart Lottery ==========
1. Load default team building list
2. Upload custom txt list
3. View department groups
4. Prize configuration
5. Reorder prize sequence
6. Start lottery
7. Export winner list (txt / CSV)
0. Exit
"""


def _split_csv(text):
    """Split comma-separated text into a list of non-empty stripped items."""
    return [part.strip() for part in (text or "").split(",") if part.strip()]


def describe_rules(prize):
    """Build a human-readable rule description for a prize round."""
    parts = []
    drawer = (prize.associated_drawer or "").strip()
    if drawer:
        parts.append(f"Lottery person: {drawer}")
    else:
        parts.append("Lottery person: none")

    if normalize(drawer) == normalize(RELAXED_DRAWER):
        parts.append("relaxed filtering (avoidance groups ignored)")
    elif prize.avoid_groups:
        parts.append("Avoid groups: " + ", ".join(prize.avoid_groups))
    else:
        parts.append("No avoidance groups")

    parts.append("previous winners excluded")
    if normalize(drawer) == normalize(FALLBACK_TARGET_DRAWER):
        parts.append("Cheng Ru Group protection applies if triggered")
    return "; ".join(parts)


class LotteryApp:
    """Interactive application controller."""

    def __init__(self, draw_delay=0.5):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users = []
        self.lottery_done = False
        self.draw_delay = draw_delay
        self._lines = queue.Queue()

    # ------------------------------------------------------------------ input
    def _start_reader(self):
        """Start a background thread that feeds stdin lines into a queue."""
        thread = threading.Thread(target=self._read_input, daemon=True)
        thread.start()

    def _read_input(self):
        try:
            for line in sys.stdin:
                self._lines.put(line.rstrip("\r\n"))
        except (OSError, ValueError):
            pass
        self._lines.put(None)

    def _ask(self, prompt):
        """Blocking prompt for a line of input."""
        print(prompt, end="", flush=True)
        item = self._lines.get()
        if item is None:
            self._lines.put(None)
            raise EOFError
        return item.strip()

    def _next_command(self, block):
        """Fetch the next lottery control command (pause/continue/terminate).

        Returns the lowercase command, or None if no command is available
        (or input has been closed).
        """
        while True:
            try:
                item = self._lines.get(block=block)
            except queue.Empty:
                return None
            if item is None:
                self._lines.put(None)
                return None
            if item.strip():
                return item.strip().lower()
            if not block:
                continue

    # ------------------------------------------------------------------- main
    def run(self):
        self._start_reader()
        print(MENU_TEXT)
        while True:
            print(MENU_TEXT)
            choice = self._ask("Select an option: ")
            if choice == "1":
                self.load_default_users()
            elif choice == "2":
                self.upload_custom_users()
            elif choice == "3":
                self.show_groups()
            elif choice == "4":
                self.prize_menu()
            elif choice == "5":
                self.reorder_prizes_interactive()
            elif choice == "6":
                self.start_lottery()
            elif choice == "7":
                self.export_results()
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------ list module
    def load_default_users(self):
        users, errors = self.list_manager.load_default_list()
        self._accept_users(users, errors)

    def upload_custom_users(self):
        path = self._ask("Enter the path of the txt list: ")
        users, errors = self.list_manager.load_custom_list(path)
        if not users and errors:
            print("Upload failed:")
            for error in errors:
                print(f"  {error}")
            return
        self._accept_users(users, errors)

    def _accept_users(self, users, errors):
        """Run list verification and store the accepted participants."""
        if errors:
            print("Format errors detected:")
            for error in errors:
                print(f"  {error}")
            choice = self._ask(
                "Enter 'r' to remove invalid entries and continue, or 't' to terminate upload: "
            ).lower()
            if choice != "r":
                print("Upload terminated. No changes made.")
                return

        valid_users, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names detected:")
            for user in duplicates:
                print(f"  {user.name} ({user.department})")
            choice = self._ask(
                "Enter 'r' to remove duplicates (keep first occurrence), or 't' to terminate upload: "
            ).lower()
            if choice != "r":
                print("Upload terminated. No changes made.")
                return

        if not valid_users:
            print("No valid participants to load.")
            return
        self.users = valid_users
        print(f"Loaded {len(self.users)} participant(s).")
        self.show_groups()

    def show_groups(self):
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for group, count in info.items():
            print(f"  {group}: {count} person(s)")
        print(f"Total: {len(self.users)} person(s)")

    def _group_names(self):
        return list(self.list_manager.get_group_info(self.users).keys())

    # ---------------------------------------------------------- prize module
    def prize_menu(self):
        while True:
            print("\n--- Prize Configuration ---")
            print("1. Load default prize library")
            print("2. Add custom prize")
            print("3. Set avoidance groups for a prize")
            print("4. Show prize list")
            print("0. Back")
            choice = self._ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"  {error}")
                if not errors:
                    print("Default prizes loaded.")
            elif choice == "2":
                self._add_prize_interactive()
            elif choice == "3":
                self._set_avoid_interactive()
            elif choice == "4":
                self._show_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _show_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Prize sequence:")
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "None"
            avoid = ", ".join(prize.avoid_groups) or "None"
            print(f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                  f"Lottery person: {drawer} | Avoid groups: {avoid}")

    def _add_prize_interactive(self):
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        if self.users:
            print("Available groups: " + ", ".join(self._group_names()))
        groups = _split_csv(self._ask("Avoidance groups (comma-separated, empty for none): "))
        drawer = self._ask("Associated lottery person (empty for none): ")
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer or None)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize added: {prize.name}")

    def _set_avoid_interactive(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask("Enter the prize serial number: ")
        try:
            index = int(text)
        except ValueError:
            print("Invalid serial number.")
            return
        if not 1 <= index <= len(prizes):
            print("Serial number out of range.")
            return
        if self.users:
            print("Available groups: " + ", ".join(self._group_names()))
        groups = _split_csv(self._ask("Avoidance groups (comma-separated, empty to clear): "))
        if self.prize_manager.set_avoid_groups(prizes[index - 1].name, groups):
            print("Avoidance groups updated.")
        else:
            print("Prize not found.")

    def reorder_prizes_interactive(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(part) for part in text.split()]
        except ValueError:
            print("Invalid input: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
            self._show_prizes()
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # ------------------------------------------------------- lottery control
    def start_lottery(self):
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
        confirm = self._ask("Start the lottery now? (y/n): ").lower()
        if confirm not in ("y", "yes"):
            print("Lottery cancelled.")
            return

        print("\nCommands during the lottery: 'pause', 'continue', 'terminate' (ends current round).")
        lottery = LotteryManager(self.users)
        for number, prize in enumerate(prizes, start=1):
            self._run_round(lottery, prize, number, len(prizes))
        self.lottery_done = True
        self._print_final_summary(prizes)

    def _run_round(self, lottery, prize, number, total):
        print(f"\n=== Round {number}/{total}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {describe_rules(prize)}")

        drawn = []
        paused = False
        terminated = False
        while len(drawn) < prize.quantity and not terminated:
            if paused:
                print("[PAUSED] Type 'continue' to resume or 'terminate' to end this round.")
                command = self._next_command(block=True)
                if command is None:
                    paused = False
                elif command == "continue":
                    paused = False
                    print("Lottery resumed.")
                elif command == "terminate":
                    terminated = True
                    print("Current round terminated.")
                elif command == "pause":
                    print("Lottery is already paused.")
                else:
                    print(f"Unknown command '{command}' while paused.")
                continue

            command = self._next_command(block=False)
            if command is not None:
                if command == "pause":
                    paused = True
                    print("[PAUSED] Lottery paused.")
                elif command == "terminate":
                    terminated = True
                    print("Current round terminated.")
                elif command == "continue":
                    print("Lottery is not paused.")
                else:
                    print(f"Unknown command '{command}'.")
                continue

            print(f"Currently drawing the {ordinal(len(drawn) + 1)} winner...")
            winner = lottery.draw_one(prize)
            if winner is None:
                print("No eligible candidates remain for this prize; round ends.")
                break
            self.result_manager.add_winner(winner, prize)
            drawn.append(winner)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}")
            time.sleep(self.draw_delay)

        print(f"Round finished: {len(drawn)}/{prize.quantity} winner(s) drawn.")
        for index, winner in enumerate(drawn, start=1):
            print(f"  {index}. {winner.name} ({winner.department})")

    def _print_final_summary(self, prizes):
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n=== Final Winner List (by prize level) ===")
        for prize_name, winners in grouped.items():
            print(f"\n{prize_name}:")
            if not winners:
                print("  (no winners)")
            for index, winner in enumerate(winners, start=1):
                print(f"  {index}. {winner.user.name} ({winner.user.department}) - {prize_name}")

    # ----------------------------------------------------------- export
    def export_results(self):
        prizes = self.prize_manager.get_prizes()
        success, message = self.result_manager.export_to_csv(prizes)
        print(message)


def main():
    """Run the interactive lottery program."""
    app = LotteryApp()
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nInput closed. Exiting.")
