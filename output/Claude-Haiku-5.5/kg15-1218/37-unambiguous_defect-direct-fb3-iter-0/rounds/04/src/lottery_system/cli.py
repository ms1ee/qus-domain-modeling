"""Command-line interface for the team building lottery system."""

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner


def ordinal(number: int) -> str:
    """Return the English ordinal form of a positive integer (e.g. 1st, 12th)."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemCLI:
    """Interactive command-line controller."""

    MENU = """
========== Team Building Lottery System ==========
 1. Load built-in default team building list
 2. Upload custom txt list
 3. View department groups
 4. Load preset prize library
 5. Add custom prize
 6. View prizes
 7. Reorder prize sequence
 8. Start lottery
 9. View winner summary
10. Export results to txt
 0. Exit
==================================================
"""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ main loop
    def run(self) -> None:
        print("Welcome to the Company Team Building Smart Lottery System.")
        handlers = {
            "1": self._load_default_list,
            "2": self._upload_custom_list,
            "3": self._view_groups,
            "4": self._load_default_prizes,
            "5": self._add_custom_prize,
            "6": self._view_prizes,
            "7": self._reorder_prizes,
            "8": self._start_lottery,
            "9": self._view_summary,
            "10": self._export_results,
        }
        while True:
            print(self.MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye!")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    # ------------------------------------------------------------- list handling
    def _apply_loaded_users(self, users: list[User], errors: list[str]) -> None:
        """Verify a loaded list, let the operator remove invalid data or terminate."""
        valid_users, duplicates = self.list_manager.validate_users(users)

        if not errors and not duplicates:
            self.users = valid_users
            print(f"List loaded successfully: {len(self.users)} participants.")
            return

        print("\nList verification found problems:")
        for error in errors:
            print(f"  - {error}")
        for duplicate in duplicates:
            print(
                f"  - Duplicate Name: '{duplicate.name}' ({duplicate.department}) "
                "was already listed and will be removed"
            )
        print(f"Valid participants: {len(valid_users)}")
        print("Enter 'r' to remove invalid/duplicate data and continue,")
        print("or 't' to terminate the upload.")

        while True:
            choice = input("Your choice (r/t): ").strip().lower()
            if choice == "r":
                if not valid_users:
                    print("No valid participants remain; upload cancelled.")
                    return
                self.users = valid_users
                print(f"Invalid data removed. Loaded {len(self.users)} participants.")
                return
            if choice == "t":
                print("Upload terminated. Previous list kept.")
                return
            print("Please enter 'r' or 't'.")

    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._apply_loaded_users(users, errors)

    def _upload_custom_list(self) -> None:
        print("Custom list format: one participant per line, 'Name,Department'.")
        path = input("Enter the txt file path: ").strip().strip('"').strip("'")
        users, errors = self.list_manager.load_custom_list(path)
        self._apply_loaded_users(users, errors)

    def _view_groups(self) -> None:
        if not self.users:
            print("No participant list loaded yet.")
            return
        group_info = self.list_manager.get_group_info(self.users)
        print("\nCurrent valid department groups:")
        for index, (department, count) in enumerate(group_info.items(), start=1):
            print(f"  {index}. {department}: {count} people")
        print(f"Total participants: {len(self.users)}")

    # ------------------------------------------------------------- prize handling
    def _load_default_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        if errors:
            for error in errors:
                print(error)
        else:
            print("Preset prize library loaded.")

    def _add_custom_prize(self) -> None:
        name = input("Prize name: ").strip()
        try:
            quantity = int(input("Prize quantity: ").strip())
        except ValueError:
            print("Quantity must be an integer.")
            return

        groups = self._select_avoid_groups()

        drawer = input("Associated lottery person (blank for none): ").strip() or None

        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")
            return
        print(f"Prize added: {prize.name} (x{prize.quantity}).")

    def _select_avoid_groups(self) -> list[str]:
        """Let the operator pick multiple avoidance groups by number or name."""
        if not self.users:
            print("No list loaded; you may still type group names to avoid.")
            known_groups: list[str] = []
        else:
            known_groups = list(self.list_manager.get_group_info(self.users).keys())
            print("Available groups:")
            for index, department in enumerate(known_groups, start=1):
                print(f"  {index}. {department}")

        raw = input(
            "Groups to avoid (comma-separated numbers or names, blank for none): "
        ).strip()
        if not raw:
            return []

        selected: list[str] = []
        for token in raw.split(","):
            item = token.strip()
            if not item:
                continue
            if item.isdigit():
                position = int(item)
                if 1 <= position <= len(known_groups):
                    group = known_groups[position - 1]
                else:
                    print(f"Ignored invalid group number: {item}")
                    continue
            else:
                group = item
            if group not in selected:
                selected.append(group)
        return selected

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize library (lottery order):")
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {groups}"
            )

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._view_prizes()
        raw = input(
            "Enter the new sequence as 1-based positions separated by spaces "
            f"(e.g. {' '.join(str(i) for i in range(len(prizes), 0, -1))}): "
        ).strip()
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            print("Invalid input: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
            self._view_prizes()
        else:
            print("Invalid sequence: each position must appear exactly once.")

    # ------------------------------------------------------------ lottery control
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        self.lottery = LotteryManager(self.users)
        print("\nLottery started. Commands: [Enter] draw next | 'pause' | 'terminate' (end this round)")

        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, prize)

        print("\nAll lottery rounds finished.")
        self._print_summary(prizes)

    def _run_round(self, round_no: int, prize) -> None:
        assert self.lottery is not None
        print("\n" + "-" * 50)
        print(f"Round {round_no}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {self.lottery.describe_rules(prize)}")
        print("-" * 50)

        round_winners: list[Winner] = []
        drawn = 0
        while drawn < prize.quantity:
            command = input("[Enter] draw / pause / terminate > ").strip().lower()
            if command == "pause":
                if not self._pause_controller():
                    print(f"Round {round_no} terminated early.")
                    break
            elif command == "terminate":
                print(f"Round {round_no} terminated early.")
                break
            elif command:
                print("Unknown command. Use [Enter], 'pause' or 'terminate'.")
                continue

            print(f"Currently drawing the {ordinal(drawn + 1)} winner...")
            user = self.lottery.draw_one(prize)
            if user is None:
                print("No eligible candidates remain for this prize; round ends.")
                break

            drawn += 1
            winner = self.lottery.result_manager.get_all_winners()[-1]
            round_winners.append(winner)
            print(
                f"Congratulations {user.name} ({user.department}) "
                f"for winning {prize.name}!"
            )

        print(f"\nRound {round_no} results for {prize.name}:")
        if round_winners:
            for winner in round_winners:
                print(
                    f"  {winner.order}. {winner.user.name} ({winner.user.department})"
                )
        else:
            print("  (no winners in this round)")

    def _pause_controller(self) -> bool:
        """Pause until 'continue' (returns True) or 'terminate' (returns False)."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = input("paused > ").strip().lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            print("Please type 'continue' or 'terminate'.")

    # ------------------------------------------------------------ results
    def _current_results(self) -> ResultManager | None:
        if self.lottery is None:
            return None
        return self.lottery.result_manager

    def _print_summary(self, prizes) -> None:
        results = self._current_results()
        if results is None:
            print("No lottery results yet.")
            return
        grouped = results.get_winners_by_prize(prizes)
        print("\n========== Winner Summary ==========")
        for prize_name, winners in grouped.items():
            print(f"\n{prize_name}")
            if not winners:
                print("  (no winners)")
                continue
            for winner in winners:
                print(
                    f"  {winner.order}. {winner.user.name} ({winner.user.department}) "
                    f"- {winner.prize_name}"
                )
        print("====================================")

    def _view_summary(self) -> None:
        self._print_summary(self.prize_manager.get_prizes())

    def _export_results(self) -> None:
        results = self._current_results()
        if results is None:
            print("No lottery results to export yet.")
            return
        success, message = results.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> None:
    """Start the interactive lottery system."""
    cli = LotterySystemCLI()
    try:
        cli.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the lottery system.")
