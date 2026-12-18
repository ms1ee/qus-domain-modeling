"""Command-line interface for the lottery process."""

from __future__ import annotations

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

SEPARATOR = "=" * 64


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryCLI:
    """Interactive console application."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.list_loaded = False

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    def run(self) -> None:
        print(SEPARATOR)
        print("  Company Team Building Smart Lottery System")
        print(SEPARATOR)
        try:
            while True:
                self._print_main_menu()
                choice = self._ask("Select an option: ")
                if choice == "1":
                    self.load_default_list()
                elif choice == "2":
                    self.upload_custom_list()
                elif choice == "3":
                    self.view_groups()
                elif choice == "4":
                    self.prize_menu()
                elif choice == "5":
                    self.start_lottery()
                elif choice == "0":
                    print("Goodbye.")
                    return
                else:
                    print("Invalid option, please try again.")
        except (EOFError, KeyboardInterrupt):
            print("\nInput closed. Exiting.")

    @staticmethod
    def _print_main_menu() -> None:
        print()
        print("--- Main Menu ---")
        print("1. Load default team building list")
        print("2. Upload custom txt list")
        print("3. View department groups")
        print("4. Prize configuration")
        print("5. Start lottery")
        print("0. Exit")

    # --------------------------------------------------------------- list menu
    def load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self.users = users
        self.list_loaded = bool(users)
        print(f"Default list loaded: {len(users)} participants.")
        for error in errors:
            print(error)

    def upload_custom_list(self) -> None:
        path = self._ask("Enter the txt file path (leave blank to cancel): ")
        if not path:
            return
        users, errors = self.list_manager.load_custom_list(path)
        for error in errors:
            print(error)

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names found (later occurrences):")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")

        if errors or duplicates:
            print("Options: 'remove' = drop invalid and duplicate entries and continue; "
                  "'terminate' = abort upload.")
            decision = self._ask("Your choice (remove/terminate): ").lower()
            if decision != "remove":
                print("Upload terminated.")
                return

        if not valid:
            print("No valid entries remain. Upload aborted.")
            return

        self.users = valid
        self.list_loaded = True
        print(f"Custom list loaded: {len(valid)} participants.")

    def view_groups(self) -> None:
        if not self.list_loaded:
            print("No list loaded yet. Please load a list first.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Current valid groups:")
        for department, count in info.items():
            print(f"  {department}: {count} people")
        print(f"Total: {len(self.users)} people in {len(info)} groups.")

    # ------------------------------------------------------------- prize menu
    def prize_menu(self) -> None:
        while True:
            print()
            print("--- Prize Configuration ---")
            print("1. View prizes")
            print("2. Load default prize library")
            print("3. Add custom prize")
            print("4. Set avoidance groups for a prize")
            print("5. Adjust lottery sequence")
            print("0. Back")
            choice = self._ask("Select an option: ")
            if choice == "1":
                self.view_prizes()
            elif choice == "2":
                for error in self.prize_manager.load_default_prizes():
                    print(f"Error: {error}")
                print("Default prizes loaded.")
            elif choice == "3":
                self.add_custom_prize()
            elif choice == "4":
                self.set_avoidance_groups()
            elif choice == "5":
                self.adjust_sequence()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Current lottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "not specified"
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            print(f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                  f"lottery person: {drawer} | avoid groups: {groups}")

    def _select_groups(self) -> list[str]:
        if not self.list_loaded:
            print("No list loaded; no groups available.")
            return []
        groups = list(self.list_manager.get_group_info(self.users).keys())
        print("Available groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        raw = self._ask("Enter group numbers separated by commas (blank for none): ")
        selected: list[str] = []
        for token in raw.split(","):
            token = token.strip()
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(groups):
                group = groups[int(token) - 1]
                if group not in selected:
                    selected.append(group)
            else:
                print(f"Ignored invalid group number: {token}")
        return selected

    def add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Quantity: ")
        if not quantity_text.isdigit():
            print("Error: quantity must be a positive integer.")
            return
        drawer = self._ask("Associated lottery person (blank for none): ")
        groups = self._select_groups()
        try:
            prize = self.prize_manager.add_prize(name, int(quantity_text), groups, drawer or None)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print(f"Prize added: {prize.name} (quantity {prize.quantity}).")

    def set_avoidance_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.view_prizes()
        choice = self._ask("Enter the prize number: ")
        if not choice.isdigit() or not 1 <= int(choice) <= len(prizes):
            print("Invalid prize number.")
            return
        prize = prizes[int(choice) - 1]
        groups = self._select_groups()
        self.prize_manager.update_avoid_groups(prize.name, groups)
        print(f"Avoidance groups updated for {prize.name}.")

    def adjust_sequence(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.view_prizes()
        raw = self._ask("Enter the new order as serial numbers separated by commas (e.g. 2,1,3): ")
        try:
            order = [int(token.strip()) for token in raw.split(",") if token.strip()]
        except ValueError:
            print("Invalid input: use integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
            self.view_prizes()
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # ---------------------------------------------------------- lottery flow
    def start_lottery(self) -> None:
        if not self.list_loaded:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        lottery = LotteryManager(self.users)
        results = ResultManager()
        print(SEPARATOR)
        print("Lottery started!")
        print("During each draw: Enter = draw, 'pause' = pause, 'terminate' = skip this round.")
        for prize in prizes:
            self._run_round(prize, lottery, results)
        print(SEPARATOR)
        print("Lottery finished.")
        self._show_summary(prizes, results)
        self._export(prizes, results)

    def _run_round(self, prize: Prize, lottery: LotteryManager, results: ResultManager) -> None:
        print()
        print(SEPARATOR)
        print(f"Round: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {lottery.describe_rules(prize)}")
        print(SEPARATOR)

        round_winners: list[tuple[int, User]] = []
        drawn = 0
        while drawn < prize.quantity:
            command = self._ask(
                f"Currently drawing the {ordinal(drawn + 1)} winner "
                f"[Enter=draw / pause / terminate]: "
            ).lower()

            if command == "terminate":
                print("Round terminated by operator; skipping remaining draws.")
                break
            if command == "pause":
                if not self._wait_for_resume():
                    break
                continue
            if command == "continue":
                print("Lottery is not paused.")
                continue
            if command:
                print(f"Unknown command: '{command}'")
                continue

            winner = lottery.draw_one(prize)
            if winner is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            record = results.add_winner(winner, prize)
            drawn += 1
            round_winners.append((record.winning_order, winner))
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")

        print()
        print(f"Round results for {prize.name}:")
        if not round_winners:
            print("  No winners in this round.")
        for position, (order, user) in enumerate(round_winners, start=1):
            print(f"  {position}. {user.name} ({user.department}) [draw #{order}]")

    def _wait_for_resume(self) -> bool:
        print("Lottery paused.")
        while True:
            command = self._ask("Type 'continue' to resume or 'terminate' to end this round: ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                print("Round terminated by operator; skipping remaining draws.")
                return False
            print("Please type 'continue' or 'terminate'.")

    @staticmethod
    def _show_summary(prizes: list[Prize], results: ResultManager) -> None:
        ordered = sorted(prizes, key=lambda p: p.level)
        grouped = results.get_winners_by_prize(ordered)
        print()
        print("FINAL WINNER LIST (by prize level, high to low)")
        for prize in ordered:
            print(f"{prize.name}:")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for position, winner in enumerate(winners, start=1):
                print(f"  {position}. {winner.user.name} ({winner.user.department})")

    def _export(self, prizes: list[Prize], results: ResultManager) -> None:
        choice = self._ask("Export the winner list to a txt (CSV) file? (y/n): ").lower()
        if choice not in ("y", "yes"):
            print("Export skipped.")
            return
        success, message = results.export_to_csv(prizes)
        print(message if success else f"Error: {message}")


def main() -> None:
    LotteryCLI().run()
