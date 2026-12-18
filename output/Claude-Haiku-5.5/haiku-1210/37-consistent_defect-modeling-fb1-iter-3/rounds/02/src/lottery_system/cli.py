"""Command-line interaction: list setup, prize configuration and lottery process."""

import re

from lottery_system.constants import LOTTERY_PERSONS
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def _ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def _parse_numbers(text: str) -> list[int] | None:
    """Parse '1 3,2' into a list of ints. Returns None if any token is not an integer."""
    tokens = [token for token in re.split(r"[,\s]+", text.strip()) if token]
    numbers: list[int] = []
    for token in tokens:
        if not token.lstrip("-").isdigit():
            return None
        numbers.append(int(token))
    return numbers


class LotterySystemCLI:
    """Interactive command-line controller."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.groups: dict[str, int] = {}

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _input(prompt: str) -> str:
        return input(prompt).strip()

    def _show_groups(self) -> None:
        if not self.groups:
            print("No department groups available.")
            return
        print("\nDepartment groups:")
        for index, (group, count) in enumerate(self.groups.items(), start=1):
            print(f"  {index}. {group}: {count} people")

    def _group_names(self) -> list[str]:
        return list(self.groups.keys())

    def _select_prize(self) -> Prize | None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured yet.")
            return None
        self._show_prizes()
        while True:
            text = self._input("Select prize number (blank to cancel): ")
            if not text:
                return None
            numbers = _parse_numbers(text)
            if numbers and len(numbers) == 1 and 1 <= numbers[0] <= len(prizes):
                return prizes[numbers[0] - 1]
            print("Invalid prize number.")

    def _choose_groups(self) -> list[str]:
        """Let the user pick avoidance groups. Blank input means no groups."""
        names = self._group_names()
        if not names:
            print("No department groups available.")
            return []
        self._show_groups()
        while True:
            text = self._input("Select avoidance group numbers, comma separated (blank for none): ")
            if not text:
                return []
            numbers = _parse_numbers(text)
            if numbers is not None and all(1 <= n <= len(names) for n in numbers):
                return [names[n - 1] for n in dict.fromkeys(numbers)]
            print("Invalid group number(s).")

    def _choose_drawer(self) -> str | None:
        """Let the user pick the lottery person. Blank or 0 means none."""
        print("\nLottery persons:")
        print("  0. None")
        for index, person in enumerate(LOTTERY_PERSONS, start=1):
            print(f"  {index}. {person}")
        while True:
            text = self._input("Select lottery person number (blank for none): ")
            if not text or text == "0":
                return None
            numbers = _parse_numbers(text)
            if numbers and len(numbers) == 1 and 1 <= numbers[0] <= len(LOTTERY_PERSONS):
                return LOTTERY_PERSONS[numbers[0] - 1]
            print("Invalid lottery person number.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize sequence:")
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {drawer} | avoidance groups: {groups}"
            )

    # -------------------------------------------------------------- main flow
    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building Smart Lottery System")
        print("=" * 60)
        if not self._setup_participants():
            print("Goodbye.")
            return
        self._prize_menu()

    def _setup_participants(self) -> bool:
        while True:
            print("\n--- Participant List ---")
            print(" 1. Use built-in team building list")
            print(" 2. Upload custom txt list (each line: Name,Department Group)")
            print(" 0. Exit")
            choice = self._input("Select: ")
            if choice == "0":
                return False
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = self._input("Enter txt file path (or 'cancel'): ")
                if path.lower() == "cancel":
                    continue
                users, errors = self.list_manager.load_custom_list(path)
            else:
                print("Invalid option.")
                continue

            valid, duplicates = self.list_manager.validate_users(users)
            issues = list(errors)
            issues.extend(
                f"Duplicate Name: '{user.name}' ({user.department}) appears more than once "
                f"and is ignored"
                for user in duplicates
            )
            if issues:
                print(f"\nFound {len(issues)} issue(s):")
                for issue in issues:
                    print(f"  - {issue}")
                print("  r. Remove invalid/duplicate entries and continue with valid data")
                print("  t. Terminate this upload")
                action = self._input("Choose (r/t): ").lower()
                if action != "r":
                    print("Upload terminated.")
                    continue

            if not valid:
                print("No valid participants found.")
                continue

            self.users = valid
            self.groups = self.list_manager.get_group_info(valid)
            print(f"Loaded {len(valid)} participants.")
            self._show_groups()
            return True

    def _prize_menu(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            print(" 1. Load preset prize library")
            print(" 2. Add custom prize")
            print(" 3. Configure avoidance groups for a prize")
            print(" 4. Set lottery person for a prize")
            print(" 5. Reorder lottery sequence")
            print(" 6. View prizes")
            print(" 7. View department groups")
            print(" 8. Start lottery")
            print(" 0. Exit")
            choice = self._input("Select: ")
            if choice == "1":
                self._load_presets()
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._configure_avoidance()
            elif choice == "4":
                self._configure_drawer()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "6":
                self._show_prizes()
            elif choice == "7":
                self._show_groups()
            elif choice == "8":
                if self._start_lottery():
                    return
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Invalid option.")

    def _load_presets(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        if errors:
            for error in errors:
                print(f"  - {error}")
        else:
            print("Preset prize library loaded.")
        self._show_prizes()

    def _add_custom_prize(self) -> None:
        name = self._input("Prize name: ")
        if not name:
            print("Prize name must not be empty.")
            return
        quantity_text = self._input("Quantity: ")
        if not quantity_text.isdigit() or int(quantity_text) < 1:
            print("Quantity must be a positive integer.")
            return
        groups = self._choose_groups()
        drawer = self._choose_drawer()
        try:
            self.prize_manager.add_prize(name, int(quantity_text), groups, drawer)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print(f"Prize '{name}' added.")

    def _configure_avoidance(self) -> None:
        prize = self._select_prize()
        if prize is None:
            return
        prize.avoid_groups = self._choose_groups()
        print(f"Avoidance groups for '{prize.name}' updated.")

    def _configure_drawer(self) -> None:
        prize = self._select_prize()
        if prize is None:
            return
        prize.associated_drawer = self._choose_drawer()
        print(f"Lottery person for '{prize.name}' updated.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        print("Enter the new order as serial numbers, e.g. '3 1 2'.")
        text = self._input("New order (blank to keep current): ")
        if not text:
            return
        order = _parse_numbers(text)
        if order is None or not self.prize_manager.reorder_prizes(order):
            print("Invalid order: must contain each current serial number exactly once.")
            return
        print("Lottery sequence updated.")
        self._show_prizes()

    # -------------------------------------------------------------- lottery
    def _start_lottery(self) -> bool:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Please add prizes first.")
            return False
        self._run_lottery(prizes)
        return True

    def _run_lottery(self, prizes: list[Prize]) -> None:
        lottery = LotteryManager(self.users)
        results = ResultManager()
        print("\n===== Lottery Start =====")
        for round_number, prize in enumerate(prizes, start=1):
            self._run_round(round_number, prize, lottery, results)
        self._show_summary(prizes, results)
        self._offer_export(prizes, results)

    def _run_round(
        self,
        round_number: int,
        prize: Prize,
        lottery: LotteryManager,
        results: ResultManager,
    ) -> None:
        print(f"\n----- Round {round_number}: {prize.name} -----")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {lottery.describe_rules(prize)}")
        print("Commands: [Enter] draw next | 'pause' | 'terminate' (skip this round)")

        drawn = 0
        while drawn < prize.quantity:
            command = self._input("> ").lower()
            if command == "terminate":
                print("Round terminated manually. Remaining winners of this prize are skipped.")
                break
            if command == "pause":
                if not self._paused_loop():
                    break
                continue
            if command:
                print("Unknown command. Press Enter to draw, or use 'pause' / 'terminate'.")
                continue

            user = lottery.draw_for_prize(prize)
            if user is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            drawn += 1
            results.add_winner(user, prize)
            print(f"Currently drawing the {_ordinal(drawn)} winner...")
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        round_winners = results.get_winners_for_prize(prize)
        print(f"\nRound {round_number} results ({prize.name}):")
        if not round_winners:
            print("  (no winners)")
        for position, winner in enumerate(round_winners, start=1):
            print(f"  {position}. {winner.user.name} ({winner.user.department})")

    def _paused_loop(self) -> bool:
        """Handle paused state. Returns True to resume, False if the round is terminated."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = self._input("[paused] > ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                print("Round terminated manually. Remaining winners of this prize are skipped.")
                return False
            print("Please type 'continue' or 'terminate'.")

    def _show_summary(self, prizes: list[Prize], results: ResultManager) -> None:
        print("\n===== Final Winner List =====")
        winners = results.get_sorted_winners(prizes)
        if not winners:
            print("No winners were drawn.")
            return
        current_prize = None
        for winner in winners:
            if winner.prize.name != current_prize:
                current_prize = winner.prize.name
                print(f"\n[{current_prize}]")
            print(
                f"  {winner.user.name} ({winner.user.department}) - "
                f"{winner.prize_name} (order #{winner.winning_order})"
            )

    def _offer_export(self, prizes: list[Prize], results: ResultManager) -> None:
        answer = self._input("\nExport winner list to awards_result_YYYYMMDD.txt? (y/n): ").lower()
        if answer not in ("y", "yes"):
            print("Export skipped.")
            return
        _, message = results.export_to_csv(prizes)
        print(message)


def main() -> int:
    """Run the interactive lottery system."""
    cli = LotterySystemCLI()
    try:
        cli.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting lottery system.")
    return 0
