"""Command-line interface for the lottery system."""

from __future__ import annotations

import queue
import sys
import threading
import time

from lottery_system.models import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
)
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

DRAW_DELAY_SECONDS = 0.5

MENU = """
========== Team Building Smart Lottery ==========
 1. Load built-in default list
 2. Upload custom txt list
 3. View department groups
 4. Load preset prizes
 5. Add custom prize
 6. Configure avoidance groups for a prize
 7. View prize list
 8. Adjust prize sequence
 9. Start lottery
10. Export results to txt
 0. Exit
=================================================
"""


class ConsoleInput:
    """Reads stdin in a background thread so that control commands can be
    polled while the lottery is running."""

    def __init__(self, stream=None) -> None:
        self._stream = stream or sys.stdin
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._reader, name="console-reader", daemon=True)
        self._thread.start()

    def _reader(self) -> None:
        for line in iter(self._stream.readline, ""):
            self._queue.put(line.strip())
        self._queue.put(None)

    def read_line(self, prompt: str = "") -> str:
        """Blocking read of one line."""
        if prompt:
            print(prompt, end="", flush=True)
        item = self._queue.get()
        if item is None:
            self._queue.put(None)
            raise EOFError
        return item

    def poll(self) -> str | None:
        """Non-blocking read. Returns None if no line is pending."""
        try:
            item = self._queue.get_nowait()
        except queue.Empty:
            return None
        if item is None:
            self._queue.put(None)
            raise EOFError
        return item

    def drain(self) -> None:
        while self.poll() is not None:
            pass


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def split_csv(text: str) -> list[str]:
    normalized = text.replace(";", ",")
    return [part.strip() for part in normalized.split(",") if part.strip()]


def describe_rules(prize: Prize) -> list[str]:
    drawer = prize.associated_drawer
    lines = [f"Lottery person: {drawer or 'Not specified'}"]
    if drawer == LI_BIN:
        lines.append("Only previous winners are excluded; avoidance groups are NOT applied.")
    else:
        lines.append("Previous winners are excluded.")
        if prize.avoid_groups:
            lines.append(
                f"Avoidance groups ({', '.join(prize.avoid_groups)}) remain eligible "
                "but are drawn after other members."
            )
    if drawer == MA_JIAQI:
        lines.append(
            f"Fallback: if the last two draws by {CHEN_QIXIAN} and {JIN_DUO} produced no "
            f"{CHENG_RU_GROUP} winner, only {CHENG_RU_GROUP} members are eligible."
        )
    return lines


class LotterySystemCLI:
    """Interactive menu-driven application."""

    def __init__(self, console: ConsoleInput | None = None) -> None:
        self.console = console or ConsoleInput()
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self._handlers = {
            "1": self._load_default_list,
            "2": self._upload_custom_list,
            "3": self._show_groups,
            "4": self._load_presets,
            "5": self._add_custom_prize,
            "6": self._configure_avoidance,
            "7": self._show_prizes,
            "8": self._adjust_sequence,
            "9": self._start_lottery,
            "10": self._export_results,
        }

    # ----- main loop -------------------------------------------------------

    def run(self) -> None:
        print("Welcome to the Team Building Smart Lottery System.")
        try:
            while True:
                print(MENU)
                choice = self.console.read_line("Select an option: ").strip()
                if choice == "0":
                    print("Goodbye!")
                    return
                handler = self._handlers.get(choice)
                if handler is None:
                    print("Invalid option, please try again.")
                    continue
                handler()
        except EOFError:
            print("\nInput closed. Exiting.")

    # ----- helpers ---------------------------------------------------------

    def _ask_choice(self, prompt: str, options: tuple[str, ...]) -> str:
        while True:
            answer = self.console.read_line(prompt).strip()
            if answer in options:
                return answer
            print(f"Please enter one of: {', '.join(options)}")

    def _ask_yes_no(self, prompt: str) -> bool:
        while True:
            answer = self.console.read_line(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please answer y or n.")

    def _print_groups(self) -> None:
        if not self.users:
            print("No participants loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for department, count in info.items():
            print(f"  - {department}: {count} member(s)")
        print(f"Total participants: {len(self.users)}")

    # ----- list management -------------------------------------------------

    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._accept_loaded_users(users, errors, "built-in list")

    def _upload_custom_list(self) -> None:
        path = self.console.read_line("Enter the path of the txt file: ").strip().strip('"')
        if not path:
            print("No path entered.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        self._accept_loaded_users(users, errors, path)

    def _accept_loaded_users(self, users: list[User], errors: list[str], source: str) -> None:
        if errors:
            print(f"Found {len(errors)} invalid line(s):")
            for error in errors:
                print(f"  - {error}")
            choice = self._ask_choice(
                "  [1] Remove invalid data and continue\n  [2] Terminate upload\nChoose: ",
                ("1", "2"),
            )
            if choice == "2":
                print("Upload terminated. Current participant list unchanged.")
                return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"Found {len(duplicates)} duplicate name(s):")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")
            choice = self._ask_choice(
                "  [1] Remove duplicates (keep first occurrence) and continue\n"
                "  [2] Terminate upload\nChoose: ",
                ("1", "2"),
            )
            if choice == "2":
                print("Upload terminated. Current participant list unchanged.")
                return

        if not valid:
            print("No valid participants found. Nothing loaded.")
            return

        self.users = valid
        print(f"Loaded {len(valid)} participant(s) from {source}.")
        self._print_groups()

    def _show_groups(self) -> None:
        self._print_groups()

    # ----- prize management ------------------------------------------------

    def _load_presets(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        for error in errors:
            print(error)
        if not errors:
            print("Preset prizes loaded.")

    def _warn_unknown_groups(self, groups: list[str]) -> None:
        if not self.users or not groups:
            return
        known = set(self.list_manager.get_group_info(self.users))
        for group in groups:
            if group not in known:
                print(f"Warning: department group '{group}' does not exist in the current list.")

    def _add_custom_prize(self) -> None:
        name = self.console.read_line("Prize name: ").strip()
        quantity_text = self.console.read_line("Quantity: ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        groups = split_csv(
            self.console.read_line("Avoidance groups (comma separated, empty for none): ")
        )
        self._warn_unknown_groups(groups)
        drawer = self.console.read_line(
            "Associated lottery person (empty for none): "
        ).strip() or None
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize added: {prize.name} (quantity {prize.quantity}).")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Prize sequence:")
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "-"
            groups = ", ".join(prize.avoid_groups) or "-"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {groups}"
            )

    def _configure_avoidance(self) -> None:
        self._show_prizes()
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            return
        position_text = self.console.read_line("Enter prize serial number: ").strip()
        try:
            position = int(position_text)
        except ValueError:
            print("Invalid serial number.")
            return
        groups = split_csv(
            self.console.read_line("Avoidance groups (comma separated, empty to clear): ")
        )
        self._warn_unknown_groups(groups)
        if self.prize_manager.set_avoid_groups(position, groups):
            print("Avoidance groups updated.")
        else:
            print("Invalid serial number.")

    def _adjust_sequence(self) -> None:
        self._show_prizes()
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            return
        text = self.console.read_line(
            "Enter new order as serial numbers separated by spaces (e.g. 3 1 2): "
        )
        try:
            order = [int(token) for token in text.split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # ----- lottery process -------------------------------------------------

    def _poll_command(self) -> str | None:
        command = self.console.poll()
        return command.lower() if command is not None else None

    def _handle_control_commands(self) -> bool:
        """Process pending control commands.

        Returns False if the current round must be terminated.
        """
        command = self._poll_command()
        while command is not None:
            if command == "pause":
                print("[PAUSED] Type 'continue' to resume or 'terminate' to skip this round.")
                while True:
                    follow = self.console.read_line("").strip().lower()
                    if follow == "continue":
                        print("[RESUMED] Lottery continues.")
                        break
                    if follow == "terminate":
                        return False
                    if follow:
                        print("While paused, enter 'continue' or 'terminate'.")
            elif command == "terminate":
                return False
            elif command == "continue":
                print("Lottery is already running.")
            elif command:
                print(f"Unknown command '{command}'. Available: pause, continue, terminate.")
            command = self._poll_command()
        return True

    def _run_round(
        self,
        index: int,
        total: int,
        prize: Prize,
        lottery: LotteryManager,
    ) -> list:
        self.console.drain()
        print(f"\n=== Round {index}/{total}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        for line in describe_rules(prize):
            print(f"Rule: {line}")
        print("Commands during draw: pause | continue | terminate")

        round_winners = []
        drawn = 0
        while drawn < prize.quantity:
            if not self._handle_control_commands():
                print("Round terminated by operator. Skipping to the next round.")
                break
            print(f"Currently drawing the {ordinal(drawn + 1)} winner...")
            time.sleep(DRAW_DELAY_SECONDS)
            user = lottery.draw_winner(prize)
            if user is None:
                print("No eligible participants remain for this prize.")
                break
            drawn += 1
            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        print(f"Round finished: {len(round_winners)} winner(s) drawn for {prize.name}.")
        return round_winners

    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        self.result_manager = ResultManager()
        lottery = LotteryManager(self.users)
        print("\nLottery started!")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, len(prizes), prize, lottery)

        print("\nAll rounds completed.")
        self._print_summary(prizes)
        if self._ask_yes_no("Export results to txt now? (y/n): "):
            self._export_results()

    def _print_summary(self, prizes: list[Prize]) -> None:
        ordered = sorted(prizes, key=lambda prize: prize.level, reverse=True)
        grouped = self.result_manager.get_winners_by_prize(ordered)
        print("\n========== Winner Summary ==========")
        for prize in ordered:
            print(f"\n[{prize.name}]")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
                continue
            for position, winner in enumerate(winners, start=1):
                print(
                    f"  {position}. {winner.user.name} ({winner.user.department}) "
                    f"at {winner.winning_time:%H:%M:%S}"
                )
        print("====================================")

    def _export_results(self) -> None:
        if not self.result_manager.winners:
            print("No results to export yet.")
            return
        _, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> None:
    try:
        LotterySystemCLI().run()
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting.")
