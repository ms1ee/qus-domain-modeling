"""Command-line interface for the lottery system."""

from __future__ import annotations

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def _ask(prompt: str) -> str:
    return input(prompt).strip()


def _ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def _parse_names(text: str) -> list[str]:
    return [part.strip() for part in text.split(",") if part.strip()]


class LotteryCLI:
    """Interactive command-line controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.results: ResultManager | None = None
        self.last_prizes: list[Prize] = []

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        print("=" * 60)
        print("Company Team Building - Smart Lottery System")
        print("=" * 60)
        while True:
            self._print_main_menu()
            choice = _ask("Select an option: ")
            if choice == "1":
                self._participant_menu()
            elif choice == "2":
                self._show_groups()
            elif choice == "3":
                self._prize_menu()
            elif choice == "4":
                self._start_lottery()
            elif choice == "5":
                self._export_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    @staticmethod
    def _print_main_menu() -> None:
        print("\n--- Main Menu ---")
        print("1. Load participant list")
        print("2. View department groups")
        print("3. Prize configuration")
        print("4. Start lottery")
        print("5. Export winner list")
        print("0. Exit")

    # ------------------------------------------------------------------ #
    # Participant list
    # ------------------------------------------------------------------ #
    def _participant_menu(self) -> None:
        print("\n1. Load built-in default list")
        print("2. Upload custom txt list (format: Name,Department per line)")
        print("0. Back")
        choice = _ask("Select: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = _ask("Enter the path of the txt file: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        final_users = self._verify_list(users, errors)
        if final_users is None:
            return
        if not final_users:
            print("No valid participants loaded. Previous list kept.")
            return
        self.users = final_users
        print(f"Loaded {len(self.users)} valid participants.")
        self._show_groups()

    def _verify_list(self, users: list[User], errors: list[str]) -> list[User] | None:
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            return valid

        print("\nList verification found issues:")
        for error in errors:
            print(f"  - {error}")
        for duplicate in duplicates:
            print(
                f"  - Duplicate Name: '{duplicate.name}' ({duplicate.department}) "
                "is already in the list"
            )
        print(f"Valid participants: {len(valid)}")
        if not valid:
            print("No valid participants remain.")
            return None

        while True:
            command = _ask(
                "Type 'remove' to discard invalid/duplicate data and keep valid entries, "
                "or 'terminate' to abort the upload: "
            ).lower()
            if command == "remove":
                return valid
            if command == "terminate":
                print("Upload terminated. Previous list kept.")
                return None
            print("Please type 'remove' or 'terminate'.")

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for department in sorted(info):
            print(f"  {department}: {info[department]} people")

    # ------------------------------------------------------------------ #
    # Prize configuration
    # ------------------------------------------------------------------ #
    def _prize_menu(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            print("1. Load default prizes")
            print("2. Add custom prize")
            print("3. View prizes")
            print("4. Reorder prizes")
            print("0. Back")
            choice = _ask("Select: ")
            if choice == "1":
                for error in self.prize_manager.load_default_prizes():
                    print(f"  - {error}")
                print("Default prizes loaded.")
            elif choice == "2":
                self._add_prize()
            elif choice == "3":
                self._view_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _add_prize(self) -> None:
        name = _ask("Prize name: ")
        try:
            quantity = int(_ask("Quantity: "))
        except ValueError:
            print("Quantity must be an integer.")
            return
        groups = _parse_names(
            _ask("Avoidance groups, comma separated (blank for none): ")
        )
        drawer = _ask("Associated lottery person (blank for none): ")
        try:
            prize = self.prize_manager.add_prize(
                name, quantity, groups, drawer or None
            )
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize added: {prize.name}")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize sequence:")
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {prize.associated_drawer or 'none'} | "
                f"avoid groups: {groups}"
            )

    def _reorder_prizes(self) -> None:
        self._view_prizes()
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            return
        raw = _ask(
            "Enter new order as serial numbers separated by spaces (e.g. 2 1 3): "
        )
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._view_prizes()
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # ------------------------------------------------------------------ #
    # Lottery process
    # ------------------------------------------------------------------ #
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Please configure prizes first.")
            return
        if _ask(f"Start lottery with {len(prizes)} round(s)? (y/n): ").lower() != "y":
            return

        self.results = ResultManager()
        self.last_prizes = list(prizes)
        lottery = LotteryManager(self.users)

        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, len(prizes), prize, lottery)

        self._print_final_summary(prizes)
        if _ask("Export winner list now? (y/n): ").lower() == "y":
            self._export_results()

    def _run_round(
        self, index: int, total: int, prize: Prize, lottery: LotteryManager
    ) -> list[User]:
        assert self.results is not None
        print(f"\n==== Round {index}/{total}: {prize.name} ====")
        print(f"Quantity: {prize.quantity} | Lottery person: {prize.associated_drawer or 'none'}")
        print(f"Rules: {lottery.describe_rules(prize)}")
        print("Commands: [Enter] draw next | pause | continue | terminate")

        winners: list[User] = []
        for order in range(1, prize.quantity + 1):
            command = self._await_command()
            if command == "terminate":
                print("Round terminated; remaining draws skipped.")
                break
            print(f"Currently drawing the {_ordinal(order)} winner...")
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize.")
                break
            winners.append(user)
            self.results.add_winner(user, prize)
            print(
                f"Congratulations {user.name} ({user.department}) for winning {prize.name}!"
            )

        lottery.complete_round(prize, winners)

        print(f"--- Round {index} results: {prize.name} ---")
        if winners:
            for position, user in enumerate(winners, start=1):
                print(f"  {position}. {user.name} ({user.department})")
        else:
            print("  (no winners)")
        return winners

    @staticmethod
    def _await_command() -> str:
        while True:
            command = _ask("> ").lower()
            if command == "":
                return "draw"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    reply = _ask("(paused) > ").lower()
                    if reply == "continue":
                        print("Lottery resumed.")
                        break
                    if reply == "terminate":
                        return "terminate"
                    print("Please type 'continue' or 'terminate'.")
                continue
            if command == "continue":
                print("Lottery is not paused.")
                continue
            print("Unknown command. Use Enter, pause, continue or terminate.")

    def _print_final_summary(self, prizes: list[Prize]) -> None:
        assert self.results is not None
        grouped = self.results.get_winners_by_prize(prizes)
        print("\n========== Final Winner List ==========")
        for prize_name, winners in grouped.items():
            print(f"{prize_name}:")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  [{winner.draw_order}] {winner.user.name} "
                    f"({winner.user.department})"
                )

    def _export_results(self) -> None:
        if self.results is None or not self.last_prizes:
            print("No lottery results to export yet.")
            return
        _, message = self.results.export_to_csv(self.last_prizes)
        print(message)


def main() -> None:
    """Entry point for the interactive program."""
    cli = LotteryCLI()
    try:
        cli.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
