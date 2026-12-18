"""Command-line interface for the lottery system."""

from __future__ import annotations

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryCLI:
    """Interactive console application."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.results = ResultManager()
        self.users: list[User] = []

    # ----- main loop -------------------------------------------------------
    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 60)
        while True:
            print("\nMain Menu:")
            print("  1. Load participant list")
            print("  2. View department groups")
            print("  3. Prize configuration")
            print("  4. Start lottery")
            print("  5. Export results")
            print("  0. Exit")
            choice = input("Select an option: ").strip()
            if choice == "1":
                self.load_list()
            elif choice == "2":
                self.view_groups()
            elif choice == "3":
                self.prize_menu()
            elif choice == "4":
                self.start_lottery()
            elif choice == "5":
                self.export_results()
            elif choice == "0":
                print("Goodbye!")
                break
            else:
                print("Invalid option, please try again.")

    # ----- list management -------------------------------------------------
    def load_list(self) -> None:
        print("\nList source:")
        print("  1. Built-in default team building list")
        print("  2. Upload custom txt file (format: Name,Department per line)")
        print("  0. Cancel")
        choice = input("Select: ").strip()

        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = input("Enter txt file path: ").strip()
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        valid, duplicates = self.list_manager.validate_users(users)
        problems = list(errors)
        problems.extend(
            f"Duplicate: '{user.name}' ({user.department}) already appears in the list"
            for user in duplicates
        )

        if problems:
            print("\nVerification found the following problems:")
            for problem in problems:
                print(f"  - {problem}")
            print("Type 'remove' to delete invalid/duplicate data and keep the valid entries,")
            print("or 'terminate' to abort the upload.")
            while True:
                command = input("> ").strip().lower()
                if command == "terminate":
                    print("Upload terminated. Participant list unchanged.")
                    return
                if command == "remove":
                    break
                print("Please type 'remove' or 'terminate'.")

        if not valid:
            print("No valid participants found. Participant list unchanged.")
            return

        self.users = valid
        print(f"Loaded {len(valid)} participants.")
        self.view_groups()

    def view_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for index, (department, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {department}: {count} people")

    # ----- prize configuration ---------------------------------------------
    def prize_menu(self) -> None:
        while True:
            print("\nPrize Configuration:")
            print("  1. View prize list")
            print("  2. Add custom prize")
            print("  3. Load default prizes")
            print("  4. Adjust lottery order")
            print("  0. Back")
            choice = input("Select: ").strip()
            if choice == "1":
                self.view_prizes()
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.load_default_prizes()
            elif choice == "4":
                self.adjust_order()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nLottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) or "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Avoid groups: {groups} | Lottery person: {drawer}"
            )

    def add_custom_prize(self) -> None:
        name = input("Prize name: ").strip()
        quantity_text = input("Quantity: ").strip()
        if not quantity_text.isdigit() or int(quantity_text) < 1:
            print("Quantity must be a positive integer.")
            return
        quantity = int(quantity_text)

        groups = list(self.list_manager.get_group_info(self.users).keys()) if self.users else []
        if groups:
            print("Available groups:")
            for index, group in enumerate(groups, start=1):
                print(f"  {index}. {group}")
        raw_groups = input(
            "Groups to avoid (comma-separated names or numbers, blank for none): "
        ).strip()
        avoid_groups: list[str] = []
        for token in [item.strip() for item in raw_groups.split(",") if item.strip()]:
            if token.isdigit() and 1 <= int(token) <= len(groups):
                avoid_groups.append(groups[int(token) - 1])
            else:
                avoid_groups.append(token)

        drawer = input("Associated lottery person (blank for none): ").strip() or None
        try:
            self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")
            return
        print(f"Prize '{name}' added.")

    def load_default_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        if errors:
            for error in errors:
                print(f"  - {error}")
        else:
            print("Default prizes loaded.")

    def adjust_order(self) -> None:
        self.view_prizes()
        if not self.prize_manager.get_prizes():
            return
        text = input(
            "Enter new order as serial numbers separated by spaces (e.g. 2 1 3), blank to cancel: "
        ).strip()
        if not text:
            return
        try:
            order = [int(item) for item in text.split()]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery order updated.")
            self.view_prizes()
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # ----- lottery process -------------------------------------------------
    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Please add prizes first.")
            return
        confirm = input("Start the lottery now? (y/n): ").strip().lower()
        if confirm != "y":
            print("Lottery cancelled.")
            return

        self.results = ResultManager()
        lottery = LotteryManager(self.users)
        total = len(prizes)
        print("\nLottery started!")
        for index, prize in enumerate(prizes, start=1):
            round_winners = self._run_round(lottery, prize, index, total)
            lottery.finish_round(prize, round_winners)
            if round_winners:
                print(f"\nRound {index} results:")
                for position, user in enumerate(round_winners, start=1):
                    print(f"  {position}. {user.name} ({user.department})")
            else:
                print(f"\nRound {index} produced no winners.")
        print("\nAll rounds completed.")
        self._print_summary()

    def _describe_rules(self, prize: Prize, lottery: LotteryManager) -> str:
        parts = ["previous winners are excluded"]
        drawer = prize.associated_drawer
        if drawer and drawer.strip().lower() == "li bin":
            parts.append("relaxed rules: avoidance groups are not applied")
        elif prize.avoid_groups:
            parts.append(f"avoiding groups: {', '.join(prize.avoid_groups)}")
        if lottery.is_protection_active(prize):
            parts.append("Cheng Ru Group protection active: only Cheng Ru Group members are eligible")
        if drawer:
            parts.append(f"lottery person: {drawer}")
        return "; ".join(parts)

    def _await_action(self, position: int) -> str:
        """Returns 'draw' or 'terminate'."""
        while True:
            command = input(
                f"Press Enter to draw the {ordinal(position)} winner "
                "(or type 'pause' / 'terminate'): "
            ).strip().lower()
            if command == "":
                return "draw"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = input("paused> ").strip().lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        break
                    if resume == "terminate":
                        return "terminate"
                    print("Unknown command. Type 'continue' or 'terminate'.")
                continue
            print("Unknown command. Press Enter to draw, or type 'pause' or 'terminate'.")

    def _run_round(
        self, lottery: LotteryManager, prize: Prize, index: int, total: int
    ) -> list[User]:
        print(f"\n===== Round {index}/{total}: {prize.name} =====")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {self._describe_rules(prize, lottery)}")

        winners: list[User] = []
        for position in range(1, prize.quantity + 1):
            action = self._await_action(position)
            if action == "terminate":
                print("Round terminated. Skipping to the next round.")
                break
            print(f"Currently drawing the {ordinal(position)} winner...")
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            winners.append(user)
            self.results.add_winner(user, prize)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
        return winners

    def _print_summary(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.results.get_winners_by_prize(prizes)
        print("\n===== Final Winner List =====")
        for prize_name, winners in grouped.items():
            print(f"[{prize_name}]")
            if not winners:
                print("  (no winners)")
            for position, winner in enumerate(winners, start=1):
                print(f"  {position}. {winner.user.name} ({winner.user.department})")

    # ----- export ----------------------------------------------------------
    def export_results(self) -> None:
        success, message = self.results.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> None:
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting lottery system.")
