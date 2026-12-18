"""Command-line interface for the lottery system."""

from __future__ import annotations

import queue
import sys
import threading
import time

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager
from lottery_system import data

DRAW_INTERVAL = 0.8  # seconds between draws (also the window for control commands)
TERMINATE = "terminate"
_EOF = object()


class InputReader:
    """Reads stdin in a background thread so commands can be polled during a lottery."""

    def __init__(self, stream=None) -> None:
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
                self._queue.put(_EOF)
                return
            self._queue.put(line.strip())

    def get(self, timeout: float | None = None) -> str | None:
        """Return the next input line. Returns None if the timeout expires."""
        try:
            if timeout is None:
                item = self._queue.get()
            else:
                item = self._queue.get(timeout=timeout)
        except queue.Empty:
            return None
        if item is _EOF:
            self._queue.put(_EOF)
            raise EOFError
        return item

    def ask(self, prompt: str) -> str:
        print(prompt, end="", flush=True)
        line = self.get()
        return line if line is not None else ""


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryApp:
    """Interactive application controller."""

    def __init__(self, reader: InputReader) -> None:
        self.reader = reader
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ----- top level ------------------------------------------------------
    def run(self) -> None:
        self._print_banner()
        if not self.setup_list():
            print("Exiting.")
            return
        if not self.setup_prizes():
            print("Exiting.")
            return
        self.run_lottery()
        self.show_summary()
        self.export_prompt()
        print("Thank you for using the Smart Lottery System.")

    @staticmethod
    def _print_banner() -> None:
        print("=" * 60)
        print("  Company Team Building Event - Smart Lottery System")
        print("=" * 60)

    # ----- list management ------------------------------------------------
    def setup_list(self) -> bool:
        while True:
            print("\n=== List Management ===")
            print("1. Load built-in default team building list")
            print("2. Upload custom txt list (format: Name,Department Group)")
            print("3. View current valid group list")
            print("0. Exit")
            choice = self.reader.ask("Select: ").strip()
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
                if self._accept_list(users, errors):
                    return True
            elif choice == "2":
                path = self.reader.ask("Enter txt file path: ").strip()
                users, errors = self.list_manager.load_custom_list(path)
                if self._accept_list(users, errors):
                    return True
            elif choice == "3":
                if not self.users:
                    print("No list loaded yet.")
                else:
                    self._show_groups(self.users)
            elif choice == "0":
                return False
            else:
                print("Invalid option.")

    def _accept_list(self, users: list[User], errors: list[str]) -> bool:
        if not users and errors:
            print("Upload failed:")
            for err in errors:
                print(f"  - {err}")
            return False

        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self.users = valid
            print(f"Loaded {len(valid)} users.")
            self._show_groups(valid)
            return True

        print("Validation issues found:")
        for err in errors:
            print(f"  - {err}")
        for dup in duplicates:
            print(f"  - Duplicate name: '{dup.name}' ({dup.department})")
        print(f"Valid users: {len(valid)}")
        print("Type 'remove' to remove invalid/duplicate entries and continue, "
              "or 'terminate' to cancel this upload.")
        while True:
            answer = self.reader.ask("> ").strip().lower()
            if answer == "remove":
                removed = len(errors) + len(duplicates)
                if not valid:
                    print("No valid users remain. Upload cancelled.")
                    return False
                self.users = valid
                print(f"Removed {removed} invalid entries. Loaded {len(valid)} users.")
                self._show_groups(valid)
                return True
            if answer == "terminate":
                print("Upload terminated.")
                return False
            print("Please type 'remove' or 'terminate'.")

    def _show_groups(self, users: list[User]) -> None:
        info = self.list_manager.get_group_info(users)
        print("Department groups:")
        for dept, count in info.items():
            print(f"  {dept}: {count} people")

    # ----- prize configuration -------------------------------------------
    def setup_prizes(self) -> bool:
        while True:
            print("\n=== Prize Configuration ===")
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. View prizes")
            print("4. Reorder lottery rounds")
            print("5. Start lottery")
            print("0. Exit")
            choice = self.reader.ask("Select: ").strip()
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for err in errors:
                        print(f"  - {err}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._show_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                if not self.prize_manager.get_prizes():
                    print("No prizes configured yet.")
                    continue
                return True
            elif choice == "0":
                return False
            else:
                print("Invalid option.")

    def _add_custom_prize(self) -> None:
        name = self.reader.ask("Prize name: ").strip()
        qty_text = self.reader.ask("Quantity: ").strip()
        try:
            quantity = int(qty_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        drawer = self.reader.ask("Associated lottery person (blank for none): ").strip() or None
        groups_list = sorted({u.department for u in self.users})
        if groups_list:
            print("Available groups: " + ", ".join(groups_list))
        groups_text = self.reader.ask("Avoidance groups, comma-separated (blank for none): ")
        groups = [g.strip() for g in groups_text.split(",") if g.strip()]
        try:
            prize = self.prize_manager.add_prize(
                name=name,
                quantity=quantity,
                avoid_groups=groups,
                associated_drawer=drawer,
            )
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")
            return
        print(f"Prize added: {prize.name} (quantity {prize.quantity}).")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Lottery sequence:")
        for idx, prize in enumerate(prizes, 1):
            drawer = prize.associated_drawer or "-"
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "-"
            print(f"  {idx}. {prize.name} | Quantity: {prize.quantity} | "
                  f"Lottery person: {drawer} | Avoid groups: {avoid}")

    def _reorder_prizes(self) -> None:
        self._show_prizes()
        if not self.prize_manager.get_prizes():
            return
        raw = self.reader.ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(x) for x in raw.split()]
        except ValueError:
            print("Invalid input: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._show_prizes()
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # ----- lottery process ------------------------------------------------
    def run_lottery(self) -> None:
        prizes = self.prize_manager.get_prizes()
        self.lottery = LotteryManager(self.users, result_manager=self.result_manager)
        total = len(prizes)
        print("\n##### Lottery begins #####")
        print("Control commands: 'pause', 'continue', 'terminate' (ends the current round)")
        for idx, prize in enumerate(prizes, 1):
            self._run_round(prize, idx, total)
        print("\nAll lottery rounds completed.")

    def _describe_rule(self, prize: Prize) -> str:
        assert self.lottery is not None
        parts: list[str] = []
        if prize.associated_drawer:
            parts.append(f"Lottery person: {prize.associated_drawer}")
        parts.append("previous winners excluded")
        if self.lottery.is_li_bin(prize):
            parts.append("avoidance groups not applied (special rule)")
        elif self.lottery.is_fallback_target(prize) and self.lottery.is_fallback_active():
            parts.append("Cheng Ru group protection active: only Cheng Ru group members "
                         "are eligible (avoidance groups overridden)")
        elif prize.avoid_groups:
            parts.append("avoided groups: " + ", ".join(prize.avoid_groups))
        return "; ".join(parts)

    def _run_round(self, prize: Prize, idx: int, total: int) -> None:
        assert self.lottery is not None
        lm = self.lottery
        print(f"\n===== Round {idx}/{total}: {prize.name} =====")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {self._describe_rule(prize)}")

        lm.start_round()
        terminated = False
        for position in range(1, prize.quantity + 1):
            print(f"Currently drawing the {ordinal(position)} winner...")
            if self._wait_for_commands(DRAW_INTERVAL) == TERMINATE:
                terminated = True
                break
            winner = lm.draw_next(prize)
            if winner is None:
                print("No eligible candidates remain for this prize; round ends early.")
                break
            user = winner.user
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        winners = lm.finish_round(prize)
        if terminated:
            print("Round terminated by operator; moving to the next round.")
        print(f"Round finished: {len(winners)}/{prize.quantity} winner(s) drawn.")

    def _wait_for_commands(self, seconds: float) -> str | None:
        """Wait up to `seconds` while processing control commands.

        Returns TERMINATE if the current round should end, otherwise None.
        """
        deadline = time.monotonic() + seconds
        while True:
            remaining = max(0.0, deadline - time.monotonic())
            cmd = self.reader.get(timeout=remaining)
            if cmd is None:
                return None
            if self._handle_command(cmd) == TERMINATE:
                return TERMINATE

    def _handle_command(self, cmd: str) -> str | None:
        command = cmd.strip().lower()
        if not command:
            return None
        if command == "pause":
            print("Lottery PAUSED. Type 'continue' to resume or 'terminate' to end this round.")
            while True:
                nxt = self.reader.get().strip().lower()
                if nxt == "continue":
                    print("Lottery resumed.")
                    return None
                if nxt == "terminate":
                    return TERMINATE
                if nxt == "pause":
                    print("Lottery is already paused.")
                elif nxt:
                    print("While paused, type 'continue' or 'terminate'.")
        if command == "continue":
            print("Lottery is already running.")
            return None
        if command == "terminate":
            print("Terminating current round...")
            return TERMINATE
        print(f"Unknown command '{cmd}' ignored. Commands: pause, continue, terminate")
        return None

    # ----- results --------------------------------------------------------
    def show_summary(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n===== Final Winner List (by prize level) =====")
        for prize_name, winners in grouped.items():
            print(f"\n{prize_name} ({len(winners)})")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  {winner.user.name} | {winner.user.department} | "
                      f"{winner.prize_name} | {winner.won_at.strftime('%H:%M:%S')}")

    def export_prompt(self) -> None:
        answer = self.reader.ask("\nExport winner list to txt file? (y/n): ").strip().lower()
        if answer in ("y", "yes"):
            success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
            print(message)
        else:
            print("Export skipped.")


def main(argv=None) -> int:
    reader = InputReader()
    app = LotteryApp(reader)
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nInput closed. Exiting.")
    return 0
