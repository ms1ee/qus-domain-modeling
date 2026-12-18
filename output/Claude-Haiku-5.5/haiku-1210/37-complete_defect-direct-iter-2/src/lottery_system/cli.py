"""Command-line interaction for the lottery system."""

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

SEPARATOR = "=" * 60


def _ask(prompt: str) -> str:
    return input(prompt).strip()


def _ask_int(prompt: str, minimum: int = 1, maximum: int | None = None) -> int:
    while True:
        raw = _ask(prompt)
        try:
            value = int(raw)
        except ValueError:
            print("Please enter a valid integer.")
            continue
        if value < minimum or (maximum is not None and value > maximum):
            upper = f" and {maximum}" if maximum is not None else ""
            print(f"Please enter a number between {minimum}{upper}.")
            continue
        return value


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive command-line controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []

    # ----- main loop ----------------------------------------------------
    def run(self) -> None:
        print(SEPARATOR)
        print("Company Team Building Smart Lottery System")
        print(SEPARATOR)
        while True:
            self._print_main_menu()
            choice = _ask("Select an option: ")
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
                self._accept_list(users, errors)
            elif choice == "2":
                self._upload_custom_list()
            elif choice == "3":
                self._show_groups()
            elif choice == "4":
                self._prize_menu()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "6":
                self._start_lottery()
            elif choice == "7":
                success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
                print(message)
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    def _print_main_menu(self) -> None:
        print("\nMain Menu")
        print(" 1. Load built-in default team building list")
        print(" 2. Upload custom txt list (Name,Department Group)")
        print(" 3. View department groups and counts")
        print(" 4. Prize library")
        print(" 5. Reorder prizes")
        print(" 6. Start lottery")
        print(" 7. Export winner list")
        print(" 0. Exit")

    # ----- list management ----------------------------------------------
    def _upload_custom_list(self) -> None:
        path = _ask("Enter the path of the txt file (blank to cancel): ")
        if not path:
            print("Upload cancelled.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        self._accept_list(users, errors)

    def _accept_list(self, users, errors) -> bool:
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self.users = valid
            print(f"Loaded {len(valid)} people.")
            return True

        self._report_issues(errors, duplicates)
        if not valid:
            print("No valid entries found. Upload terminated.")
            return False
        choice = _ask(
            "Enter 1 to remove invalid/duplicate entries and keep the valid ones, "
            "or 2 to terminate the upload: "
        )
        if choice != "1":
            print("Upload terminated; previous list kept.")
            return False
        self.users = valid
        print(f"Loaded {len(valid)} valid people (invalid/duplicate entries removed).")
        return True

    @staticmethod
    def _report_issues(errors, duplicates) -> None:
        if errors:
            print("Format problems found:")
            for error in errors:
                print(f"  - {error}")
        if duplicates:
            print("Duplicate names found (later occurrences ignored):")
            for user in duplicates:
                print(f"  - Duplicate: {user.name} ({user.department})")

    def _show_groups(self) -> None:
        if not self.users:
            print("No list loaded yet. Please load a list first.")
            return
        info = self.list_manager.get_group_info(self.users)
        print(f"Valid groups: {len(info)} | Total people: {len(self.users)}")
        for department in sorted(info):
            print(f"  {department}: {info[department]}")

    # ----- prize management ---------------------------------------------
    def _prize_menu(self) -> None:
        while True:
            print("\nPrize Library")
            print(" 1. View prizes")
            print(" 2. Load preset prizes")
            print(" 3. Add custom prize")
            print(" 4. Set avoid groups for a prize")
            print(" 0. Back")
            choice = _ask("Select an option: ")
            if choice == "1":
                self._show_prizes()
            elif choice == "2":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    print("Some preset prizes could not be loaded:")
                    for error in errors:
                        print(f"  - {error}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "3":
                self._add_custom_prize()
            elif choice == "4":
                self._set_avoid_groups()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for index, prize in enumerate(prizes, 1):
            avoid = ", ".join(prize.avoid_groups) or "none"
            drawer = prize.associated_drawer or "-"
            print(f"{index}. {prize.name} | quantity: {prize.quantity} | "
                  f"drawer: {drawer} | avoid groups: {avoid}")

    def _add_custom_prize(self) -> None:
        name = _ask("Prize name: ")
        quantity = _ask_int("Quantity: ")
        groups_raw = _ask("Avoid groups (comma-separated, blank for none): ")
        drawer = _ask("Associated lottery person (blank for none): ")
        groups = groups_raw.split(",") if groups_raw else []
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer or None)
            print(f"Prize added: {prize.name}")
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        index = _ask_int("Prize number: ", 1, len(prizes))
        groups_raw = _ask("Avoid groups (comma-separated, blank for none): ")
        groups = groups_raw.split(",") if groups_raw else []
        if self.prize_manager.set_avoid_groups(prizes[index - 1].name, groups):
            print("Avoid groups updated.")
        else:
            print("Failed to update avoid groups.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are required to reorder.")
            return
        self._show_prizes()
        raw = _ask(f"Enter the new order as serial numbers (1-{len(prizes)}) separated by spaces: ")
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
        else:
            print("Invalid order: each serial number must be used exactly once.")

    # ----- lottery process ----------------------------------------------
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        lottery = LotteryManager(self.users)
        self.result_manager.clear()
        total = len(prizes)
        print(SEPARATOR)
        print(f"Lottery started: {total} round(s).")
        for index, prize in enumerate(prizes, 1):
            self._run_round(lottery, prize, index, total)
            if index < total:
                _ask("Press Enter to start the next round...")
        self._show_final_results(prizes)

    def _run_round(self, lottery: LotteryManager, prize, index: int, total: int) -> None:
        print(SEPARATOR)
        print(f"Round {index}/{total}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Associated drawer: {prize.associated_drawer or 'Not specified'}")
        print(f"Rules: {lottery.describe_rules(prize)}")
        print(SEPARATOR)

        round_winners: list[User] = []
        for n in range(1, prize.quantity + 1):
            print(f"Currently drawing the {_ordinal(n)} winner...")
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible candidates remain for this prize; round ends early.")
                break
            round_winners.append(user)
            self.result_manager.add_winner(user, prize)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

            if n < prize.quantity:
                if self._await_command() == "terminate":
                    print("Round terminated manually.")
                    break

        lottery.finish_round(prize, round_winners)

        print(f"\nRound {index} results ({len(round_winners)}/{prize.quantity} drawn):")
        if not round_winners:
            print("  No winners")
        for position, user in enumerate(round_winners, 1):
            print(f"  {position}. {user.name} ({user.department})")

    def _await_command(self) -> str:
        """Control point between draws. Returns 'next' or 'terminate'."""
        while True:
            command = _ask("Press Enter to draw next, or type 'pause' / 'terminate': ").lower()
            if command in ("", "next", "continue"):
                return "next"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery paused.")
                while True:
                    resume = _ask("Type 'continue' to resume or 'terminate' to end this round: ").lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        return "next"
                    if resume == "terminate":
                        return "terminate"
                    print("Unknown command.")
            print("Unknown command.")

    def _show_final_results(self, prizes) -> None:
        print(SEPARATOR)
        print("Lottery complete! Complete winner list:")
        by_prize = self.result_manager.get_winners_by_prize(prizes)
        for prize in prizes:
            winners = by_prize.get(prize.name, [])
            print(f"\n{prize.name} ({len(winners)}/{prize.quantity})")
            if not winners:
                print("  No winners")
            for position, winner in enumerate(winners, 1):
                print(f"  {position}. {winner.user.name} ({winner.user.department})")


def main() -> None:
    try:
        LotteryCLI().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
