"""Command-line interaction for the lottery process."""

from __future__ import annotations

import queue
import sys
import threading
import time

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LOTTERY_PERSONS, LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner


def ordinal(number: int) -> str:
    """Return the English ordinal form of a positive integer."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class InputReader:
    """Reads stdin on a background thread so commands can be polled during a draw."""

    def __init__(self, stream=None) -> None:
        self._stream = stream or sys.stdin
        self._queue: queue.Queue = queue.Queue()
        thread = threading.Thread(target=self._pump, daemon=True)
        thread.start()

    def _pump(self) -> None:
        try:
            for line in self._stream:
                self._queue.put(line.rstrip("\r\n"))
        except (OSError, ValueError):
            pass
        self._queue.put(None)

    def readline(self, prompt: str = "") -> str:
        """Blocking read of one line."""
        if prompt:
            print(prompt, end="", flush=True)
        item = self._queue.get()
        if item is None:
            self._queue.put(None)
            raise EOFError
        return item.strip()

    def poll(self) -> str | None:
        """Non-blocking read. Returns None if no line is available."""
        try:
            item = self._queue.get_nowait()
        except queue.Empty:
            return None
        if item is None:
            self._queue.put(None)
            raise EOFError
        return item.strip()


class LotteryApp:
    """Drives the full lottery workflow in the terminal."""

    def __init__(self, reader: InputReader, draw_delay: float = 0.5) -> None:
        self.reader = reader
        self.draw_delay = draw_delay
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ----- top level -------------------------------------------------------

    def run(self) -> None:
        print("=== Company Team Building Smart Lottery System ===")
        if not self._load_participants():
            print("No participant list loaded. Exiting.")
            return
        self._show_groups()
        self._configure_prizes()
        if not self.prize_manager.get_prizes():
            print("No prizes configured. Exiting.")
            return
        self.lottery = LotteryManager(self.users)
        self._run_lottery()
        self._show_summary()
        self._export_prompt()
        print("Thank you for joining the lottery!")

    # ----- list management -------------------------------------------------

    def _load_participants(self) -> bool:
        while True:
            print("\nParticipant list:")
            print("  1. Load built-in team building list")
            print("  2. Upload custom txt list (format: Name,Department Group)")
            print("  0. Exit")
            choice = self.reader.readline("> ")
            if choice == "0":
                return False
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = self.reader.readline("Enter txt file path: ")
                users, errors = self.list_manager.load_custom_list(path)
            else:
                print("Invalid option.")
                continue

            for error in errors:
                print(error)
            valid, duplicates = self.list_manager.validate_users(users)
            for dup in duplicates:
                print(f"Duplicate Name: '{dup.name}' ({dup.department}) appears more than once.")

            if errors or duplicates:
                print(f"Found {len(errors)} format error(s) and {len(duplicates)} duplicate(s).")
                answer = self.reader.readline(
                    "Type 'remove' to delete invalid data and continue, or 'terminate' to cancel upload: "
                )
                if answer.lower() == "terminate":
                    print("Upload terminated.")
                    continue
                if answer.lower() != "remove":
                    print("Unrecognized answer. Upload cancelled.")
                    continue

            if not valid:
                print("No valid participants available. Please load another list.")
                continue
            self.users = valid
            print(f"Loaded {len(self.users)} valid participants.")
            return True

    def _show_groups(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        print("\nValid department groups:")
        for department, count in info.items():
            print(f"  - {department}: {count} people")
        print(f"Total participants: {len(self.users)}")

    # ----- prize configuration ---------------------------------------------

    def _configure_prizes(self) -> None:
        while True:
            print("\nPrize configuration:")
            print("  1. Load preset prize library")
            print("  2. Add custom prize")
            print("  3. Show prizes")
            print("  4. Reorder prizes")
            print("  5. Finish configuration")
            choice = self.reader.readline("> ")
            if choice == "1":
                for error in self.prize_manager.load_default_prizes():
                    print(error)
                self._show_prizes()
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._show_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                if self.prize_manager.get_prizes():
                    return
                print("Please add at least one prize before starting.")
            else:
                print("Invalid option.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Current prize sequence:")
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Avoid groups: {groups} | Lottery person: {drawer}"
            )

    def _add_custom_prize(self) -> None:
        name = self.reader.readline("Prize name: ")
        quantity_text = self.reader.readline("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        known_groups = self.list_manager.get_group_info(self.users)
        print("Available department groups: " + ", ".join(known_groups))
        groups_text = self.reader.readline("Avoidance groups (comma-separated, blank for none): ")
        avoid = [g.strip() for g in groups_text.split(",") if g.strip()]
        for group in avoid:
            if group not in known_groups:
                print(f"Warning: group '{group}' does not match any participant group.")
        print("Lottery persons: " + ", ".join(LOTTERY_PERSONS))
        drawer = self.reader.readline("Associated lottery person (blank for none): ")
        if drawer and drawer not in LOTTERY_PERSONS:
            print("Unknown lottery person. Prize not added.")
            return
        try:
            self.prize_manager.add_prize(name, quantity, avoid, drawer or None)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print("Prize added.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes to reorder.")
            return
        self._show_prizes()
        text = self.reader.readline(
            f"Enter new order as serial numbers separated by spaces (1-{len(prizes)}): "
        )
        try:
            order = [int(token) for token in text.split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
            self._show_prizes()
        else:
            print("Invalid order. Each serial number must appear exactly once.")

    # ----- lottery process -------------------------------------------------

    def _run_lottery(self) -> None:
        assert self.lottery is not None
        prizes = self.prize_manager.get_prizes()
        print("\nLottery begins! Commands during drawing: pause / continue / terminate")
        for round_number, prize in enumerate(prizes, start=1):
            print(f"\n--- Round {round_number}: {prize.name} ---")
            print(f"Quantity: {prize.quantity}")
            print(f"Rules: {self.lottery.describe_rules(prize)}")
            self.reader.readline("Press Enter to start this round...")
            round_winners = self._run_round(prize)
            print(f"Round {round_number} results:")
            if not round_winners:
                print("  (no winners)")
            for winner in round_winners:
                print(f"  {winner.winning_order}. {winner.user.name} ({winner.user.department})")

    def _run_round(self, prize) -> list[Winner]:
        assert self.lottery is not None
        round_winners: list[Winner] = []
        for position in range(1, prize.quantity + 1):
            print(f"Currently drawing the {ordinal(position)} winner...", flush=True)
            time.sleep(self.draw_delay)
            if self._check_commands():
                print(f"Round '{prize.name}' terminated. Skipping remaining draws.")
                break
            user = self.lottery.draw_winner(prize)
            if user is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")
        return round_winners

    def _check_commands(self) -> bool:
        """Process pending commands. Returns True if the current round must terminate."""
        command = self.reader.poll()
        while command is not None:
            lowered = command.lower()
            if lowered == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    answer = self.reader.readline().lower()
                    if answer == "continue":
                        print("Lottery resumed.")
                        break
                    if answer == "terminate":
                        return True
                    if answer:
                        print("While paused, type 'continue' or 'terminate'.")
            elif lowered == "terminate":
                return True
            elif lowered == "continue":
                print("Lottery is not paused.")
            elif lowered:
                print(f"Unknown command: '{command}'. Use pause / continue / terminate.")
            command = self.reader.poll()
        return False

    # ----- results ---------------------------------------------------------

    def _show_summary(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n=== Complete Winner List ===")
        for prize in prizes:
            print(f"{prize.name}:")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  {winner.winning_order}. {winner.user.name} "
                    f"({winner.user.department}) - {winner.prize_name}"
                )

    def _export_prompt(self) -> None:
        answer = self.reader.readline("\nExport winner list to file? (y/n): ")
        if answer.lower() not in ("y", "yes"):
            return
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)
        if not success:
            print("Export did not complete.")


def main() -> None:
    reader = InputReader()
    app = LotteryApp(reader)
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nInput closed. Exiting.")


if __name__ == "__main__":
    main()
