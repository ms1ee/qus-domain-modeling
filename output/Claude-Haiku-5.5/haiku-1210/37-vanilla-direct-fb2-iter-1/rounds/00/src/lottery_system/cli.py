"""Command-line interaction for the lottery system."""
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager
from lottery_system.models import User

SEPARATOR = "=" * 64


def ordinal(n: int) -> str:
    """Return the English ordinal form of n (1st, 2nd, 11th, ...)."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def ask(prompt: str) -> str:
    """Read a stripped line of user input."""
    return input(prompt).strip()


def parse_numbers(text: str, upper: int) -> tuple[list[int], list[str]]:
    """Parse '1, 3 5' into unique 1-based numbers within [1, upper].

    Returns (valid numbers in input order, invalid tokens).
    """
    numbers: list[int] = []
    invalid: list[str] = []
    for token in text.replace(",", " ").split():
        if token.isdigit() and 1 <= int(token) <= upper:
            value = int(token)
            if value not in numbers:
                numbers.append(value)
        else:
            invalid.append(token)
    return numbers, invalid


class LotteryApp:
    """Interactive controller for the whole lottery process."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []

    # ------------------------------------------------------------------
    # Top-level flow
    # ------------------------------------------------------------------
    def run(self) -> int:
        print(SEPARATOR)
        print("Company Team Building Event - Smart Lottery System")
        print(SEPARATOR)

        if not self.setup_user_list():
            print("Goodbye.")
            return 0
        if not self.prize_menu():
            print("Goodbye.")
            return 0

        self.run_lottery()
        self.show_final_results()
        self.offer_export()
        print("Lottery finished. Goodbye.")
        return 0

    # ------------------------------------------------------------------
    # Step 1: participant list
    # ------------------------------------------------------------------
    def setup_user_list(self) -> bool:
        while True:
            print("\n--- Step 1: Load participant list ---")
            print("1. Use built-in default team building list")
            print("2. Upload custom txt list (each line: Name,Department Group)")
            print("0. Exit")
            choice = ask("Select: ")

            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = ask("Enter txt file path: ")
                users, errors = self.list_manager.load_custom_list(path)
            elif choice == "0":
                return False
            else:
                print("Invalid choice, please try again.")
                continue

            verified = self.verify_list(users, errors)
            if verified is None:
                continue

            self.users = verified
            self.show_groups()
            return True

    def verify_list(self, users: list[User], errors: list[str]) -> list[User] | None:
        """Check for format errors and duplicates; let the operator resolve them.

        Returns the cleaned user list, or None if the upload was terminated.
        """
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            print(f"List verified: {len(valid)} participants loaded.")
            return valid

        print("\nIssues found in the list:")
        for error in errors:
            print(f"  - {error}")
        for duplicate in duplicates:
            print(f"  - Duplicate name: {duplicate.name} ({duplicate.department})")
        print(f"Valid participants so far: {len(valid)}")

        while True:
            choice = ask(
                "[r] remove invalid/duplicate entries and continue, "
                "[m] manually remove entries, [t] terminate upload: "
            ).lower()
            if choice == "t":
                print("Upload terminated.")
                return None
            if choice == "r":
                break
            if choice == "m":
                self._show_users(users)
                numbers, invalid = parse_numbers(
                    ask("Enter entry numbers to remove (e.g. 2,5): "), len(users)
                )
                if invalid:
                    print(f"Ignored invalid input: {' '.join(invalid)}")
                users = [u for i, u in enumerate(users, start=1) if i not in numbers]
                valid, _ = self.list_manager.validate_users(users)
                break
            print("Please enter r, m or t.")

        if not valid:
            print("No valid participants remain. Upload cancelled.")
            return None
        print(f"Cleaned list loaded: {len(valid)} participants.")
        return valid

    def _show_users(self, users: list[User]) -> None:
        print("Current entries:")
        for i, user in enumerate(users, start=1):
            print(f"  {i}. {user.name} ({user.department})")

    def show_groups(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for i, (department, count) in enumerate(info.items(), start=1):
            print(f"  {i}. {department}: {count} people")
        print(f"Total: {len(self.users)} people in {len(info)} groups")

    # ------------------------------------------------------------------
    # Step 2: prize configuration
    # ------------------------------------------------------------------
    def prize_menu(self) -> bool:
        """Configure prizes. Returns True to start the lottery, False to exit."""
        while True:
            print("\n--- Step 2: Prize configuration ---")
            print("1. Load preset prizes")
            print("2. Add custom prize")
            print("3. Set avoidance groups for a prize")
            print("4. Set associated lottery person for a prize")
            print("5. View prize list")
            print("6. Reorder prizes (lottery sequence)")
            print("7. View department groups")
            print("8. Start lottery")
            print("0. Exit")
            choice = ask("Select: ")

            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(f"  - {error}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.configure_avoid_groups()
            elif choice == "4":
                self.configure_drawer()
            elif choice == "5":
                self.show_prizes()
            elif choice == "6":
                self.reorder_prizes()
            elif choice == "7":
                self.show_groups()
            elif choice == "8":
                if not self.prize_manager.get_prizes():
                    print("Please add at least one prize before starting.")
                    continue
                return True
            elif choice == "0":
                return False
            else:
                print("Invalid choice, please try again.")

    def add_custom_prize(self) -> None:
        name = ask("Prize name: ")
        quantity = self._ask_positive_int("Prize quantity: ")
        drawer = ask("Associated lottery person (leave blank for none): ") or None
        print("Select avoidance groups for this prize.")
        groups = self._select_groups()
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize '{name.strip()}' added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def configure_avoid_groups(self) -> None:
        index = self._choose_prize()
        if index is None:
            return
        print("Select new avoidance groups (blank for none).")
        groups = self._select_groups()
        self.prize_manager.set_avoid_groups(index, groups)
        print("Avoidance groups updated.")

    def configure_drawer(self) -> None:
        index = self._choose_prize()
        if index is None:
            return
        drawer = ask("New associated lottery person (blank to clear): ")
        self.prize_manager.set_associated_drawer(index, drawer or None)
        print("Associated lottery person updated.")

    def show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nCurrent prize sequence:")
        for i, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {i}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {drawer} | avoid groups: {groups}"
            )

    def reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.show_prizes()
        text = ask("Enter new order as serial numbers separated by spaces (e.g. 3 1 2): ")
        tokens = text.replace(",", " ").split()
        try:
            order = [int(token) for token in tokens]
        except ValueError:
            print("Invalid input: please enter numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
        else:
            print(
                f"Invalid order: each serial number from 1 to {len(prizes)} "
                "must appear exactly once."
            )

    def _choose_prize(self) -> int | None:
        """Ask the operator to pick a prize; returns a 0-based index or None."""
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return None
        self.show_prizes()
        numbers, _ = parse_numbers(ask("Enter prize serial number: "), len(prizes))
        if not numbers:
            print("Invalid prize number.")
            return None
        return numbers[0] - 1

    def _select_groups(self) -> list[str]:
        groups = list(self.list_manager.get_group_info(self.users).keys())
        for i, group in enumerate(groups, start=1):
            print(f"  {i}. {group}")
        while True:
            numbers, invalid = parse_numbers(
                ask("Enter group numbers (e.g. 1,3), blank for none: "), len(groups)
            )
            if invalid:
                print(f"Invalid group numbers: {' '.join(invalid)}. Try again.")
                continue
            return [groups[number - 1] for number in numbers]

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            text = ask(prompt)
            if text.isdigit() and int(text) > 0:
                return int(text)
            print("Please enter a positive integer.")

    # ------------------------------------------------------------------
    # Step 3: lottery process
    # ------------------------------------------------------------------
    def run_lottery(self) -> None:
        prizes = self.prize_manager.get_prizes()
        lottery = LotteryManager(self.users)
        total = len(prizes)
        for round_no, prize in enumerate(prizes, start=1):
            self.run_round(round_no, total, prize, lottery)

    def run_round(self, round_no: int, total: int, prize, lottery: LotteryManager) -> None:
        print(f"\n{SEPARATOR}")
        print(f"Round {round_no}/{total}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print("Rules:")
        for rule in lottery.describe_rules(prize):
            print(f"  - {rule}")
        print(SEPARATOR)

        lottery.begin_round(prize)
        round_winners: list[User] = []
        terminated = False

        if lottery.available_count(prize) == 0:
            print("No eligible candidates for this prize. Round skipped.")
        else:
            while len(round_winners) < prize.quantity and not terminated:
                position = len(round_winners) + 1
                command = ask(
                    f"Currently drawing the {ordinal(position)} winner. "
                    "Press Enter to draw, or type pause / terminate: "
                ).lower()

                if command == "":
                    user = lottery.draw_one(prize)
                    if user is None:
                        print("No eligible candidates remain for this prize. Round ends.")
                        break
                    self.result_manager.add_winner(user, prize)
                    round_winners.append(user)
                    print(
                        f"Congratulations {user.name} ({user.department}) "
                        f"for winning {prize.name}!"
                    )
                elif command == "pause":
                    terminated = self._handle_pause()
                elif command == "terminate":
                    terminated = True
                elif command == "continue":
                    print("The lottery is not paused.")
                else:
                    print("Unknown command. Use Enter, 'pause' or 'terminate'.")

        lottery.end_round(prize)
        if terminated:
            print("Round terminated by operator.")

        print(f"\nRound {round_no} results ({prize.name}):")
        if not round_winners:
            print("  (no winners)")
        for i, user in enumerate(round_winners, start=1):
            print(f"  {i}. {user.name} ({user.department})")

    def _handle_pause(self) -> bool:
        """Pause until 'continue' (returns False) or 'terminate' (returns True)."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = ask("[paused] > ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return False
            if command == "terminate":
                return True
            print("While paused, type 'continue' or 'terminate'.")

    # ------------------------------------------------------------------
    # Step 4: results
    # ------------------------------------------------------------------
    def show_final_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        winners_by_prize = self.result_manager.get_winners_by_prize(prizes)
        print(f"\n{SEPARATOR}")
        print("FINAL WINNER LIST (by prize level, then winning order)")
        print(SEPARATOR)
        for prize_name, winners in winners_by_prize.items():
            print(f"\n{prize_name} ({len(winners)} winner(s))")
            if not winners:
                print("  (no winners)")
            for position, winner in enumerate(winners, start=1):
                print(
                    f"  {position}. {winner.user.name} ({winner.user.department}) "
                    f"- {winner.won_at:%H:%M:%S}"
                )

    def offer_export(self) -> None:
        answer = ask("\nExport winner list to file? (y/n): ").lower()
        if answer in ("y", "yes"):
            _, message = self.result_manager.export_to_csv(
                self.prize_manager.get_prizes()
            )
            print(message)


def main() -> int:
    """Run the interactive lottery system. Returns a process exit code."""
    app = LotteryApp()
    try:
        return app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nLottery system interrupted. Exiting.")
        return 1
