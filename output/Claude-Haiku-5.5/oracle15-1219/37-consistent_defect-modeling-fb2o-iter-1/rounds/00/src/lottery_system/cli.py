"""Command-line interface for the team building lottery system."""

from __future__ import annotations

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ordinal(n: int) -> str:
    """Return the English ordinal representation of n (1 -> 1st)."""
    if 11 <= n % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


MAIN_MENU = """
========== Main Menu ==========
1. Load built-in default participant list
2. Load custom participant list (txt)
3. View department groups
4. Prize configuration
5. Reorder prizes (lottery sequence)
6. Start lottery
7. Export winner list
0. Exit
==============================="""

PRIZE_MENU = """
---------- Prize Configuration ----------
1. Load preset prizes
2. Add custom prize
3. Show prizes
0. Back to main menu
-----------------------------------------"""


class LotteryCLI:
    """Interactive command-line controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []

    # ------------------------------------------------------------------ main loop
    def run(self) -> int:
        print("=== Company Team Building Smart Lottery System ===")
        while True:
            print(MAIN_MENU)
            choice = input("Select an option: ").strip()
            if choice == "1":
                self._load_default_list()
            elif choice == "2":
                self._load_custom_list()
            elif choice == "3":
                self._show_groups()
            elif choice == "4":
                self._configure_prizes()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "6":
                self._start_lottery()
            elif choice == "7":
                self._export_results()
            elif choice == "0":
                print("Goodbye!")
                return 0
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------- list handling
    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._review_and_accept(users, errors)

    def _load_custom_list(self) -> None:
        path = input("Enter the path of the txt list file (Name,Department per line): ")
        path = path.strip().strip('"').strip("'")
        users, errors = self.list_manager.load_custom_list(path)
        if errors and not users and errors[0].startswith("File Error"):
            for error in errors:
                print(error)
            return
        self._review_and_accept(users, errors)

    def _review_and_accept(self, users: list[User], errors: list[str]) -> None:
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self._set_users(valid)
            return

        print("Validation found problems:")
        for error in errors:
            print(f"  - {error}")
        for dup in duplicates:
            print(f"  - Duplicate name: {dup.name} ({dup.department})")
        print("Options:")
        print("  [r] remove invalid data and continue with valid participants")
        print("  [t] terminate upload (keep the current list unchanged)")
        while True:
            choice = input("Your choice (r/t): ").strip().lower()
            if choice == "r":
                self._set_users(valid)
                return
            if choice == "t":
                print("Upload terminated; the current list is unchanged.")
                return
            print("Please enter 'r' or 't'.")

    def _set_users(self, users: list[User]) -> None:
        if not users:
            print("No valid participants found; the list was not changed.")
            return
        self.users = list(users)
        print(f"Participant list loaded: {len(self.users)} participants.")

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print(f"Valid department groups: {len(info)}")
        for group, count in info.items():
            print(f"  {group}: {count} people")

    # ------------------------------------------------------------ prize handling
    def _configure_prizes(self) -> None:
        while True:
            print(PRIZE_MENU)
            choice = input("Select an option: ").strip()
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(error)
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._show_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _add_custom_prize(self) -> None:
        name = input("Prize name: ").strip()
        quantity_text = input("Quantity: ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        groups_text = input("Avoidance groups (comma separated, blank for none): ")
        drawer_text = input("Associated lottery person (blank for none): ").strip()
        try:
            prize = self.prize_manager.add_prize(
                name,
                quantity,
                groups_text.split(","),
                drawer_text or None,
            )
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize added: {prize.name} (quantity {prize.quantity})")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Current lottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            print(f"  {index}. {prize.name} | quantity {prize.quantity}")
            print(f"     Rules: {prize.rule_description}")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = input("Enter new order as serial numbers separated by commas (e.g. 2,1,3): ")
        try:
            order = [int(item) for item in text.replace(" ", "").split(",") if item]
        except ValueError:
            print("Invalid input: serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
            self._show_prizes()
        else:
            print(f"Invalid order: please use each serial number 1-{len(prizes)} exactly once.")

    # ------------------------------------------------------------ lottery flow
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        lottery = LotteryManager(self.users)
        self.result_manager = ResultManager()

        print("\n##### Lottery begins #####")
        print("Draw prompt commands: [Enter] draw next | pause | terminate (skip this round)")
        print("While paused: 'continue' to resume | 'terminate' to skip this round")

        total = len(prizes)
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(lottery, prize, round_no, total)

        self._print_summary(prizes)

    def _run_round(self, lottery: LotteryManager, prize: Prize, round_no: int, total: int) -> None:
        print(f"\n--- Round {round_no}/{total}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {prize.rule_description}")

        for draw_no in range(1, prize.quantity + 1):
            if self._await_command() == "terminate":
                print("Round terminated; remaining winners of this round are skipped.")
                break
            winner = lottery.draw_winner(prize)
            if winner is None:
                print("No eligible participants remain for this prize.")
                break
            self.result_manager.add_winner(winner, prize)
            print(f"Currently drawing the {ordinal(draw_no)} winner...")
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")

        round_winners = self.result_manager.get_winners_by_prize([prize]).get(prize.name, [])
        print(f"Round {round_no} results ({len(round_winners)} winner(s)):")
        if not round_winners:
            print("  (no winners)")
        for record in round_winners:
            print(
                f"  {record.winning_order}. {record.user.name} "
                f"({record.user.department}) - {record.prize_name}"
            )

    def _await_command(self) -> str:
        """Wait for the operator before the next draw.

        Returns "draw" to proceed with the next draw or "terminate" to end the round.
        """
        while True:
            command = input("[Enter]=draw next | pause | terminate: ").strip().lower()
            if command == "":
                return "draw"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    control = input("(paused) > ").strip().lower()
                    if control == "continue":
                        print("Lottery resumed.")
                        return "draw"
                    if control == "terminate":
                        return "terminate"
                    print("Unknown command. Use 'continue' or 'terminate'.")
            if command == "continue":
                print("The lottery is not paused.")
                continue
            print("Unknown command.")

    def _print_summary(self, prizes: list[Prize]) -> None:
        winners_map = self.result_manager.get_winners_by_prize(prizes)
        print("\n===== Final Winner List (prize level high to low) =====")
        if not any(winners_map.values()):
            print("No winners were drawn.")
            return
        for prize_name, records in winners_map.items():
            if not records:
                continue
            print(f"[{prize_name}]")
            for record in records:
                print(
                    f"  {record.winning_order:>3}. {record.user.name} "
                    f"({record.user.department}) - {record.prize_name}"
                )
        print("=======================================================")

    # ----------------------------------------------------------------- export
    def _export_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        winners_map = self.result_manager.get_winners_by_prize(prizes)
        if not any(winners_map.values()):
            print("No winners to export yet.")
            return
        _, message = self.result_manager.export_to_csv(prizes)
        print(message)


def main() -> int:
    """Run the interactive lottery application."""
    try:
        return LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExited.")
        return 0
