"""Interactive command-line interface for the team building lottery."""

from __future__ import annotations

import queue
import sys
import threading

from lottery_system.config import CHENG_RU_GROUP, CHEN_QIXIAN, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User, normalize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

DRAW_DELAY_SECONDS = 0.8


class InputReader:
    """Reads stdin in a background thread so lottery commands can interrupt draws."""

    _EOF = object()

    def __init__(self, stream=None) -> None:
        self._stream = stream if stream is not None else sys.stdin
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._pump, name="stdin-reader", daemon=True)
        self._thread.start()

    def _pump(self) -> None:
        while True:
            try:
                line = self._stream.readline()
            except (OSError, ValueError):
                line = ""
            if not line:
                self._queue.put(self._EOF)
                return
            self._queue.put(line.strip())

    def _unwrap(self, item) -> str:
        if item is self._EOF:
            self._queue.put(self._EOF)  # keep EOF visible to later reads
            raise EOFError("input closed")
        return item

    def readline(self) -> str:
        """Blocking read of the next line."""
        return self._unwrap(self._queue.get())

    def poll(self) -> str | None:
        """Non-blocking read; None if no line is pending."""
        try:
            item = self._queue.get_nowait()
        except queue.Empty:
            return None
        return self._unwrap(item)

    def get_timed(self, timeout: float) -> str | None:
        """Wait up to timeout seconds for a line; None on timeout."""
        try:
            item = self._queue.get(timeout=timeout)
        except queue.Empty:
            return None
        return self._unwrap(item)


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def describe_rules(prize: Prize) -> str:
    rules: list[str] = []
    drawer = prize.associated_drawer
    if drawer:
        rules.append(f"lottery person: {drawer}")
    if drawer and normalize(drawer) == normalize(LI_BIN):
        rules.append("only previous winners are excluded (avoidance groups waived)")
    else:
        rules.append("previous winners are excluded")
        if prize.avoid_groups:
            rules.append(
                "members of avoidance groups ["
                + ", ".join(prize.avoid_groups)
                + "] are drawn after other members"
            )
    if drawer and normalize(drawer) == normalize(MA_JIAQI):
        rules.append(
            f"{CHENG_RU_GROUP} protection applies if the last two draws by "
            f"{CHEN_QIXIAN} and {JIN_DUO} had no {CHENG_RU_GROUP} member"
        )
    return "; ".join(rules) if rules else "no special rules"


class LotteryCLI:
    """Menu-driven controller for the whole lottery process."""

    def __init__(self, reader: InputReader | None = None, draw_delay: float = DRAW_DELAY_SECONDS) -> None:
        self.reader = reader if reader is not None else InputReader()
        self.draw_delay = draw_delay
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self.results = ResultManager()
        self.has_run_lottery = False

    # ----- basic I/O --------------------------------------------------------
    def prompt(self, text: str) -> str:
        print(text, end="", flush=True)
        return self.reader.readline()

    # ----- main loop --------------------------------------------------------
    def run(self) -> None:
        print("=" * 50)
        print(" Company Team Building Smart Lottery System")
        print("=" * 50)
        try:
            while True:
                self._print_main_menu()
                choice = self.prompt("Select an option: ")
                if choice == "1":
                    self.load_list()
                elif choice == "2":
                    self.view_groups()
                elif choice == "3":
                    self.prize_menu()
                elif choice == "4":
                    self.start_lottery()
                elif choice == "5":
                    self.show_results()
                elif choice == "6":
                    self.export_results()
                elif choice == "0":
                    print("Goodbye!")
                    break
                else:
                    print("Invalid option, please try again.")
        except EOFError:
            print("\nInput closed. Exiting.")

    @staticmethod
    def _print_main_menu() -> None:
        print("\n----- Main Menu -----")
        print("1. Load participant list (default / custom txt)")
        print("2. View department groups")
        print("3. Configure prizes")
        print("4. Start lottery")
        print("5. View winner list")
        print("6. Export winner list")
        print("0. Exit")

    # ----- list management --------------------------------------------------
    def load_list(self) -> None:
        print("1. Built-in default list")
        print("2. Custom txt file (each line: Name,Department Group)")
        print("0. Cancel")
        choice = self.prompt("Select: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self.prompt("Enter txt file path: ").strip().strip('"').strip("'")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        valid, duplicates = self.list_manager.validate_users(users)

        for error in errors:
            print(error)
        if duplicates:
            print("Duplicate names detected (only first occurrence kept):")
            for user in duplicates:
                print(f"  Duplicate: {user.name} ({user.department})")

        if errors or duplicates:
            print(
                f"Found {len(errors)} format error(s) and {len(duplicates)} duplicate(s). "
                f"Valid entries: {len(valid)}."
            )
            action = self.prompt(
                "Type 'r' to remove invalid/duplicate entries and continue, "
                "or 't' to terminate upload: "
            ).strip().lower()
            if action != "r":
                print("Upload terminated. Previous list kept.")
                return

        if not valid:
            print("No valid participants; list not loaded.")
            return

        self.users = valid
        print(f"Loaded {len(valid)} participant(s).")
        self.view_groups()

    def view_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for department, count in info.items():
            print(f"  {department}: {count} people")
        print(f"Total: {len(self.users)} people in {len(info)} group(s).")

    # ----- prize configuration ----------------------------------------------
    def prize_menu(self) -> None:
        while True:
            print("\n----- Prize Configuration -----")
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. Set avoidance groups for a prize")
            print("4. Adjust lottery order")
            print("5. View prizes")
            print("0. Back")
            choice = self.prompt("Select: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(error)
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.set_prize_avoid_groups()
            elif choice == "4":
                self.adjust_order()
            elif choice == "5":
                self.view_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def add_custom_prize(self) -> None:
        name = self.prompt("Prize name: ").strip()
        quantity_text = self.prompt("Quantity: ").strip()
        drawer = self.prompt("Associated lottery person (Enter to skip): ").strip() or None
        groups = self._select_groups()
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Cannot add prize: quantity must be a positive integer.")
            return
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def set_prize_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.view_prizes()
        raw = self.prompt("Enter prize number: ").strip()
        if not raw.isdigit() or not 1 <= int(raw) <= len(prizes):
            print("Invalid prize number.")
            return
        prize = prizes[int(raw) - 1]
        groups = self._select_groups()
        self.prize_manager.set_avoid_groups(prize.name, groups)
        print(f"Avoidance groups for '{prize.name}': {', '.join(groups) if groups else 'none'}")

    def _select_groups(self) -> list[str]:
        groups = list(self.list_manager.get_group_info(self.users).keys())
        if not groups:
            raw = self.prompt("No list loaded; enter avoidance groups separated by commas (Enter for none): ")
            return [g.strip() for g in raw.split(",") if g.strip()]

        print("Available department groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        raw = self.prompt("Select group numbers separated by commas (Enter for none): ")
        selected: list[str] = []
        for token in raw.replace(" ", "").split(","):
            if not token:
                continue
            if not token.isdigit() or not 1 <= int(token) <= len(groups):
                print(f"Ignored invalid selection '{token}'.")
                continue
            group = groups[int(token) - 1]
            if group not in selected:
                selected.append(group)
        return selected

    def adjust_order(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.view_prizes()
        raw = self.prompt("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            print("Invalid order: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery order updated.")
            self.view_prizes()
        else:
            print(f"Invalid order: please use each serial number from 1 to {len(prizes)} exactly once.")

    def view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Lottery order:")
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "none"
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            print(f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                  f"Lottery person: {drawer} | Avoidance groups: {groups}")

    # ----- lottery process --------------------------------------------------
    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return
        if self.has_run_lottery:
            answer = self.prompt("Previous results will be cleared. Continue? (y/n): ").strip().lower()
            if answer != "y":
                return

        self.lottery = LotteryManager(self.users)
        self.results = ResultManager()
        self.has_run_lottery = True

        print("\nLottery started. Commands: pause / continue / terminate")
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, total, prize)

        print("\nAll rounds completed.")
        self.show_results()

    def _run_round(self, index: int, total: int, prize: Prize) -> None:
        assert self.lottery is not None
        print(f"\n===== Round {index}/{total}: {prize.name} =====")
        print(f"Quantity: {prize.quantity} | Rules: {describe_rules(prize)}")

        round_winners: list[User] = []
        terminated = False
        for position in range(1, prize.quantity + 1):
            if not self._process_pending():
                terminated = True
                break
            if not self.lottery.has_candidates(prize):
                print("No eligible candidates left; round ends early.")
                break

            print(f"Currently drawing the {ordinal(position)} winner...")
            command = self.reader.get_timed(self.draw_delay)
            if command is not None and not self._handle_command(command):
                terminated = True
                break

            winner = self.lottery.draw(prize)
            if winner is None:
                print("No eligible candidates left; round ends early.")
                break
            self.results.add_winner(winner, prize)
            round_winners.append(winner)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")

        self.lottery.end_round(prize)

        if terminated:
            print(f"Round terminated; remaining draws for '{prize.name}' skipped.")
        print(f"Round {index} results (winning order):")
        if not round_winners:
            print("  (no winners)")
        for number, winner in enumerate(round_winners, start=1):
            print(f"  {number}. {winner.name} ({winner.department})")

    def _process_pending(self) -> bool:
        """Handle all queued commands. Returns False if the round was terminated."""
        while True:
            command = self.reader.poll()
            if command is None:
                return True
            if not self._handle_command(command):
                return False

    def _handle_command(self, command: str) -> bool:
        """Handle a lottery command. Returns False if the round must end."""
        text = command.strip().lower()
        if text == "pause":
            return self._paused()
        if text == "terminate":
            print("Terminate command received.")
            return False
        if text == "continue":
            print("Lottery is already running.")
            return True
        if text == "":
            return True
        print(f"Unknown command '{command}'. Available: pause, continue, terminate.")
        return True

    def _paused(self) -> bool:
        """Block until 'continue' (returns True) or 'terminate' (returns False)."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to skip this round.")
        while True:
            text = self.reader.readline().strip().lower()
            if text == "continue":
                print("Lottery resumed.")
                return True
            if text == "terminate":
                print("Terminate command received.")
                return False
            if text == "pause":
                print("Lottery is already paused.")
            elif text:
                print("Lottery is paused. Type 'continue' or 'terminate'.")

    # ----- results ----------------------------------------------------------
    def show_results(self) -> None:
        if not self.has_run_lottery or not self.results.get_winners():
            print("No results yet.")
            return
        prizes = self.prize_manager.get_prizes()
        grouped = self.results.get_winners_by_prize(prizes)
        print("\n===== Winner List (highest prize first) =====")
        for prize_name, winners in grouped.items():
            if not winners:
                continue
            print(f"[{prize_name}]")
            for number, winner in enumerate(winners, start=1):
                print(f"  {number}. {winner.user.name} ({winner.user.department})")

    def export_results(self) -> None:
        if not self.has_run_lottery or not self.results.get_winners():
            print("No results to export yet.")
            return
        _, message = self.results.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> int:
    app = LotteryCLI()
    try:
        app.run()
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 130
    return 0
