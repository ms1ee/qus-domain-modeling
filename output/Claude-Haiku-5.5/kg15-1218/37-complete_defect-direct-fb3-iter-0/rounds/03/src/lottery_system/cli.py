"""Command-line interaction for the lottery process."""

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ask(prompt: str) -> str:
    """Read a stripped line of user input."""
    return input(prompt).strip()


def ordinal(number: int) -> str:
    """Return the English ordinal form of a positive integer (1st, 2nd, 11th...)."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryCLI:
    """Interactive controller for the whole lottery workflow."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.groups: list[str] = []
        self.lottery: LotteryManager | None = None

    # ----- top level -----------------------------------------------------

    def run(self) -> None:
        print("=" * 60)
        print("Company Team Building Smart Lottery System")
        print("=" * 60)

        self.users = self._setup_users()
        if not self.users:
            print("No participants loaded. Exiting.")
            return
        self._show_groups()

        self._configure_prizes()
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Exiting.")
            return

        self.lottery = LotteryManager(self.users)
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, prize)

        self._show_summary(prizes)

    # ----- participants --------------------------------------------------

    def _setup_users(self) -> list[User]:
        while True:
            print("\nSelect participant list source:")
            print("  1. Load built-in team building list")
            print("  2. Upload custom txt list (each line: Name,Department Group)")
            print("  0. Exit")
            choice = ask("Your choice: ")
            if choice == "0":
                return []
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = ask("Enter txt file path: ").strip("\"'")
                users, errors = self.list_manager.load_custom_list(path)
            else:
                print("Invalid choice, please try again.")
                continue

            verified = self._verify_users(users, errors)
            if verified:
                print(f"Loaded {len(verified)} valid participants.")
                return verified

    def _verify_users(self, users: list[User], errors: list[str]) -> list[User]:
        """Show problems and let the operator remove invalid data or terminate."""
        if errors:
            print("\nInvalid lines found:")
            for error in errors:
                print(f"  - {error}")

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("\nDuplicate names found (only the first occurrence is kept):")
            for dup in duplicates:
                print(f"  - {dup.name} ({dup.department})")

        if not valid:
            print("No valid participants available.")
            return []

        if not errors and not duplicates:
            return valid

        print("\nOptions:")
        print("  r. Remove invalid and duplicate data and continue")
        print("  q. Terminate upload")
        while True:
            choice = ask("Your choice: ").lower()
            if choice == "r":
                return valid
            if choice == "q":
                print("Upload terminated.")
                return []
            print("Please enter 'r' or 'q'.")

    def _show_groups(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        self.groups = list(info.keys())
        print(f"\nDepartment groups ({len(info)}):")
        for department, count in info.items():
            print(f"  {department}: {count} people")

    # ----- prizes --------------------------------------------------------

    def _configure_prizes(self) -> None:
        while True:
            self._print_prizes()
            print("\nPrize configuration:")
            print("  1. Add custom prize")
            print("  2. Load preset prize library")
            print("  3. Reorder lottery sequence")
            print("  4. Finish configuration and start lottery")
            choice = ask("Your choice: ")
            if choice == "1":
                self._add_prize_interactive()
            elif choice == "2":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(f"  - {error}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "3":
                self._reorder_interactive()
            elif choice == "4":
                if self.prize_manager.get_prizes():
                    return
                print("Please add at least one prize before starting.")
            else:
                print("Invalid choice, please try again.")

    def _print_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        print("\nCurrent lottery sequence:")
        if not prizes:
            print("  (no prizes)")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"avoid groups: {avoid} | lottery person: {drawer}"
            )

    def _add_prize_interactive(self) -> None:
        name = ask("Prize name: ")
        if not name:
            print("Prize name must not be empty.")
            return
        quantity_text = ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be a positive integer.")
            return
        print(f"Available groups: {', '.join(self.groups)}")
        groups_text = ask("Avoidance groups (comma separated, empty for none): ")
        avoid = [g.strip() for g in groups_text.split(",") if g.strip()]
        for group in avoid:
            if group not in self.groups:
                print(f"Warning: group '{group}' is not in the participant list.")
        drawer = ask("Associated lottery person (optional, empty for none): ") or None
        try:
            self.prize_manager.add_prize(name, quantity, avoid, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _reorder_interactive(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("Nothing to reorder.")
            return
        text = ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(item) for item in text.replace(",", " ").split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
        else:
            print("Invalid order: each serial number from 1 to N must appear exactly once.")

    # ----- lottery process -----------------------------------------------

    def _run_round(self, index: int, prize) -> None:
        assert self.lottery is not None
        print("\n" + "-" * 60)
        print(f"Round {index}: {prize.name} | Quantity: {prize.quantity}")
        print(f"Rule: {self.lottery.describe_rule(prize)}")
        print(f"Eligible candidates now: {self.lottery.eligible_count(prize)}")
        print("-" * 60)

        start = ask(f"Press Enter to start round {index}, or type 'terminate' to skip: ").lower()
        if start == "terminate":
            print(f"Round {index} skipped.")
            return

        drawn: list[User] = []
        paused = False
        while len(drawn) < prize.quantity:
            if paused:
                command = ask("[PAUSED] Type 'continue' to resume or 'terminate' to end this round: ").lower()
                if command == "continue":
                    paused = False
                    print("Lottery resumed.")
                elif command == "terminate":
                    print("Round terminated.")
                    break
                else:
                    print("Lottery is paused. Type 'continue' or 'terminate'.")
                continue

            next_no = len(drawn) + 1
            command = ask(
                f"[Enter] draw the {ordinal(next_no)} winner | 'pause' | 'terminate': "
            ).lower()
            if command == "pause":
                paused = True
                print("Lottery paused.")
                continue
            if command == "terminate":
                print("Round terminated.")
                break
            if command == "continue":
                print("Lottery is not paused.")
                continue
            if command != "":
                print("Unknown command.")
                continue

            print(f"Currently drawing the {ordinal(next_no)} winner...")
            user = self.lottery.draw_winner(prize)
            if user is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            drawn.append(user)
            self.result_manager.add_winner(user, prize)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        print(f"\nRound {index} results ({prize.name}):")
        if not drawn:
            print("  (no winners)")
        for position, user in enumerate(drawn, start=1):
            print(f"  {ordinal(position)} winner: {user.name} ({user.department})")

    # ----- summary -------------------------------------------------------

    def _show_summary(self, prizes) -> None:
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n" + "=" * 60)
        print("Final Winner List")
        print("=" * 60)
        for prize in prizes:
            print(f"\n{prize.name}")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  {winner.user.name}, {winner.user.department}, {winner.prize_name}")

        answer = ask("\nExport winner list to txt (CSV format)? [y/N]: ").lower()
        if answer in ("y", "yes"):
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)
        print("Lottery finished. Thank you!")


def main() -> None:
    """Entry point for the command-line lottery system."""
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nLottery system exited.")
