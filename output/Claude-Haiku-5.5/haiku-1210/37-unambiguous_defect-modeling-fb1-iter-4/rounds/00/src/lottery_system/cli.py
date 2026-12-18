"""Command-line interaction for the lottery system."""

import re

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager
from lottery_system.config import LOTTERY_PERSONS

SEPARATOR = "-" * 60

MENU_TEXT = """
==== Team Building Smart Lottery System ====
1. Load participant list
2. View department groups
3. Configure prizes
4. Adjust prize order
5. Start lottery
6. View winner list
7. Export winner list
0. Exit
"""


def _ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryApp:
    """Interactive console application."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery_manager: LotteryManager | None = None

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    @staticmethod
    def _print_users_summary(users: list[User]) -> None:
        print(f"Valid participants: {len(users)}")

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = self._ask(prompt)
            try:
                value = int(raw)
            except ValueError:
                print("Please enter a valid integer.")
                continue
            if value < 1:
                print("Value must be at least 1.")
                continue
            return value

    # ------------------------------------------------------------ list module
    def load_list(self) -> None:
        print("Loading mode: [1] built-in default list  [2] custom txt file")
        choice = self._ask("Select mode: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter path of the txt file: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Invalid mode.")
            return

        if errors:
            print("Problems found in the list:")
            for error in errors:
                print(f"  - {error}")

        if not users and errors:
            print("No valid participants loaded.")
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names found (only first occurrence kept):")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")

        if errors or duplicates:
            while True:
                print(
                    "Options: [r] remove invalid/duplicate data and continue, "
                    "[m] manually remove names, [t] terminate upload"
                )
                command = self._ask("Select option: ").lower()
                if command == "t":
                    print("Upload terminated. Participant list unchanged.")
                    return
                if command == "r":
                    break
                if command == "m":
                    raw = self._ask("Enter names to remove (comma-separated): ")
                    to_remove = {item.strip() for item in raw.split(",") if item.strip()}
                    valid = [user for user in valid if user.name not in to_remove]
                    break
                print("Invalid option.")

        if not valid:
            print("No valid participants remain. List not loaded.")
            return

        self.users = valid
        self.lottery_manager = LotteryManager(valid)
        print("Participant list loaded successfully.")
        self._print_users_summary(valid)

    def view_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        groups = self.list_manager.get_group_info(self.users)
        print("Current department groups:")
        for index, (department, count) in enumerate(groups.items(), start=1):
            print(f"  {index}. {department}: {count} people")

    # ----------------------------------------------------------- prize module
    def configure_prizes(self) -> None:
        while True:
            print(SEPARATOR)
            self._print_prizes(self.prize_manager.get_prizes())
            print("Prize options: [1] load preset prizes  [2] add custom prize  [0] back")
            choice = self._ask("Select option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(f"  - {error}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            print("Prize name is required. Cancelled.")
            return
        quantity = self._ask_positive_int("Prize quantity: ")
        avoid_groups = self._ask_avoid_groups()
        drawer_raw = self._ask(
            f"Associated lottery person ({'/'.join(LOTTERY_PERSONS)}, blank for none): "
        )
        drawer = drawer_raw or None
        try:
            prize = self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")
            return
        print(f"Prize added as #{prize.sequence_number}: {prize.name}")

    def _ask_avoid_groups(self) -> list[str]:
        if not self.users:
            return []
        departments = list(self.list_manager.get_group_info(self.users).keys())
        print("Available groups:")
        for index, department in enumerate(departments, start=1):
            print(f"  {index}. {department}")
        raw = self._ask("Avoidance groups (numbers or names, comma-separated, blank for none): ")
        chosen: list[str] = []
        for token in [item.strip() for item in raw.split(",") if item.strip()]:
            if token.isdigit() and 1 <= int(token) <= len(departments):
                chosen.append(departments[int(token) - 1])
                continue
            match = next(
                (dept for dept in departments if dept.casefold() == token.casefold()),
                None,
            )
            if match is not None:
                chosen.append(match)
            else:
                print(f"Unknown group ignored: {token}")
        return list(dict.fromkeys(chosen))

    @staticmethod
    def _print_prizes(prizes: list[Prize]) -> None:
        if not prizes:
            print("No prizes configured.")
            return
        print("Current prize sequence:")
        for prize in prizes:
            avoid = ", ".join(prize.avoid_groups) or "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"  {prize.sequence_number}. {prize.name} | Qty: {prize.quantity} | "
                f"Avoid: {avoid} | Lottery person: {drawer}"
            )

    def adjust_prize_order(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prizes(prizes)
        raw = self._ask(
            "Enter new order as serial numbers separated by spaces or commas (blank to cancel): "
        )
        if not raw:
            print("Order unchanged.")
            return
        tokens = [item for item in re.split(r"[,\s]+", raw) if item]
        try:
            order = [int(item) for item in tokens]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._print_prizes(self.prize_manager.get_prizes())
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # --------------------------------------------------------- lottery control
    def start_lottery(self) -> None:
        if not self.users or self.lottery_manager is None:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        print(f"Starting lottery with {len(prizes)} round(s).")
        for index, prize in enumerate(prizes, start=1):
            print(SEPARATOR)
            self._run_round(prize, index, len(prizes))
        print(SEPARATOR)
        print("All lottery rounds completed.")
        self.show_winners()

    def _run_round(self, prize: Prize, round_no: int, total: int) -> None:
        assert self.lottery_manager is not None
        print(f"Round {round_no}/{total}: {prize.name} | Quantity: {prize.quantity}")
        print(f"Rules: {self.lottery_manager.describe_rules(prize)}")

        start_cmd = self._ask(
            "Press Enter to start this round, or type 'terminate' to skip it: "
        ).lower()
        winners: list[User] = []
        if start_cmd == "terminate":
            print("Round skipped.")
            self.lottery_manager.record_round_result(prize, winners)
            return
        if start_cmd not in ("",):
            print("Invalid command. Round started.")

        paused = False
        while len(winners) < prize.quantity:
            if paused:
                command = self._ask(
                    "[PAUSED] type 'continue' to resume or 'terminate' to end this round: "
                ).lower()
                if command == "continue":
                    paused = False
                    print("Lottery resumed.")
                elif command == "terminate":
                    print("Round terminated by operator.")
                    break
                else:
                    print("Lottery is paused. Use 'continue' or 'terminate'.")
                continue

            next_no = len(winners) + 1
            command = self._ask(
                f"Press Enter to draw the {_ordinal(next_no)} winner "
                "(or 'pause' / 'terminate'): "
            ).lower()
            if command == "pause":
                paused = True
                print("Lottery paused.")
                continue
            if command == "terminate":
                print("Round terminated by operator.")
                break
            if command != "":
                print("Unknown command. Press Enter to draw, or use 'pause' / 'terminate'.")
                continue

            print(f"Currently drawing the {_ordinal(next_no)} winner...")
            user = self.lottery_manager.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize.")
                break
            self.result_manager.add_winner(user, prize)
            winners.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        if len(winners) < prize.quantity:
            print(
                f"Round ended with {len(winners)}/{prize.quantity} winner(s) drawn."
            )
        self.lottery_manager.record_round_result(prize, winners)
        print(f"Round finished: {len(winners)} winner(s) for {prize.name}.")

    # ----------------------------------------------------------- result module
    def show_winners(self) -> None:
        prizes = sorted(
            self.prize_manager.get_prizes(),
            key=lambda p: (p.level, p.sequence_number),
        )
        if not prizes:
            print("No prizes configured.")
            return
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("==== Winner List ====")
        any_winner = False
        for prize in prizes:
            winners = grouped.get(prize.name, [])
            print(f"{prize.name}:")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                any_winner = True
                print(
                    f"  {winner.winning_order}. {winner.user.name} | "
                    f"{winner.user.department} | {prize.name}"
                )
        if not any_winner:
            print("No winners yet.")

    def export_winners(self) -> None:
        success, message = self.result_manager.export_to_csv(
            self.prize_manager.get_prizes()
        )
        print(message)
        if not success:
            print("Please check the current directory permissions and try again.")

    # ----------------------------------------------------------------- main loop
    def run(self) -> int:
        print("Welcome to the Team Building Smart Lottery System.")
        try:
            while True:
                print(MENU_TEXT)
                choice = self._ask("Select an option: ")
                if choice == "1":
                    self.load_list()
                elif choice == "2":
                    self.view_groups()
                elif choice == "3":
                    self.configure_prizes()
                elif choice == "4":
                    self.adjust_prize_order()
                elif choice == "5":
                    self.start_lottery()
                elif choice == "6":
                    self.show_winners()
                elif choice == "7":
                    self.export_winners()
                elif choice == "0":
                    print("Goodbye!")
                    return 0
                else:
                    print("Invalid option, please try again.")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting the lottery system.")
            return 0


def main() -> int:
    return LotteryApp().run()
