"""Command-line interface for the team building smart lottery."""

from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


MAIN_MENU = """
==============================================
   Team Building Smart Lottery System
==============================================
1. Load default participant list
2. Load custom participant list (txt)
3. View department groups
4. Prize configuration
5. Start lottery
6. View results and export
0. Exit
"""

PRIZE_MENU = """
---------------- Prize Configuration ----------------
1. View prizes
2. Load default prize library
3. Add custom prize
4. Set avoidance groups for a prize
5. Reorder prizes
0. Back
"""


def ordinal(n):
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive console application controller."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users = []
        self.lottery_done = False

    # ------------------------------------------------------------ main loop

    def run(self):
        while True:
            print(MAIN_MENU)
            choice = input("Select an option: ").strip()
            if choice == "1":
                self.load_default_list()
            elif choice == "2":
                self.load_custom_list()
            elif choice == "3":
                self.view_groups()
            elif choice == "4":
                self.prize_menu()
            elif choice == "5":
                self.run_lottery()
            elif choice == "6":
                self.show_results()
                self._offer_export()
            elif choice == "0":
                print("Goodbye!")
                break
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------ list management

    def load_default_list(self):
        users, errors = self.list_manager.load_default_list()
        if self._confirm_list(users, errors):
            print(f"Default list loaded: {len(self.users)} participants.")

    def load_custom_list(self):
        path = input("Enter the path of the txt file: ").strip()
        if not path:
            print("No path entered.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        if self._confirm_list(users, errors):
            print(f"Custom list loaded: {len(self.users)} participants.")

    def _confirm_list(self, users, errors):
        """Show validation issues and let the user decide. Returns True if the list was accepted."""
        if not errors:
            self.users = users
            return True

        print("\nValidation found the following issues:")
        for message in errors:
            print(f"  - {message}")

        if not users:
            print("No valid participants available; the list was not loaded.")
            return False

        choice = input(
            "Type 'remove' to discard the invalid data and continue, "
            "or 'terminate' to cancel the upload: "
        ).strip().lower()
        if choice == "remove":
            self.users = users
            print(f"Invalid data removed. {len(users)} valid participants kept.")
            return True
        print("Upload terminated. The participant list was not changed.")
        return False

    def view_groups(self):
        if not self.users:
            print("No participant list loaded. Please load a list first.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nCurrent valid department groups:")
        for group, count in info.items():
            print(f"  {group}: {count} people")

    # ------------------------------------------------------------ prize configuration

    def prize_menu(self):
        while True:
            print(PRIZE_MENU)
            choice = input("Select an option: ").strip()
            if choice == "1":
                self.view_prizes()
            elif choice == "2":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for message in errors:
                        print(f"  - {message}")
                else:
                    print("Default prize library loaded.")
            elif choice == "3":
                self.add_custom_prize()
            elif choice == "4":
                self.edit_avoid_groups()
            elif choice == "5":
                self.reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def view_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured yet.")
            return
        print("\nPrize sequence:")
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "-"
            groups = ", ".join(prize.avoid_groups) or "-"
            print(f"  {index}. {prize.name} | Quantity: {prize.quantity} "
                  f"| Lottery person: {drawer} | Avoid groups: {groups}")

    def _available_group_names(self):
        if not self.users:
            return []
        return list(self.list_manager.get_group_info(self.users).keys())

    def _read_groups(self, prompt):
        if self.users:
            print("Available groups: " + ", ".join(self._available_group_names()))
        raw = input(prompt).strip()
        groups = []
        for item in raw.split(","):
            item = item.strip()
            if item and item not in groups:
                groups.append(item)
        return groups

    def _read_positive_int(self, prompt):
        raw = input(prompt).strip()
        try:
            value = int(raw)
        except ValueError:
            print("Please enter a valid integer.")
            return None
        if value <= 0:
            print("Quantity must be a positive integer.")
            return None
        return value

    def add_custom_prize(self):
        name = input("Prize name: ").strip()
        if not name:
            print("Prize name must not be empty.")
            return
        if self.prize_manager.find_prize(name) is not None:
            print("A prize with this name already exists.")
            return
        quantity = self._read_positive_int("Quantity: ")
        if quantity is None:
            return
        drawer = input("Associated lottery person (Enter to skip): ").strip() or None
        groups = self._read_groups("Avoidance groups, comma-separated (Enter to skip): ")
        self.prize_manager.add_prize(name, quantity, groups, drawer)
        print("Prize added.")

    def edit_avoid_groups(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured yet.")
            return
        self.view_prizes()
        index = self._read_positive_int("Select prize serial number: ")
        if index is None or index > len(prizes):
            print("Invalid serial number.")
            return
        prize = prizes[index - 1]
        groups = self._read_groups("New avoidance groups, comma-separated (Enter to clear): ")
        prize.avoid_groups = groups
        print(f"Avoidance groups for '{prize.name}' updated.")

    def reorder_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured yet.")
            return
        self.view_prizes()
        raw = input("Enter new order as serial numbers (e.g. 2 1 3): ").strip()
        tokens = raw.replace(",", " ").split()
        try:
            order = [int(token) for token in tokens]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self.view_prizes()
        else:
            print("Invalid order: each serial number must be used exactly once.")

    # ------------------------------------------------------------ lottery process

    def run_lottery(self):
        if self.lottery_done:
            print("The lottery has already been completed in this session.")
            return
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return

        lottery = LotteryManager(self.users)
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, len(prizes), prize, lottery)

        self.lottery_done = True
        print("\nAll lottery rounds completed.")
        self.show_results()
        self._offer_export()

    def _run_round(self, index, total, prize, lottery):
        print(f"\n----- Round {index}/{total}: {prize.name} -----")
        print(f"Quantity: {prize.quantity}")
        print(f"Lottery person: {prize.associated_drawer or 'None'}")
        print(f"Rule: {lottery.describe_rule(prize)}")

        round_winners = []
        for order in range(1, prize.quantity + 1):
            if lottery.get_pool_size(prize) == 0:
                print("No eligible participants remain for this prize. Round ends.")
                break
            print(f"Currently drawing the {ordinal(order)} winner...")
            action = self._await_action()
            if action == "terminate":
                print("Round terminated manually. Skipping to the next round.")
                break
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            self.result_manager.add_winner(user, prize)
            round_winners.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        lottery.end_round(prize, round_winners)

        print(f"\nResults of {prize.name} (in winning order):")
        if not round_winners:
            print("  (no winners)")
        for position, user in enumerate(round_winners, start=1):
            print(f"  {position}. {user.name} ({user.department})")

    def _await_action(self):
        """Wait for the operator's command before drawing the next winner.

        Returns 'draw' or 'terminate'.
        """
        while True:
            command = input(
                "Press Enter to draw, or type pause / terminate: "
            ).strip().lower()
            if command == "":
                return "draw"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = input("> ").strip().lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        break
                    if resume == "terminate":
                        return "terminate"
                    print("Please type 'continue' or 'terminate'.")
                continue
            if command == "continue":
                print("The lottery is not paused.")
                continue
            print("Unknown command.")

    # ------------------------------------------------------------ results

    def show_results(self):
        prizes = self.prize_manager.get_prizes()
        winners_by_prize = self.result_manager.get_winners_by_prize(prizes)
        print("\n================ Winner List ================")
        if not any(winners_by_prize.values()):
            print("No winners yet.")
            return
        for prize in prizes:
            print(f"{prize.name}:")
            winners = winners_by_prize.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  {winner.winning_order}. {winner.user.name} ({winner.user.department})")

    def _offer_export(self):
        choice = input("Export the winner list to a txt (CSV format) file? (y/n): ").strip().lower()
        if choice != "y":
            return
        prizes = self.prize_manager.get_prizes()
        success, message = self.result_manager.export_to_csv(prizes)
        print(message if success else f"Error: {message}")


def main():
    try:
        LotteryCLI().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting the lottery system.")
