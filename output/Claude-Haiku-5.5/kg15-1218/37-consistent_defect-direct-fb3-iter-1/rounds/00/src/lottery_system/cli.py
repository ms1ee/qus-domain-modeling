"""Command-line interface for the company team building lottery system."""
from __future__ import annotations

from typing import Callable

from lottery_system.models import CHEN_QIXIAN, JIN_DUO, LI_BIN, MA_JIAQI, Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner

KNOWN_DRAWERS = [LI_BIN, CHEN_QIXIAN, JIN_DUO, MA_JIAQI]


def _ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemCLI:
    """Interactive menu-driven controller for the lottery system."""

    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[..., None] = print,
    ) -> None:
        self._input = input_func
        self._print = output_func
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self.results = ResultManager()
        self.session_prizes: list[Prize] = []

    def _ask(self, prompt: str = "") -> str:
        return self._input(prompt).strip()

    # ----- main loop -------------------------------------------------------

    def run(self) -> None:
        self._print("=== Company Team Building Smart Lottery System ===")
        while True:
            self._print_main_menu()
            choice = self._ask("Select an option: ")
            if choice == "1":
                self.menu_load_list()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.menu_prizes()
            elif choice == "4":
                self.start_lottery()
            elif choice == "5":
                self.menu_results()
            elif choice == "0":
                self._print("Goodbye!")
                return
            else:
                self._print("Invalid option, please try again.")

    def _print_main_menu(self) -> None:
        self._print("\n---------- Main Menu ----------")
        self._print("1. Load participant list")
        self._print("2. View department groups")
        self._print("3. Prize configuration")
        self._print("4. Start lottery")
        self._print("5. View winners / export results")
        self._print("0. Exit")

    # ----- list management -------------------------------------------------

    def menu_load_list(self) -> None:
        self._print("\n-- Load participant list --")
        self._print("1. Built-in default list")
        self._print("2. Upload custom txt list (Name,Department Group per line)")
        self._print("0. Back")
        choice = self._ask("Select: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
            self._apply_list(users, errors)
        elif choice == "2":
            path = self._ask("Enter the path of the txt file: ")
            users, errors = self.list_manager.load_custom_list(path)
            self._apply_list(users, errors)

    def _apply_list(self, users: list[User], errors: list[str]) -> None:
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self._set_users(valid)
            return
        self._print("\nIssues found in the list:")
        for error in errors:
            self._print(f"  - {error}")
        for dup in duplicates:
            self._print(f"  - Duplicate name: {dup.name} ({dup.department}) - duplicate entry")
        self._print(f"Valid participants: {len(valid)}")
        while True:
            choice = self._ask(
                "Enter 'r' to remove invalid data and keep valid entries, "
                "or 't' to terminate the upload: "
            ).lower()
            if choice == "r":
                self._set_users(valid)
                return
            if choice == "t":
                self._print("Upload terminated. Participant list unchanged.")
                return
            self._print("Please enter 'r' or 't'.")

    def _set_users(self, users: list[User]) -> None:
        if not users:
            self._print("No valid participants found. Participant list unchanged.")
            return
        self.users = list(users)
        self.lottery = None
        self._print(f"Participant list loaded: {len(self.users)} valid participant(s).")

    def show_groups(self) -> None:
        if not self.users:
            self._print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._print("\n-- Department groups --")
        for department, count in info.items():
            self._print(f"  {department}: {count}")
        self._print(f"Total participants: {len(self.users)}")

    # ----- prize configuration ---------------------------------------------

    def menu_prizes(self) -> None:
        while True:
            self._print("\n-- Prize configuration --")
            self._print("1. View prizes")
            self._print("2. Load preset prize library")
            self._print("3. Add custom prize")
            self._print("4. Set avoidance groups for a prize")
            self._print("5. Reorder lottery sequence")
            self._print("0. Back")
            choice = self._ask("Select: ")
            if choice == "1":
                self._show_prizes()
            elif choice == "2":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    self._print(f"  - {error}")
                self._print("Preset prizes loaded.")
            elif choice == "3":
                self._add_prize()
            elif choice == "4":
                self._set_avoid_groups()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                self._print("Invalid option.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) or "None"
            drawer = prize.associated_drawer or "Any"
            self._print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"avoid groups: {groups} | lottery person: {drawer}"
            )

    def _add_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            self._print("Quantity must be an integer.")
            return
        groups_text = self._ask("Avoidance groups (comma-separated, empty for none): ")
        groups = [g.strip() for g in groups_text.split(",") if g.strip()]
        drawer = self._ask(
            f"Associated lottery person ({' / '.join(KNOWN_DRAWERS)}, empty for none): "
        ) or None
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            self._print(f"Failed to add prize: {exc}")
            return
        self._print(f"Prize added: {prize.name}")

    def _set_avoid_groups(self) -> None:
        self._show_prizes()
        name = self._ask("Prize name to configure: ")
        groups_text = self._ask("Avoidance groups (comma-separated, empty to clear): ")
        groups = [g.strip() for g in groups_text.split(",") if g.strip()]
        if self.prize_manager.set_avoid_groups(name, groups):
            self._print("Avoidance groups updated.")
        else:
            self._print("Prize not found.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask("Enter the new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in text.split()]
        except ValueError:
            self._print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._print("Lottery sequence updated.")
        else:
            self._print("Invalid order: every serial number must appear exactly once.")

    # ----- lottery process -------------------------------------------------

    def start_lottery(self) -> None:
        if not self.users:
            self._print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("Please configure prizes first.")
            return
        if self.results.get_winners():
            answer = self._ask("Existing results will be cleared. Start a new session? (y/n): ").lower()
            if answer != "y":
                return
        self.results = ResultManager()
        self.lottery = LotteryManager(self.users)
        self.session_prizes = prizes
        total = len(prizes)
        self._print(f"\nLottery started with {total} round(s).")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, total, prize)
        self._print("\n========== Lottery finished ==========")
        self._print_winner_list(prizes)

    def _run_round(self, index: int, total: int, prize: Prize) -> None:
        assert self.lottery is not None
        self._print(f"\n===== Round {index}/{total}: {prize.name} =====")
        self._print(f"Quantity: {prize.quantity}")
        for line in self.lottery.describe_rules(prize):
            self._print(f"  {line}")
        command = self._ask("Press Enter to start this round, or type 'terminate' to skip it: ").lower()
        if command == "terminate":
            self._print("Round skipped.")
            return

        round_winners: list[User] = []
        terminated = False
        position = 1
        while position <= prize.quantity:
            self._print(f"Currently drawing the {_ordinal(position)} winner...")
            command = self._ask(
                "Press Enter to draw, 'pause' to interrupt, 'terminate' to end this round: "
            ).lower()
            if command == "pause":
                if not self._handle_pause():
                    terminated = True
                    break
            elif command == "terminate":
                terminated = True
                break
            elif command != "":
                self._print("Unknown command.")
                continue

            winner = self.lottery.draw_one(prize)
            if winner is None:
                self._print("No eligible participants remain for this prize.")
                break
            self.results.add_winner(winner, prize)
            round_winners.append(winner)
            self._print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")
            position += 1

        self.lottery.record_round(prize, round_winners)
        if terminated:
            self._print(f"Round ended early after {len(round_winners)} winner(s).")
        if round_winners:
            self._print(f"Round results for {prize.name}:")
            for number, user in enumerate(round_winners, start=1):
                self._print(f"  {number}. {user.name} ({user.department})")
        else:
            self._print("No winners in this round.")

    def _handle_pause(self) -> bool:
        """Pause the lottery. Returns True to resume, False if the round is terminated."""
        self._print("Lottery paused.")
        while True:
            command = self._ask("Type 'continue' to resume or 'terminate' to end this round: ").lower()
            if command == "continue":
                self._print("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            self._print("Unknown command.")

    # ----- results ---------------------------------------------------------

    def _print_winner_list(self, prizes: list[Prize]) -> None:
        winners: list[Winner] = self.results.get_ordered_winners(prizes)
        if not winners:
            self._print("No winners yet.")
            return
        self._print("\n-- Winner list (by prize level, then winning order) --")
        for number, winner in enumerate(winners, start=1):
            self._print(
                f"  {number}. Congratulations {winner.user.name} ({winner.user.department}) "
                f"for winning {winner.prize_name} [{winner.won_at:%Y-%m-%d %H:%M:%S}]"
            )

    def menu_results(self) -> None:
        prizes = self.session_prizes or self.prize_manager.get_prizes()
        self._print_winner_list(prizes)
        if not self.results.get_winners():
            return
        if self._ask("Export results to txt (CSV format)? (y/n): ").lower() == "y":
            _, message = self.results.export_to_csv(prizes)
            self._print(message)


def main() -> int:
    """Entry point for the command-line application."""
    cli = LotterySystemCLI()
    try:
        cli.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting the lottery system.")
    return 0
