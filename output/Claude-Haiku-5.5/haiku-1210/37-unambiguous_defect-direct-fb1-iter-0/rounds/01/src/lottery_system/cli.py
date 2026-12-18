"""Command-line interface for the team building smart lottery."""

import queue
import sys
import threading
import time
from typing import Optional

from lottery_system.constants import LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

DRAW_DELAY_SECONDS = 0.5

MAIN_MENU = """
========== Team Building Smart Lottery ==========
1. Load participant list
2. View department groups
3. Configure prizes
4. Start lottery
5. View winner summary
6. Export winner list
0. Exit
"""

PRIZE_MENU = """
---------- Prize Configuration ----------
1. Load preset prizes
2. Add custom prize
3. Set avoidance groups for a prize
4. Set associated drawer for a prize
5. Reorder prizes (lottery sequence)
6. Show prizes
0. Back
"""


class Console:
    """Reads stdin in a background thread so commands can interrupt the lottery."""

    def __init__(self) -> None:
        self._lines: "queue.Queue[Optional[str]]" = queue.Queue()
        thread = threading.Thread(target=self._reader, daemon=True)
        thread.start()

    def _reader(self) -> None:
        while True:
            try:
                line = sys.stdin.readline()
            except (OSError, ValueError):
                line = ""
            if not line:
                self._lines.put(None)
                return
            self._lines.put(line.rstrip("\r\n"))

    def ask(self, prompt: str = "") -> str:
        print(prompt, end="", flush=True)
        return self.wait()

    def wait(self) -> str:
        item = self._lines.get()
        if item is None:
            raise EOFError
        return item.strip()

    def poll(self) -> Optional[str]:
        try:
            item = self._lines.get_nowait()
        except queue.Empty:
            return None
        if item is None:
            raise EOFError
        return item.strip()


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def process_command(cmd: str, paused: bool) -> tuple[bool, bool]:
    """Apply a lottery control command. Returns (paused, terminate_round)."""
    if cmd == "pause":
        if not paused:
            print("[Paused] Type 'continue' to resume or 'terminate' to end this round.")
        return True, False
    if cmd == "continue":
        if paused:
            print("[Resumed] Lottery continues.")
        return False, False
    if cmd == "terminate":
        return paused, True
    if cmd:
        print(f"Unknown command '{cmd}'. Available commands: pause, continue, terminate.")
    return paused, False


def describe_rules(prize: Prize, lottery: LotteryManager) -> str:
    rules = ["previous winners are excluded"]
    if prize.associated_drawer == LI_BIN:
        rules.append("special rule for Li Bin: relaxed filtering (avoidance groups not applied)")
    else:
        if prize.avoid_groups:
            rules.append("avoided groups: " + ", ".join(prize.avoid_groups))
        if prize.associated_drawer == MA_JIAQI:
            if lottery.is_cheng_ru_protection_active():
                rules.append("Cheng Ru group protection ACTIVE: only Cheng Ru group members are eligible")
            else:
                rules.append(
                    "Cheng Ru group protection: activates if the last two draws by "
                    "Chen Qixian and Jin Duo both contained no Cheng Ru group member"
                )
    return "; ".join(rules)


def parse_names(raw: str) -> list[str]:
    return [part.strip() for part in raw.split(",") if part.strip()]


class LotteryCLI:
    """Interactive menu-driven application."""

    def __init__(self, console: Optional[Console] = None) -> None:
        self.console = console or Console()
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []

    # ----- main loop -------------------------------------------------------
    def run(self) -> None:
        print("Welcome to the Team Building Smart Lottery System.")
        while True:
            print(MAIN_MENU)
            choice = self.console.ask("Select an option: ")
            if choice == "1":
                self.load_list()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.configure_prizes()
            elif choice == "4":
                self.start_lottery()
            elif choice == "5":
                self.show_summary()
            elif choice == "6":
                self.export_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    def ask_choice(self, prompt: str, options: tuple[str, ...]) -> str:
        while True:
            value = self.console.ask(prompt).strip().lower()
            if value in options:
                return value
            print(f"Please enter one of: {', '.join(options)}.")

    def ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = self.console.ask(prompt).strip()
            if raw.isdigit() and int(raw) > 0:
                return int(raw)
            print("Please enter a positive integer.")

    # ----- list management -------------------------------------------------
    def load_list(self) -> None:
        print("1. Built-in default team building list")
        print("2. Custom txt list (one 'Name,Department' per line)")
        choice = self.console.ask("Select list source: ").strip()
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self.console.ask("Enter txt file path: ").strip().strip('"')
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Invalid choice.")
            return

        if any(error.startswith("File Error") for error in errors):
            for error in errors:
                print(error)
            return

        if errors:
            print(f"Found {len(errors)} invalid line(s):")
            for error in errors:
                print("  " + error)
            action = self.ask_choice(
                "[r] remove invalid lines and continue  [t] terminate upload: ", ("r", "t")
            )
            if action == "t":
                print("Upload terminated.")
                return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"Found {len(duplicates)} duplicate name(s):")
            for user in duplicates:
                print(f"  Duplicate: {user.name} ({user.department})")
            action = self.ask_choice(
                "[r] remove duplicates and continue  [t] terminate upload: ", ("r", "t")
            )
            if action == "t":
                print("Upload terminated.")
                return

        if not valid:
            print("No valid participants were loaded.")
            return

        self.users = valid
        print(f"Loaded {len(self.users)} participant(s).")

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for department, count in info.items():
            print(f"  {department}: {count} people")

    # ----- prize configuration ---------------------------------------------
    def configure_prizes(self) -> None:
        while True:
            print(PRIZE_MENU)
            choice = self.console.ask("Select an option: ").strip()
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"Warning: {error}")
                print("Preset prizes loaded.")
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.edit_avoid_groups()
            elif choice == "4":
                self.edit_drawer()
            elif choice == "5":
                self.reorder_prizes()
            elif choice == "6":
                self.show_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize sequence:")
        for index, prize in enumerate(prizes, start=1):
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"drawer: {prize.associated_drawer or '-'} | "
                f"avoid groups: {', '.join(prize.avoid_groups) or '-'}"
            )

    def _available_groups(self) -> list[str]:
        if not self.users:
            return []
        return list(self.list_manager.get_group_info(self.users).keys())

    def _warn_unknown_groups(self, groups: list[str]) -> None:
        available = self._available_groups()
        if available:
            for group in groups:
                if group not in available:
                    print(f"Warning: group '{group}' does not exist in the current list.")

    def add_custom_prize(self) -> None:
        name = self.console.ask("Prize name: ").strip()
        if not name:
            print("Prize name must not be empty.")
            return
        quantity = self.ask_positive_int("Quantity: ")
        drawer = self.console.ask("Associated lottery person (Enter to skip): ").strip() or None
        groups_raw = self.console.ask(
            f"Avoidance groups, comma-separated (Enter to skip; available: {', '.join(self._available_groups()) or 'none loaded'}): "
        )
        groups = parse_names(groups_raw)
        self._warn_unknown_groups(groups)
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _pick_prize(self) -> Optional[Prize]:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return None
        self.show_prizes()
        raw = self.console.ask("Select prize number: ").strip()
        if not raw.isdigit() or not (1 <= int(raw) <= len(prizes)):
            print("Invalid prize number.")
            return None
        return prizes[int(raw) - 1]

    def edit_avoid_groups(self) -> None:
        prize = self._pick_prize()
        if prize is None:
            return
        groups_raw = self.console.ask(
            "New avoidance groups, comma-separated (Enter to clear): "
        )
        groups = parse_names(groups_raw)
        self._warn_unknown_groups(groups)
        prize.avoid_groups = groups
        print(f"Avoidance groups for '{prize.name}' updated.")

    def edit_drawer(self) -> None:
        prize = self._pick_prize()
        if prize is None:
            return
        drawer = self.console.ask("New associated lottery person (Enter to clear): ").strip()
        prize.associated_drawer = drawer or None
        print(f"Associated lottery person for '{prize.name}' updated.")

    def reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.show_prizes()
        raw = self.console.ask(
            "Enter new order as serial numbers separated by spaces (e.g. 2 1 3): "
        )
        tokens = raw.replace(",", " ").split()
        try:
            order = [int(token) for token in tokens]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
        else:
            print("Invalid order: every prize number must appear exactly once.")

    # ----- lottery process -------------------------------------------------
    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        lottery = LotteryManager(self.users)
        for winner in self.result_manager.get_all_winners():
            lottery.mark_as_winner(winner.user)

        print("\n##### Lottery started #####")
        print("Commands: pause | continue | terminate")
        for position, prize in enumerate(prizes, start=1):
            self._run_round(position, len(prizes), lottery, prize)

        print("\n##### Lottery finished #####")
        self.show_summary()

    def _run_round(self, position: int, total: int, lottery: LotteryManager, prize: Prize) -> None:
        print(f"\n--- Round {position}/{total}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {describe_rules(prize, lottery)}")

        round_winners: list[User] = []
        drawn = 0
        paused = False
        terminated = False

        while drawn < prize.quantity:
            # Process any pending commands without blocking.
            while True:
                cmd = self.console.poll()
                if cmd is None:
                    break
                paused, terminated = process_command(cmd, paused)
                if terminated:
                    break
            if terminated:
                break

            if paused:
                # Block until the operator resumes or terminates.
                cmd = self.console.wait()
                paused, terminated = process_command(cmd, paused)
                if terminated:
                    break
                continue

            drawn += 1
            print(f"Currently drawing the {ordinal(drawn)} winner...")
            time.sleep(DRAW_DELAY_SECONDS)
            winner = lottery.draw(prize)
            if winner is None:
                print("No eligible participants remain for this prize. Round ends.")
                drawn -= 1
                break
            self.result_manager.add_winner(winner, prize)
            round_winners.append(winner)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")

        if terminated:
            print(f"Round terminated by operator. {len(round_winners)} of {prize.quantity} drawn.")

        print(f"Round results for {prize.name}:")
        if round_winners:
            for index, user in enumerate(round_winners, start=1):
                print(f"  {index}. {user.name} ({user.department})")
        else:
            print("  (no winners)")

    # ----- results ---------------------------------------------------------
    def show_summary(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n=============== Winner Summary ===============")
        total = 0
        for prize_name, winners in grouped.items():
            print(f"[{prize_name}]")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                total += 1
                print(f"  {winner.sequence}. {winner.user.name} ({winner.user.department})")
        print(f"Total winners: {total}")
        print("==============================================")

    def export_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        _, message = self.result_manager.export_to_csv(prizes)
        print(message)


def main() -> None:
    try:
        LotteryCLI().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting the lottery system.")
