"""Command-line interface for the team building lottery."""

import time

from lottery_system.models import User, Prize, normalize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

DRAW_DELAY_SECONDS = 0.6
SEPARATOR = "=" * 64


def ask(prompt: str = "") -> str:
    """Read a line of input; exit cleanly when input is closed."""
    try:
        return input(prompt)
    except EOFError:
        print()
        raise SystemExit(0)


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemCLI:
    """Interactive controller wiring services together."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.last_prizes: list[Prize] = []
        self.last_results: ResultManager | None = None

    # ----- main loop -------------------------------------------------------

    def run(self) -> None:
        print(SEPARATOR)
        print("Company Team Building Event - Smart Lottery System")
        print(SEPARATOR)
        while True:
            self._print_main_menu()
            choice = ask("Select an option: ").strip()
            if choice == "1":
                self.load_default_list()
            elif choice == "2":
                self.upload_custom_list()
            elif choice == "3":
                self.show_groups()
            elif choice == "4":
                self.prize_menu()
            elif choice == "5":
                self.start_lottery()
            elif choice == "6":
                self.export_last_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    @staticmethod
    def _print_main_menu() -> None:
        print()
        print("--- Main Menu ---")
        print("1. Load built-in default team building list")
        print("2. Upload custom txt list")
        print("3. View department groups and member counts")
        print("4. Prize configuration")
        print("5. Start lottery")
        print("6. Export last winner list")
        print("0. Exit")

    # ----- list management -------------------------------------------------

    def load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._verify_and_accept(users, errors)

    def upload_custom_list(self) -> None:
        path = ask("Enter the path of the txt list (blank to cancel): ").strip()
        if not path:
            return
        users, errors = self.list_manager.load_custom_list(path)
        if not users and errors:
            print("The list could not be loaded:")
            for error in errors:
                print(f"  - {error}")
            return
        self._verify_and_accept(users, errors)

    def _verify_and_accept(self, users: list[User], errors: list[str]) -> bool:
        """Verify loaded data; prompt for handling when problems exist."""
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self.users = valid
            print(f"Loaded {len(valid)} participants successfully.")
            return True

        print("Data verification found problems:")
        for error in errors:
            print(f"  - {error}")
        for user in duplicates:
            print(f"  - Duplicate Entry: {user.name} ({user.department}) - name already exists")
        print(f"Valid entries available: {len(valid)}")

        while True:
            print("1. Remove invalid data and import valid entries")
            print("2. Manually remove entries by name, then import")
            print("3. Terminate upload")
            choice = ask("Select an option: ").strip()
            if choice == "1":
                self.users = valid
                print(f"Imported {len(valid)} valid participants.")
                return True
            if choice == "2":
                raw = ask("Enter names to remove (comma separated): ")
                remove = {normalize(name) for name in raw.split(",") if name.strip()}
                remaining = [user for user in valid if normalize(user.name) not in remove]
                self.users = remaining
                print(f"Imported {len(remaining)} participants after manual removal.")
                return True
            if choice == "3":
                print("Upload terminated. No changes were made.")
                return False
            print("Invalid option, please try again.")

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded yet.")
            return
        print("Current valid department groups:")
        for department, count in self.list_manager.get_group_info(self.users).items():
            print(f"  {department}: {count} people")

    # ----- prize configuration --------------------------------------------

    def prize_menu(self) -> None:
        while True:
            print()
            print("--- Prize Configuration ---")
            self._show_prizes()
            print("1. Add custom prize")
            print("2. Load preset prizes")
            print("3. Reorder lottery sequence")
            print("0. Back to main menu")
            choice = ask("Select an option: ").strip()
            if choice == "1":
                self.add_prize()
            elif choice == "2":
                self.load_preset_prizes()
            elif choice == "3":
                self.reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("  (no prizes configured)")
            return
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) or "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Avoid groups: {groups} | Lottery person: {drawer}"
            )

    def add_prize(self) -> None:
        name = ask("Prize name: ").strip()
        if not name:
            print("Prize name must not be empty.")
            return
        quantity = self._ask_positive_int("Prize quantity: ")
        if quantity is None:
            return
        departments = list(self.list_manager.get_group_info(self.users).keys())
        if departments:
            print("Available groups: " + ", ".join(departments))
        raw_groups = ask("Avoid groups (comma separated, blank for none): ")
        groups = [group.strip() for group in raw_groups.split(",") if group.strip()]
        drawer = ask("Associated lottery person (blank for none): ").strip() or None
        if drawer and self.users and not any(normalize(u.name) == normalize(drawer) for u in self.users):
            print(f"Warning: '{drawer}' is not in the loaded participant list.")
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")

    def load_preset_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        if errors:
            print("Some preset prizes could not be loaded:")
            for error in errors:
                print(f"  - {error}")
        else:
            print("Preset prizes loaded.")

    def reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes to reorder.")
            return
        raw = ask("Enter new order as serial numbers separated by spaces: ")
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            print("Invalid input: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
        else:
            print(f"Invalid order: provide each serial number from 1 to {len(prizes)} exactly once.")

    @staticmethod
    def _ask_positive_int(prompt: str) -> int | None:
        raw = ask(prompt).strip()
        try:
            value = int(raw)
        except ValueError:
            print("Quantity must be an integer.")
            return None
        if value <= 0:
            print("Quantity must be greater than zero.")
            return None
        return value

    # ----- lottery process -------------------------------------------------

    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return

        confirm = ask("Start the lottery now? (y/n): ").strip().lower()
        if confirm != "y":
            print("Lottery cancelled.")
            return

        lottery = LotteryManager(self.users)
        results = ResultManager()
        print(SEPARATOR)
        print("The lottery begins!")
        print("Commands during a round: Enter = continue, 'pause' = interrupt, "
              "'terminate' = end this round and skip.")

        for index, prize in enumerate(prizes, start=1):
            print(SEPARATOR)
            print(f"Round {index}/{len(prizes)}: {prize.name}")
            print(f"Quantity: {prize.quantity}")
            print(f"Rules: {lottery.describe_rules(prize)}")
            round_winners = self._run_round(prize, lottery, results)
            lottery.record_round_result(prize, round_winners)
            print(f"Round results ({len(round_winners)}/{prize.quantity} drawn):")
            if not round_winners:
                print("  (no winners)")
            for user in round_winners:
                print(f"  - {user.name} ({user.department})")

        self.last_prizes = list(prizes)
        self.last_results = results
        print(SEPARATOR)
        self._print_summary(prizes, results)
        if ask("Export the winner list now? (y/n): ").strip().lower() == "y":
            self._do_export(prizes, results)

    def _run_round(self, prize: Prize, lottery: LotteryManager, results: ResultManager) -> list[User]:
        winners: list[User] = []
        for number in range(1, prize.quantity + 1):
            print(f"Currently drawing the {ordinal(number)} winner...")
            time.sleep(DRAW_DELAY_SECONDS)
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible candidates remain for this round. The round ends early.")
                break
            results.add_winner(user, prize)
            winners.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
            if number == prize.quantity:
                break
            if not self._after_winner():
                print("Round terminated by operator. Skipping to the next round.")
                break
        return winners

    @staticmethod
    def _after_winner() -> bool:
        """Handle in-round commands. Returns True to keep drawing, False to end the round."""
        paused = False
        while True:
            if paused:
                prompt = "[PAUSED] Type 'continue' to resume or 'terminate' to skip: "
            else:
                prompt = "Press Enter to continue, 'pause' to interrupt, or 'terminate' to skip: "
            command = ask(prompt).strip().lower()
            if paused:
                if command == "continue":
                    print("Lottery resumed.")
                    return True
                if command == "terminate":
                    return False
                print("The lottery is paused. Type 'continue' or 'terminate'.")
            else:
                if command in ("", "continue"):
                    return True
                if command == "terminate":
                    return False
                if command == "pause":
                    paused = True
                    print("Lottery paused.")
                else:
                    print("Unknown command.")

    # ----- results ---------------------------------------------------------

    def _print_summary(self, prizes: list[Prize], results: ResultManager) -> None:
        print("FINAL WINNER LIST (by prize level, high to low)")
        for prize_name, winners in results.get_winners_by_prize(prizes).items():
            print()
            print(f"[{prize_name}]")
            if not winners:
                print("  (no winners)")
            for position, winner in enumerate(winners, start=1):
                print(
                    f"  {position}. {winner.user.name} ({winner.user.department})"
                )

    def export_last_results(self) -> None:
        if self.last_results is None:
            print("No lottery results available yet.")
            return
        self._do_export(self.last_prizes, self.last_results)

    @staticmethod
    def _do_export(prizes: list[Prize], results: ResultManager) -> None:
        success, message = results.export_to_csv(prizes)
        print(message)


def main() -> None:
    try:
        LotterySystemCLI().run()
    except KeyboardInterrupt:
        print("\nLottery system closed.")
