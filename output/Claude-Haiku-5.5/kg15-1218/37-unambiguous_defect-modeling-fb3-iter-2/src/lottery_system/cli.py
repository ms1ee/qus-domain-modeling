"""Command-line interface controlling list management, prizes and the lottery process."""

from lottery_system.models import LOTTERY_PERSONS
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


MAIN_MENU = """
==============================================
   Team Building Smart Lottery System
==============================================
1. Load participant list
2. View department groups
3. Manage prizes
4. Start lottery
0. Exit
"""


def ordinal(number):
    """Return the English ordinal form of a positive integer (1st, 2nd, ...)."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryApp:
    """Interactive application state and command handling."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users = []

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        while True:
            print(MAIN_MENU)
            choice = input("Select an option: ").strip()
            if choice == "1":
                self._load_list_menu()
            elif choice == "2":
                self._show_groups()
            elif choice == "3":
                self._prize_menu()
            elif choice == "4":
                self._start_lottery()
            elif choice == "0":
                print("Goodbye!")
                return 0
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _ask_int(self, prompt, minimum=None, maximum=None):
        while True:
            raw = input(prompt).strip()
            try:
                value = int(raw)
            except ValueError:
                print("Please enter a valid integer.")
                continue
            if minimum is not None and value < minimum:
                print(f"Please enter a number >= {minimum}.")
                continue
            if maximum is not None and value > maximum:
                print(f"Please enter a number <= {maximum}.")
                continue
            return value

    def _confirm_action(self, remove_text, terminate_text):
        """Ask the user to continue (remove problems) or terminate.

        Returns True to continue, False to terminate.
        """
        while True:
            choice = input(f"[R] {remove_text} / [T] {terminate_text}: ").strip().lower()
            if choice == "r":
                return True
            if choice == "t":
                return False
            print("Please enter R or T.")

    # ------------------------------------------------------------------ #
    # 1. List management
    # ------------------------------------------------------------------ #
    def _load_list_menu(self):
        print("\n[Load participant list]")
        print("1. Built-in default list")
        print("2. Custom txt file")
        print("0. Back")
        choice = input("Select: ").strip()

        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = input("Enter the txt file path: ").strip().strip('"').strip("'")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        if errors:
            print(f"\n{len(errors)} format problem(s) found:")
            for error in errors:
                print(f"  - {error}")
            if not self._confirm_action(
                "Remove invalid lines and continue",
                "Terminate upload",
            ):
                print("Upload terminated.")
                return

        valid_users, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"\n{len(duplicates)} duplicate name(s) found "
                  f"(the first occurrence is kept):")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")
            if not self._confirm_action(
                "Remove duplicates and continue",
                "Terminate upload",
            ):
                print("Upload terminated.")
                return

        if not valid_users:
            print("No valid participants found. The list was not loaded.")
            return

        self.users = valid_users
        print(f"\nLoaded {len(self.users)} participant(s) successfully.")
        self._show_groups()

    def _show_groups(self):
        if not self.users:
            print("No participant list loaded yet.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for department in sorted(info):
            print(f"  {department}: {info[department]} member(s)")
        print(f"Total participants: {len(self.users)}")

    # ------------------------------------------------------------------ #
    # 2. Prize configuration
    # ------------------------------------------------------------------ #
    def _prize_menu(self):
        while True:
            print("\n[Prize management]")
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. View prizes")
            print("4. Change lottery order")
            print("0. Back")
            choice = input("Select: ").strip()
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(f"  - {error}")
                else:
                    print("Preset prize library loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._view_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _add_custom_prize(self):
        name = input("Prize name: ").strip()
        quantity = self._ask_int("Prize quantity: ", minimum=1)

        if self.users:
            info = self.list_manager.get_group_info(self.users)
            print("Available department groups: " + ", ".join(sorted(info)))
        groups_raw = input("Groups to avoid (comma separated, empty for none): ").strip()
        avoid_groups = [group.strip() for group in groups_raw.split(",") if group.strip()]

        print("Associated lottery person:")
        for index, person in enumerate(LOTTERY_PERSONS, start=1):
            print(f"  {index}. {person}")
        print("  0. None")
        selection = self._ask_int("Select: ", minimum=0, maximum=len(LOTTERY_PERSONS))
        drawer = LOTTERY_PERSONS[selection - 1] if selection else None

        try:
            prize = self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")
            return
        print(f"Prize added: {prize.name} (quantity: {prize.quantity})")

    def _view_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nCurrent lottery order:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) or "none"
            drawer = prize.associated_drawer or "none"
            print(f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                  f"avoid groups: {avoid} | lottery person: {drawer}")

    def _reorder_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._view_prizes()
        raw = input("Enter the new order as serial numbers separated by spaces: ").split()
        try:
            order = [int(item) for item in raw]
        except ValueError:
            print("Invalid input. Please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery order updated.")
            self._view_prizes()
        else:
            print(f"Invalid order. Please provide each serial number 1-{len(prizes)} exactly once.")

    # ------------------------------------------------------------------ #
    # 3. Lottery process
    # ------------------------------------------------------------------ #
    def _start_lottery(self):
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        lottery = LotteryManager(self.users)
        results = ResultManager()

        print("\nThe lottery begins! Commands during a draw: "
              "Enter = draw, 'pause', 'terminate'.")
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, prize, lottery, results)

        self._print_summary(prizes, results)

        if input("Export the winner list to a txt (CSV) file? (y/n): ").strip().lower() == "y":
            _, message = results.export_to_csv(prizes)
            print(message)

    def _paused_loop(self):
        """Handle pause state. Returns True to continue, False to terminate the round."""
        print("Lottery paused.")
        while True:
            command = input("[PAUSED] Type 'continue' to resume or 'terminate' to end this round: ")
            command = command.strip().lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            print("Please type 'continue' or 'terminate'.")

    def _run_round(self, round_no, prize, lottery, results):
        print("\n" + "-" * 46)
        print(f"Round {round_no}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Lottery person: {prize.associated_drawer or 'Not specified'}")
        print(f"Rule: {lottery.describe_rule(prize)}")
        print("-" * 46)

        eligible = lottery.get_eligible_pool(prize)
        print(f"Eligible participants at round start: {len(eligible)}")
        if not eligible:
            print("No eligible participants for this round. Skipping.")
            return []

        round_winners = []
        drawn = 0
        while drawn < prize.quantity:
            command = input(
                f"Currently drawing the {ordinal(drawn + 1)} winner. "
                f"Press Enter to draw, or type 'pause' / 'terminate': "
            ).strip().lower()

            if command == "pause":
                if not self._paused_loop():
                    print("Round terminated by operator.")
                    break
            elif command == "terminate":
                print("Round terminated by operator.")
                break
            elif command == "":
                user = lottery.draw(prize)
                if user is None:
                    print("No eligible participants remain. Round ends.")
                    break
                winner = results.add_winner(user, prize)
                round_winners.append(winner)
                drawn += 1
                print(f"Congratulations {user.name} ({user.department}) "
                      f"for winning {prize.name}!")
            elif command == "continue":
                print("The lottery is already running.")
            else:
                print("Unknown command. Press Enter to draw, or type 'pause' / 'terminate'.")

        print(f"\nRound {round_no} results ({len(round_winners)} winner(s)):")
        if round_winners:
            for winner in round_winners:
                print(f"  {winner.order}. {winner.user.name} ({winner.user.department})")
        else:
            print("  (no winners)")
        return round_winners

    def _print_summary(self, prizes, results):
        grouped = results.get_winners_by_prize(prizes)
        print("\n" + "=" * 46)
        print("FINAL WINNER LIST (by prize level, high to low)")
        print("=" * 46)
        if not any(grouped.values()):
            print("No winners were drawn.")
            return
        for prize_name, winners in grouped.items():
            if not winners:
                continue
            print(f"\n{prize_name}")
            for index, winner in enumerate(winners, start=1):
                print(f"  {index}. {winner.user.name} ({winner.user.department}) "
                      f"- {winner.winning_time:%H:%M:%S}")


def main():
    """Application entry point. Returns the process exit code."""
    app = LotteryApp()
    try:
        return app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting the lottery system.")
        return 0
