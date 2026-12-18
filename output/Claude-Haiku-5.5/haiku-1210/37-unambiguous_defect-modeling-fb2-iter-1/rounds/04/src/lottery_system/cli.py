"""Command-line interaction for the lottery system."""
from __future__ import annotations

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, prize_level


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryApp:
    """Interactive controller that drives the whole lottery process."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.group_info: dict[str, int] = {}
        self.lottery: LotteryManager | None = None

    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 60)
        if not self.setup_participants():
            print("Exiting.")
            return
        self.configure_prizes()
        self.run_lottery()
        self.show_summary()
        self.export_results()
        print("Thank you for using the lottery system!")

    # ------------------------------------------------------------------ #
    # Participant list
    # ------------------------------------------------------------------ #
    def setup_participants(self) -> bool:
        while True:
            print("\n--- Participant List ---")
            print("1. Load built-in default list")
            print("2. Upload custom txt list (one 'Name,Department' per line)")
            print("0. Exit")
            choice = self._ask("Select: ")
            if choice == "0":
                return False
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = self._ask("Enter txt file path: ")
                users, errors = self.list_manager.load_custom_list(path)
            else:
                print("Invalid option.")
                continue

            for error in errors:
                print(f"  {error}")
            valid, duplicates = self.list_manager.validate_users(users)
            for dup in duplicates:
                print(f"  Duplicate name ignored: '{dup.name}' ({dup.department})")

            if errors or duplicates:
                print(f"Found {len(errors)} format error(s) and {len(duplicates)} duplicate(s).")
                print("  [r] remove invalid entries and continue")
                print("  [c] cancel upload")
                if self._ask("Select: ").lower() != "r":
                    print("Upload cancelled.")
                    continue

            if not valid:
                print("No valid participants found.")
                continue

            self.users = valid
            self.group_info = self.list_manager.get_group_info(valid)
            print(f"Loaded {len(valid)} participants.")
            self.show_groups()
            return True

    def _group_names(self) -> list[str]:
        return sorted(self.group_info.keys())

    def show_groups(self) -> None:
        print("\nDepartment groups:")
        if not self.group_info:
            print("  (no groups)")
            return
        for index, group in enumerate(self._group_names(), start=1):
            print(f"  {index}. {group}: {self.group_info[group]} people")

    # ------------------------------------------------------------------ #
    # Prize configuration
    # ------------------------------------------------------------------ #
    def configure_prizes(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            self.show_prizes()
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. View department groups")
            print("4. Reorder prizes")
            print("5. Finish configuration and start lottery")
            choice = self._ask("Select: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"  {error}")
                if not errors:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self.add_prize_interactive()
            elif choice == "3":
                self.show_groups()
            elif choice == "4":
                self.reorder_interactive()
            elif choice == "5":
                if not self.prize_manager.get_prizes():
                    print("Please add at least one prize before starting.")
                    continue
                return
            else:
                print("Invalid option.")

    def show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("  (no prizes configured)")
            return
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "None"
            avoid = ", ".join(prize.avoid_groups) or "None"
            print(
                f"  {index}. {prize.name} | Qty: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {avoid}"
            )

    def add_prize_interactive(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            print("Prize name must not be empty.")
            return
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
            if quantity <= 0:
                raise ValueError
        except ValueError:
            print("Quantity must be a positive integer.")
            return

        names = {user.name for user in self.users}
        drawer = self._ask("Associated lottery person (blank for none): ") or None
        if drawer and drawer not in names:
            print(f"  Warning: '{drawer}' is not in the participant list.")

        groups = self._group_names()
        if groups:
            print("Department groups to avoid:")
            for index, group in enumerate(groups, start=1):
                print(f"  {index}. {group}")
        selection = self._ask("Avoid groups (comma-separated numbers, blank for none): ")
        avoid: list[str] = []
        for token in selection.replace(" ", "").split(","):
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(groups):
                group = groups[int(token) - 1]
                if group not in avoid:
                    avoid.append(group)
            else:
                print(f"Invalid group selection: '{token}'.")
                return

        try:
            self.prize_manager.add_prize(name, quantity, avoid, drawer)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print(f"Prize '{name}' added.")

    def reorder_interactive(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are needed to reorder.")
            return
        raw = self._ask("Enter new order as serial numbers (e.g. 2 1 3): ")
        tokens = raw.replace(",", " ").split()
        try:
            order = [int(token) for token in tokens]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
        else:
            print(f"Invalid order. Use each number from 1 to {len(prizes)} exactly once.")

    # ------------------------------------------------------------------ #
    # Lottery process
    # ------------------------------------------------------------------ #
    def run_lottery(self) -> None:
        self.lottery = LotteryManager(self.users)
        print("\n=== Lottery Start ===")
        print("Commands: Enter = draw next winner | 'pause' | 'terminate' (skip current round)")
        for round_no, prize in enumerate(self.prize_manager.get_prizes(), start=1):
            self._run_round(round_no, prize)
        print("\nAll lottery rounds completed.")

    def _run_round(self, round_no: int, prize: Prize) -> None:
        assert self.lottery is not None
        drawer = prize.associated_drawer or "None"
        print(f"\n=== Round {round_no}: {prize.name} ===")
        print(f"Quantity: {prize.quantity} | Lottery person: {drawer}")
        print(f"Rule: {self.lottery.describe_rule(prize)}")

        round_winners: list[User] = []
        drawn = 0
        while drawn < prize.quantity:
            command = self._ask(
                f"[{drawn}/{prize.quantity}] Enter=draw, pause, terminate: "
            ).lower()
            if command == "pause":
                print("Lottery paused.")
                if not self._wait_resume():
                    print(f"Round {round_no} terminated.")
                    break
                print("Lottery resumed.")
            elif command == "terminate":
                print(f"Round {round_no} terminated.")
                break
            elif command:
                print("Unknown command.")
                continue

            print(f"Currently drawing the {ordinal(drawn + 1)} winner...")
            winner = self.lottery.draw_one(prize)
            if winner is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            drawn += 1
            self.result_manager.add_winner(winner, prize)
            round_winners.append(winner)
            print(
                f"Congratulations {winner.name} ({winner.department}) "
                f"for winning {prize.name}!"
            )

        print(f"\nRound {round_no} results ({prize.name}):")
        if round_winners:
            for index, winner in enumerate(round_winners, start=1):
                print(f"  {index}. {winner.name} ({winner.department})")
        else:
            print("  (no winners)")

    def _wait_resume(self) -> bool:
        print("Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = self._ask("> ").lower()
            if command == "continue":
                return True
            if command == "terminate":
                return False
            print("Please type 'continue' or 'terminate'.")

    # ------------------------------------------------------------------ #
    # Results
    # ------------------------------------------------------------------ #
    def _sorted_prizes(self) -> list[Prize]:
        return sorted(self.prize_manager.get_prizes(), key=lambda p: prize_level(p.name))

    def show_summary(self) -> None:
        prizes = self._sorted_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n=== Final Winner List ===")
        any_winner = False
        for prize in prizes:
            winners = grouped.get(prize.name, [])
            if not winners:
                continue
            any_winner = True
            print(f"\n{prize.name}")
            for index, winner in enumerate(winners, start=1):
                print(
                    f"  {index}. {winner.user.name} | {winner.user.department} | {prize.name}"
                )
        if not any_winner:
            print("No winners were drawn.")

    def export_results(self) -> None:
        answer = self._ask("Export winner list to file? [y/n]: ").lower()
        if answer != "y":
            return
        _, message = self.result_manager.export_to_csv(self._sorted_prizes())
        print(message)


def main() -> None:
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Exiting.")
