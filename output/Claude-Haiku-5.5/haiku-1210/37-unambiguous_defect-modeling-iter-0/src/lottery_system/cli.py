"""Command-line interaction for the lottery process."""

from __future__ import annotations

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


SEPARATOR = "=" * 64


def ordinal(number: int) -> str:
    """Return the ordinal form of a positive integer, e.g. 1 -> '1st'."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def ask(prompt: str) -> str:
    return input(prompt).strip()


def ask_yes_no(prompt: str) -> bool:
    while True:
        answer = ask(prompt).lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no", ""):
            return False
        print("Please answer y or n.")


class LotteryCli:
    """Interactive controller for list setup, prize setup, lottery and results."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []

    # ------------------------------------------------------------------ flow
    def run(self) -> None:
        print(SEPARATOR)
        print("Company Team Building - Smart Lottery System")
        print(SEPARATOR)
        if not self.setup_participants():
            print("Exiting the system.")
            return
        if not self.setup_prizes():
            print("Exiting the system.")
            return
        self.run_lottery()
        self.show_final_results()
        self.export_results()
        print("\nLottery process finished. Thank you!")

    # ---------------------------------------------------- list management
    def setup_participants(self) -> bool:
        while True:
            print("\n--- List Management ---")
            print("1. Load built-in default list")
            print("2. Upload custom txt list (format per line: Name,Department)")
            print("0. Exit")
            choice = ask("Select: ")
            if choice == "0":
                return False
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = ask("Enter the txt file path: ")
                users, errors = self.list_manager.load_custom_list(path)
            else:
                print("Invalid choice.")
                continue

            valid = self.verify_list(users, errors)
            if valid is None:
                continue
            self.users = valid
            print(f"\nParticipants loaded: {len(self.users)}")
            self.show_groups()
            return True

    def verify_list(self, users: list[User], errors: list[str]) -> list[User] | None:
        """Check the list for issues and let the operator decide how to proceed.
        Returns the valid users to use, or None if the upload was terminated."""
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            print(f"List verified: {len(valid)} participants, no issues found.")
            return valid

        print("\nIssues detected in the list:")
        for error in errors:
            print(f"  - {error}")
        for dup in duplicates:
            print(f"  - Duplicate name: '{dup.name}' ({dup.department}) - duplicate entry ignored")
        print(f"Valid participants so far: {len(valid)}")

        while True:
            print("\n1. Remove invalid/duplicate data and continue")
            print("2. Terminate upload")
            print("3. Manually remove a participant by name")
            choice = ask("Select: ")
            if choice == "1":
                if not valid:
                    print("No valid participants remain. Upload terminated.")
                    return None
                return valid
            if choice == "2":
                print("Upload terminated.")
                return None
            if choice == "3":
                name = ask("Enter the name to remove: ")
                before = len(valid)
                valid = [user for user in valid if user.name != name]
                print(f"Removed {before - len(valid)} entry(ies) named '{name}'.")
                print(f"Valid participants now: {len(valid)}")
                continue
            print("Invalid choice.")

    def show_groups(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        if not info:
            print("  (no groups)")
        for index, (department, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {department}: {count} people")

    # ------------------------------------------------------ prize setup
    def setup_prizes(self) -> bool:
        while True:
            print("\n--- Prize Configuration ---")
            self.print_prizes()
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. Configure avoidance groups for a prize")
            print("4. Reorder lottery sequence")
            print("5. View department groups")
            print("6. Start lottery")
            print("0. Exit")
            choice = ask("Select: ")
            if choice == "1":
                for error in self.prize_manager.load_default_prizes():
                    print(error)
                print("Preset prizes loaded.")
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.configure_avoid_groups()
            elif choice == "4":
                self.reorder_prizes()
            elif choice == "5":
                self.show_groups()
            elif choice == "6":
                if not self.prize_manager.get_prizes():
                    print("No prizes configured. Please add at least one prize.")
                    continue
                return True
            elif choice == "0":
                return False
            else:
                print("Invalid choice.")

    def print_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("  (no prizes configured)")
            return
        print("Current lottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) or "-"
            drawer = prize.associated_drawer or "-"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"drawer: {drawer} | avoid groups: {avoid}"
            )

    def add_custom_prize(self) -> None:
        name = ask("Prize name: ")
        if not name:
            print("Prize name cannot be empty.")
            return
        if any(prize.name == name for prize in self.prize_manager.get_prizes()):
            print(f"A prize named '{name}' already exists.")
            return
        quantity_text = ask("Quantity: ")
        if not quantity_text.isdigit() or int(quantity_text) <= 0:
            print("Quantity must be a positive integer.")
            return
        drawer = ask("Associated lottery person (leave blank for none): ") or None
        groups = self.choose_groups()
        self.prize_manager.add_prize(name, int(quantity_text), groups, drawer)
        print(f"Prize '{name}' added.")

    def configure_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes to configure.")
            return
        self.print_prizes()
        text = ask(f"Select prize number (1-{len(prizes)}): ")
        if not text.isdigit() or not 1 <= int(text) <= len(prizes):
            print("Invalid prize number.")
            return
        prize = prizes[int(text) - 1]
        prize.avoid_groups = self.choose_groups()
        print(f"Avoidance groups for '{prize.name}' updated.")

    def choose_groups(self) -> list[str]:
        """Let the operator select department groups by number."""
        groups = list(self.list_manager.get_group_info(self.users).keys())
        if not groups:
            return []
        print("Available groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        text = ask("Select group numbers separated by commas (blank for none): ")
        selected: list[str] = []
        for token in text.split(","):
            token = token.strip()
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(groups):
                group = groups[int(token) - 1]
                if group not in selected:
                    selected.append(group)
            else:
                print(f"Ignoring invalid group selection: '{token}'")
        return selected

    def reorder_prizes(self) -> None:
        count = len(self.prize_manager.get_prizes())
        if count == 0:
            print("No prizes to reorder.")
            return
        text = ask(f"Enter the new order as serial numbers (1-{count}) separated by spaces: ")
        try:
            order = [int(token) for token in text.replace(",", " ").split()]
        except ValueError:
            print("Invalid input: please enter numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
        else:
            print("Invalid order: each serial number from 1 to N must appear exactly once.")

    # ----------------------------------------------------- lottery process
    def run_lottery(self) -> None:
        prizes = self.prize_manager.get_prizes()
        lottery = LotteryManager(self.users)
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            print(f"\n{SEPARATOR}")
            print(f"Round {index}/{total}: {prize.name}")
            print(f"Quantity: {prize.quantity}")
            print(f"Rules: {lottery.describe_rules(prize)}")
            print(SEPARATOR)
            self.run_round(lottery, prize)

    def run_round(self, lottery: LotteryManager, prize: Prize) -> None:
        round_winners: list[User] = []
        for number in range(1, prize.quantity + 1):
            action = self.await_draw_command(number)
            if action == "terminate":
                print("Round terminated. Remaining winners of this prize are skipped.")
                break

            print(f"Currently drawing the {ordinal(number)} winner...")
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible candidates remain for this prize. Round ends early.")
                break

            self.result_manager.add_winner(user, prize)
            round_winners.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        lottery.record_round_result(prize, round_winners)

        print(f"\nResults of this round ({prize.name}):")
        if not round_winners:
            print("  (no winners)")
        for position, user in enumerate(round_winners, start=1):
            print(f"  {position}. {user.name} ({user.department})")

    def await_draw_command(self, number: int) -> str:
        """Wait for the operator before a draw. Returns 'draw' or 'terminate'.

        Commands:
          Enter      - draw the next winner
          pause      - interrupt the lottery until 'continue' is typed
          continue   - resume the lottery (only while paused)
          terminate  - end the current round and skip to the next one
        """
        while True:
            command = ask(
                f"Press Enter to draw the {ordinal(number)} winner, "
                "or type 'pause' / 'terminate': "
            ).lower()
            if command == "":
                return "draw"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    paused_command = ask("(paused) > ").lower()
                    if paused_command == "continue":
                        print("Lottery resumed.")
                        return "draw"
                    if paused_command == "terminate":
                        return "terminate"
                    print("Unknown command while paused. Use 'continue' or 'terminate'.")
            print("Unknown command. Use Enter, 'pause', or 'terminate'.")

    # ------------------------------------------------------------ results
    def show_final_results(self) -> None:
        print(f"\n{SEPARATOR}")
        print("FINAL WINNER LIST (by prize level, then winning order)")
        print(SEPARATOR)
        prizes = self.prize_manager.get_prizes()
        ranked = self.result_manager.get_ranked_prizes(prizes)
        if not any(self.result_manager.get_winners_by_prize(prizes).values()):
            print("No winners were drawn.")
            return
        for prize in ranked:
            winners = self.result_manager.get_winners_by_prize([prize])[prize.name]
            print(f"\n{prize.name} ({len(winners)}/{prize.quantity})")
            if not winners:
                print("  (none)")
            for position, winner in enumerate(winners, start=1):
                print(f"  {position}. {winner.user.name} ({winner.user.department})")

    def export_results(self) -> None:
        if not ask_yes_no("\nExport the winner list to a txt file (CSV format)? (y/n): "):
            return
        _, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> None:
    """Application entry point."""
    try:
        LotteryCli().run()
    except (EOFError, KeyboardInterrupt):
        print("\nLottery interrupted. Exiting.")
