"""Command-line interaction for the lottery system."""

from __future__ import annotations

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LOTTERY_PERSONS, LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner, sort_prizes_by_level


MENU = """
=== Team Building Smart Lottery System ===
1. Load participant list
2. View department groups
3. Configure prizes
4. Start lottery
5. View winner list
6. Export winner list (CSV)
0. Exit
"""


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def parse_numbers(raw: str) -> list[int] | None:
    tokens = raw.replace(",", " ").split()
    if not tokens:
        return None
    numbers: list[int] = []
    for token in tokens:
        if not token.lstrip("-").isdigit():
            return None
        numbers.append(int(token))
    return numbers


class LotterySystemApp:
    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []

    # ----- main loop -----------------------------------------------------
    def run(self) -> None:
        print("Welcome to the Team Building Smart Lottery System.")
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "1":
                self.load_participants()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.configure_prizes()
            elif choice == "4":
                self.start_lottery()
            elif choice == "5":
                self.show_results()
            elif choice == "6":
                self.export_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ----- list management -----------------------------------------------
    def load_participants(self) -> None:
        print("\n--- Load Participant List ---")
        print("1. Built-in default team building list")
        print("2. Upload custom txt list (format: Name,Department per line)")
        print("0. Back")
        choice = input("Select: ").strip()
        if choice == "0":
            return

        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = input("Enter txt file path: ").strip().strip('"')
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Invalid option.")
            return

        for error in errors:
            print(error)

        valid_users, duplicates = self.list_manager.validate_users(users)
        for duplicate in duplicates:
            print(
                f"Duplicate Entry: {duplicate.name} ({duplicate.department}) "
                f"already exists in the list"
            )

        if errors or duplicates:
            print(
                f"Found {len(errors)} format error(s) and {len(duplicates)} duplicate(s)."
            )
            print("1. Remove invalid data and continue")
            print("2. Terminate upload")
            decision = ""
            while decision not in ("1", "2"):
                decision = input("Select: ").strip()
            if decision == "2":
                print("Upload terminated. Previous list (if any) is kept.")
                return

        if not valid_users:
            print("No valid participants found. Upload cancelled.")
            return

        self.users = valid_users
        print(f"Loaded {len(self.users)} participant(s).")
        self.show_groups()

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\n--- Department Groups ---")
        for index, (department, count) in enumerate(info.items(), start=1):
            print(f"{index}. {department}: {count} people")

    # ----- prize configuration -------------------------------------------
    def configure_prizes(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            print("1. Load preset prizes")
            print("2. Add custom prize")
            print("3. Set avoidance groups for a prize")
            print("4. Set associated lottery person for a prize")
            print("5. Reorder lottery sequence")
            print("6. View prizes")
            print("0. Back")
            choice = input("Select: ").strip()
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(error)
                if not errors:
                    print("Preset prizes loaded.")
                self.show_prizes()
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.set_avoid_groups()
            elif choice == "4":
                self.set_drawer()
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
        print("\nCurrent lottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"{index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {drawer} | avoid groups: {avoid}"
            )

    def _select_prize_index(self) -> int | None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return None
        self.show_prizes()
        raw = input("Enter prize number: ").strip()
        if not raw.isdigit() or not 1 <= int(raw) <= len(prizes):
            print("Invalid prize number.")
            return None
        return int(raw) - 1

    def _choose_groups(self) -> list[str]:
        if not self.users:
            print("No participant list loaded; no department groups available.")
            return []
        info = self.list_manager.get_group_info(self.users)
        groups = list(info.keys())
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group} ({info[group]} people)")
        while True:
            raw = input("Enter group numbers separated by commas (blank for none): ").strip()
            if not raw:
                return []
            numbers = parse_numbers(raw)
            if numbers is None or any(not 1 <= n <= len(groups) for n in numbers):
                print("Invalid group selection, please try again.")
                continue
            selected: list[str] = []
            for number in numbers:
                if groups[number - 1] not in selected:
                    selected.append(groups[number - 1])
            return selected

    def _choose_drawer(self) -> str | None:
        print("  0. None")
        for index, person in enumerate(LOTTERY_PERSONS, start=1):
            print(f"  {index}. {person}")
        while True:
            raw = input("Select lottery person: ").strip()
            if raw.isdigit() and 0 <= int(raw) <= len(LOTTERY_PERSONS):
                number = int(raw)
                return None if number == 0 else LOTTERY_PERSONS[number - 1]
            print("Invalid selection, please try again.")

    def add_custom_prize(self) -> None:
        name = input("Prize name: ").strip()
        if not name:
            print("Prize name cannot be empty.")
            return
        raw_quantity = input("Quantity: ").strip()
        if not raw_quantity.isdigit() or int(raw_quantity) <= 0:
            print("Quantity must be a positive integer.")
            return
        print("Select the associated lottery person:")
        drawer = self._choose_drawer()
        print("Select avoidance groups for this prize:")
        groups = self._choose_groups()
        try:
            prize = self.prize_manager.add_prize(name, int(raw_quantity), groups, drawer)
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")
            return
        position = len(self.prize_manager.get_prizes())
        print(f"Prize added at position {position}: {prize.name}")

    def set_avoid_groups(self) -> None:
        index = self._select_prize_index()
        if index is None:
            return
        groups = self._choose_groups()
        self.prize_manager.set_avoid_groups(index, groups)
        print("Avoidance groups updated.")

    def set_drawer(self) -> None:
        index = self._select_prize_index()
        if index is None:
            return
        drawer = self._choose_drawer()
        self.prize_manager.set_associated_drawer(index, drawer)
        print("Associated lottery person updated.")

    def reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.show_prizes()
        raw = input(
            f"Enter the new order as serial numbers (1-{len(prizes)}), e.g. '2 1 3': "
        )
        order = parse_numbers(raw)
        if order is None:
            print("Invalid input. Please enter serial numbers separated by spaces or commas.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
            self.show_prizes()
        else:
            print(f"Invalid order. It must contain each number from 1 to {len(prizes)} exactly once.")

    # ----- lottery process -----------------------------------------------
    def _wait_for_command(self) -> bool:
        """Return True to keep drawing, False to terminate the current round."""
        while True:
            command = input("[Enter]=next  pause  terminate: ").strip().lower()
            if command in ("", "continue"):
                return True
            if command == "terminate":
                return False
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = input("paused> ").strip().lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        return True
                    if resume == "terminate":
                        return False
                    print("Unknown command. Use 'continue' or 'terminate'.")
            print("Unknown command.")

    def start_lottery(self) -> None:
        if not self.users:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.result_manager.get_all_winners():
            confirm = input("Previous results exist and will be cleared. Restart? (y/n): ").strip().lower()
            if confirm != "y":
                return
            self.result_manager = ResultManager()

        manager = LotteryManager(self.users)
        ordered_prizes = sort_prizes_by_level(prizes)
        # The lottery sequence is the configured sequence (not the level ordering).
        ordered_prizes = prizes

        print("\n=== Lottery Started ===")
        total = len(ordered_prizes)
        for round_index, prize in enumerate(ordered_prizes, start=1):
            print(f"\n--- Round {round_index}/{total}: {prize.name} ---")
            print(f"Quantity: {prize.quantity}")
            print(f"Rules: {manager.describe_rules(prize)}")

            start_command = input(
                "Press Enter to start this round, or type 'terminate' to skip it: "
            ).strip().lower()
            if start_command == "terminate":
                print("Round skipped.")
                continue

            manager.start_round(prize)
            round_winners: list[Winner] = []
            for draw_index in range(1, prize.quantity + 1):
                print(f"Currently drawing the {ordinal(draw_index)} winner...")
                user = manager.draw_one(prize)
                if user is None:
                    print("No eligible participants remain for this prize.")
                    break
                winner = self.result_manager.add_winner(user, prize)
                round_winners.append(winner)
                print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
                if draw_index == prize.quantity:
                    break
                if not self._wait_for_command():
                    print("Round terminated early.")
                    break

            manager.finish_round(prize)
            self._print_round_summary(prize, round_winners)

        print("\n=== Lottery Finished ===")
        self.show_results()

    def _print_round_summary(self, prize, round_winners: list[Winner]) -> None:
        print(f"\nRound results for {prize.name}:")
        if not round_winners:
            print("  No winners in this round.")
            return
        for winner in round_winners:
            print(f"  {winner.draw_order}. {winner.user.name} ({winner.user.department})")

    # ----- results -------------------------------------------------------
    def show_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        winners_map = self.result_manager.get_winners_by_prize(prizes)
        if not any(winners_map.values()):
            print("No winners yet.")
            return
        print("\n=== Winner List ===")
        for prize_name, winners in winners_map.items():
            if not winners:
                continue
            print(f"\n{prize_name} ({len(winners)}):")
            for winner in winners:
                print(
                    f"  {winner.draw_order}. {winner.user.name} "
                    f"({winner.user.department}) - {prize_name}"
                )

    def export_results(self) -> None:
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> None:
    app = LotterySystemApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting lottery system.")
