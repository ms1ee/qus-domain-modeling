"""Command-line interface controlling the lottery process."""

from __future__ import annotations

import queue
import sys
import threading
import time

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import (
    LI_BIN,
    MA_JIAQI,
    PROTECTED_GROUP,
    LotteryManager,
)
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import Winner

DRAW_INTERVAL_SECONDS = 1.0
POLL_INTERVAL_SECONDS = 0.05


class InputReader:
    """Reads stdin in a background thread so commands can arrive mid-lottery."""

    _EOF = object()

    def __init__(self, stream=None) -> None:
        self._stream = stream if stream is not None else sys.stdin
        self._queue: queue.Queue = queue.Queue()
        thread = threading.Thread(target=self._pump, daemon=True)
        thread.start()

    def _pump(self) -> None:
        try:
            for line in self._stream:
                self._queue.put(line.rstrip("\r\n"))
        finally:
            self._queue.put(self._EOF)

    def readline(self) -> str:
        """Block until a line is available."""
        item = self._queue.get()
        if item is self._EOF:
            self._queue.put(self._EOF)
            raise EOFError
        return item

    def poll(self) -> str | None:
        """Return a pending line without blocking, or None."""
        try:
            item = self._queue.get_nowait()
        except queue.Empty:
            return None
        if item is self._EOF:
            self._queue.put(self._EOF)
            raise EOFError
        return item


def _ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemCLI:
    """Interactive menu-driven application."""

    def __init__(self, reader: InputReader | None = None) -> None:
        self.reader = reader if reader is not None else InputReader()
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self.lottery_done = False
        self._handlers = {
            "1": self._load_default_list,
            "2": self._load_custom_list,
            "3": self._show_groups,
            "4": self._load_default_prizes,
            "5": self._add_custom_prize,
            "6": self._set_avoid_groups,
            "7": self._reorder_prizes,
            "8": self._show_prizes,
            "9": self._start_lottery,
            "10": self._show_results,
            "11": self._export_results,
        }

    # ------------------------------------------------------------------ utils
    @staticmethod
    def _print(message: str = "") -> None:
        print(message, flush=True)

    def _ask(self, prompt: str) -> str:
        print(prompt, end="", flush=True)
        return self.reader.readline()

    def _print_menu(self) -> None:
        self._print("\n========== Team Building Lottery ==========")
        self._print(" 1. Load default team building list")
        self._print(" 2. Upload custom txt list")
        self._print(" 3. View department groups")
        self._print(" 4. Load default prize library")
        self._print(" 5. Add custom prize")
        self._print(" 6. Set avoidance groups for a prize")
        self._print(" 7. Reorder lottery sequence")
        self._print(" 8. View prize configuration")
        self._print(" 9. Start lottery")
        self._print("10. View winner list")
        self._print("11. Export winner list to txt")
        self._print(" 0. Exit")

    # ------------------------------------------------------------------- run
    def run(self) -> int:
        self._print("Welcome to the Smart Lottery System for team building events.")
        try:
            while True:
                self._print_menu()
                choice = self._ask("Select an option: ").strip()
                if choice == "0":
                    self._print("Goodbye!")
                    return 0
                handler = self._handlers.get(choice)
                if handler is None:
                    self._print("Invalid option, please try again.")
                    continue
                handler()
        except EOFError:
            self._print("\nInput closed. Exiting.")
            return 0
        except KeyboardInterrupt:
            self._print("\nInterrupted. Exiting.")
            return 130

    # ------------------------------------------------------------ list menus
    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._finalize_list(users, errors)

    def _load_custom_list(self) -> None:
        path = self._ask("Enter the path of the txt list: ").strip()
        users, errors = self.list_manager.load_custom_list(path)
        self._finalize_list(users, errors)

    def _finalize_list(self, users: list[User], errors: list[str]) -> None:
        valid, duplicates = self.list_manager.validate_users(users)

        if errors:
            self._print(f"Found {len(errors)} format error(s):")
            for error in errors:
                self._print(f"  - {error}")
        if duplicates:
            self._print(f"Found {len(duplicates)} duplicate name(s) (later entries):")
            for user in duplicates:
                self._print(f"  - {user.name} ({user.department})")

        if errors or duplicates:
            self._print(f"Valid entries: {len(valid)}")
            self._print("Choose how to proceed:")
            self._print("  1) Keep valid entries only (remove invalid data)")
            self._print("  2) Remove specific names manually")
            self._print("  3) Terminate upload")
            choice = self._ask("Your choice: ").strip()
            if choice == "2":
                names_raw = self._ask("Enter names to remove (comma separated): ")
                names = {item.strip() for item in names_raw.split(",") if item.strip()}
                valid = [user for user in valid if user.name not in names]
                self._print(f"Removed {len(names)} name(s) from the list.")
            elif choice != "1":
                self._print("Upload terminated. The previous list is unchanged.")
                return

        if not valid:
            self._print("No valid entries available. The list was not loaded.")
            return

        self.users = valid
        self.lottery = None
        self.lottery_done = False
        self._print(f"List loaded successfully: {len(valid)} participant(s).")

    def _show_groups(self) -> None:
        if not self.users:
            self._print("No list loaded yet.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._print("Department groups:")
        for department, count in info.items():
            self._print(f"  {department}: {count} person(s)")
        self._print(f"Total: {len(self.users)} participant(s)")

    # ----------------------------------------------------------- prize menus
    def _load_default_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        if errors:
            for error in errors:
                self._print(f"Could not add prize: {error}")
        else:
            self._print("Default prize library loaded.")

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity = self._ask("Quantity: ")
        groups = self._ask("Avoidance groups (comma separated, blank for none): ")
        drawer = self._ask("Associated lottery person (blank for none): ")
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            self._print("Prize added.")
        except ValueError as exc:
            self._print(f"Could not add prize: {exc}")

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        self._show_numbered_prizes(prizes)
        raw_index = self._ask("Select prize number: ").strip()
        if not raw_index.isdigit() or not 1 <= int(raw_index) <= len(prizes):
            self._print("Invalid prize number.")
            return
        prize = prizes[int(raw_index) - 1]
        if self.users:
            self._print("Available groups: " + ", ".join(self.list_manager.get_group_info(self.users)))
        groups = self._ask("Avoidance groups (comma separated, blank for none): ")
        self.prize_manager.update_avoid_groups(prize.name, groups)
        self._print(f"Avoidance groups for '{prize.name}' updated.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        self._show_numbered_prizes(prizes)
        raw = self._ask("Enter new order as serial numbers (e.g. 3 1 2): ")
        tokens = raw.replace(",", " ").split()
        if not tokens or not all(token.isdigit() for token in tokens):
            self._print("Invalid input. Please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes([int(token) for token in tokens]):
            self._print("Lottery sequence updated.")
        else:
            self._print("Invalid order: each serial number must appear exactly once.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        self._show_numbered_prizes(prizes)

    def _show_numbered_prizes(self, prizes: list[Prize]) -> None:
        self._print("Lottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            self._print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"avoid groups: {groups} | lottery person: {drawer}"
            )

    # -------------------------------------------------------------- lottery
    def _start_lottery(self) -> None:
        if not self.users:
            self._print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("Please configure at least one prize first.")
            return
        if self.lottery_done:
            self._print("The lottery has already been run for this list. Reload the list to restart.")
            return

        self.lottery = LotteryManager(self.users)
        self.lottery_done = True
        total_rounds = len(prizes)

        for round_no, prize in enumerate(prizes, start=1):
            self._print(f"\n===== Round {round_no}/{total_rounds}: {prize.name} =====")
            self._print(f"Quantity: {prize.quantity}")
            for line in self._describe_rules(prize, self.lottery):
                self._print(line)
            self._print("Commands: pause | continue | terminate")

            round_winners = self._run_round(self.lottery, prize)
            self.lottery.finish_round(prize, round_winners)

            self._print(f"\nRound {round_no} results:")
            if not round_winners:
                self._print("  (no winners)")
            for index, winner in enumerate(round_winners, start=1):
                self._print(
                    f"  {index}. {winner.user.name} ({winner.user.department})"
                )
            self._print(f"Round {round_no} finished.")

        self._print("\nAll rounds completed.")
        self._print_results()

    def _describe_rules(self, prize: Prize, lottery: LotteryManager) -> list[str]:
        lines = [f"Associated lottery person: {prize.associated_drawer or 'none'}"]
        if prize.associated_drawer == LI_BIN:
            lines.append("Rule: only previous winners are excluded; avoidance groups do not apply.")
        else:
            lines.append("Rule: previous winners are excluded.")
            if prize.avoid_groups:
                lines.append(
                    "Avoidance group(s): " + ", ".join(prize.avoid_groups)
                    + " (still eligible, but drawn after other members)"
                )
            else:
                lines.append("Avoidance group(s): none")
        if prize.associated_drawer == MA_JIAQI:
            if lottery.is_protection_active(prize):
                lines.append(
                    f"{PROTECTED_GROUP} protection: ACTIVE - pool limited to {PROTECTED_GROUP} members."
                )
            else:
                lines.append(f"{PROTECTED_GROUP} protection: inactive.")
        return lines

    def _poll_command(self) -> str | None:
        return self.reader.poll()

    def _run_round(self, lottery: LotteryManager, prize: Prize) -> list[Winner]:
        winners: list[Winner] = []
        paused = False
        terminated = False
        next_draw_at = time.monotonic()

        while len(winners) < prize.quantity and not terminated:
            command = self._poll_command()
            while command is not None:
                action = command.strip().lower()
                if action == "pause":
                    if paused:
                        self._print("Lottery is already paused.")
                    else:
                        paused = True
                        self._print("[Paused] Type 'continue' to resume or 'terminate' to end this round.")
                elif action == "continue":
                    if paused:
                        paused = False
                        next_draw_at = time.monotonic()
                        self._print("[Resumed]")
                    else:
                        self._print("Lottery is not paused.")
                elif action == "terminate":
                    terminated = True
                    break
                elif action:
                    self._print("Unknown command. Available: pause, continue, terminate")
                command = self._poll_command()

            if terminated:
                break

            if paused or time.monotonic() < next_draw_at:
                time.sleep(POLL_INTERVAL_SECONDS)
                continue

            position = len(winners) + 1
            self._print(f"Currently drawing the {_ordinal(position)} winner...")
            winner = lottery.draw_one(prize)
            if winner is None:
                self._print("No eligible candidates remain for this prize; round ends.")
                break
            winners.append(winner)
            self._print(
                f"Congratulations {winner.user.name} ({winner.user.department}) "
                f"for winning {prize.name}!"
            )
            next_draw_at = time.monotonic() + DRAW_INTERVAL_SECONDS

        if terminated:
            self._print("Round terminated by operator; remaining draws skipped.")
        return winners

    # -------------------------------------------------------------- results
    def _print_results(self) -> None:
        if self.lottery is None:
            self._print("No lottery has been run yet.")
            return
        prizes = self.prize_manager.get_prizes()
        grouped = self.lottery.result_manager.get_winners_by_prize(prizes)
        self._print("\n===== Winner List =====")
        for prize_name, winners in grouped.items():
            self._print(f"\n{prize_name}")
            if not winners:
                self._print("  (no winners)")
            for index, winner in enumerate(winners, start=1):
                self._print(
                    f"  {index}. {winner.user.name} ({winner.user.department}) "
                    f"- {winner.won_at:%H:%M:%S}"
                )

    def _show_results(self) -> None:
        self._print_results()

    def _export_results(self) -> None:
        if self.lottery is None:
            self._print("No lottery has been run yet; nothing to export.")
            return
        prizes = self.prize_manager.get_prizes()
        _, message = self.lottery.result_manager.export_to_csv(prizes)
        self._print(message)


def main() -> int:
    """Entry point used by ``python -m lottery_system``."""
    return LotterySystemCLI().run()
