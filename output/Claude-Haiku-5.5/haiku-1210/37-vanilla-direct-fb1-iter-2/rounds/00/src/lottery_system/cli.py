"""Command-line interaction for the team building lottery system."""
from __future__ import annotations

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager, describe_rules
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryApp:
    """Interactive, menu-driven application."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ main
    def run(self) -> None:
        print("=" * 60)
        print("Company Team Building - Smart Lottery System")
        print("=" * 60)
        while True:
            self._print_main_menu()
            choice = input("Select an option: ").strip()
            if choice == "1":
                self._load_default_list()
            elif choice == "2":
                self._upload_custom_list()
            elif choice == "3":
                self._view_groups()
            elif choice == "4":
                self._prize_menu()
            elif choice == "5":
                self._start_lottery()
            elif choice == "6":
                self._show_results()
            elif choice == "7":
                self._export_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    @staticmethod
    def _print_main_menu() -> None:
        print("\n--- Main Menu ---")
        print("1. Load built-in default team building list")
        print("2. Upload custom txt list (Name,Department Group)")
        print("3. View department groups")
        print("4. Configure prizes")
        print("5. Start lottery")
        print("6. View results")
        print("7. Export results to txt/CSV")
        print("0. Exit")

    # ------------------------------------------------------------ list input
    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._apply_loaded_list(users, errors)

    def _upload_custom_list(self) -> None:
        path = input("Path to txt file (each line: Name,Department Group): ").strip()
        path = path.strip('"')
        users, errors = self.list_manager.load_custom_list(path)
        self._apply_loaded_list(users, errors)

    def _apply_loaded_list(self, users: list[User], errors: list[str]) -> None:
        if errors:
            print("Problems found in the list:")
            for error in errors:
                print(f"  - {error}")

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names found (only the first occurrence is kept):")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")

        if errors or duplicates:
            print("Enter 'r' to remove invalid/duplicate data and continue,")
            print("or 't' to terminate the upload.")
            while True:
                choice = input("Your choice (r/t): ").strip().lower()
                if choice == "r":
                    break
                if choice == "t":
                    print("Upload terminated. Current list unchanged.")
                    return
                print("Please enter 'r' or 't'.")

        if not valid:
            print("No valid participants found. Upload terminated.")
            return

        self.users = valid
        self.lottery = None
        print(f"Loaded {len(valid)} participants.")
        self._view_groups()

    def _view_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for group, count in info.items():
            print(f"  - {group}: {count} people")
        print(f"Total: {len(self.users)} people")

    # --------------------------------------------------------------- prizes
    def _prize_menu(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            print("1. Load preset prizes")
            print("2. Add custom prize")
            print("3. Set avoidance groups for a prize")
            print("4. Reorder lottery sequence")
            print("5. View prizes")
            print("0. Back to main menu")
            choice = input("Select an option: ").strip()
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(f"  - {error}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._set_avoid_groups()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                self._view_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Lottery sequence:")
        for idx, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "None"
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            print(
                f"  {idx}. {prize.name} | Quantity: {prize.quantity} | "
                f"Person: {drawer} | Avoid groups: {avoid}"
            )

    def _select_groups(self, prompt: str) -> list[str]:
        """Ask the user to choose groups by number or by name."""
        all_groups = list(self.list_manager.get_group_info(self.users).keys()) if self.users else []
        if all_groups:
            print("Available groups:")
            for idx, group in enumerate(all_groups, start=1):
                print(f"  {idx}. {group}")
        raw = input(prompt).strip()
        if not raw:
            return []
        selected: list[str] = []
        for token in raw.split(","):
            token = token.strip()
            if not token:
                continue
            if token.isdigit() and all_groups and 1 <= int(token) <= len(all_groups):
                group = all_groups[int(token) - 1]
            else:
                group = token
            if group not in selected:
                selected.append(group)
        return selected

    def _add_custom_prize(self) -> None:
        name = input("Prize name: ").strip()
        quantity_text = input("Quantity: ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Error: quantity must be an integer.")
            return
        drawer = input("Associated lottery person (blank for none): ").strip() or None
        groups = self._select_groups(
            "Avoidance groups (numbers or names, comma separated, blank for none): "
        )
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print("Prize added.")

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for idx, prize in enumerate(prizes, start=1):
            print(f"  {idx}. {prize.name}")
        raw = input("Select prize number: ").strip()
        if not raw.isdigit() or not (1 <= int(raw) <= len(prizes)):
            print("Invalid prize number.")
            return
        prize = prizes[int(raw) - 1]
        groups = self._select_groups(
            "Avoidance groups (numbers or names, comma separated, blank for none): "
        )
        if self.prize_manager.set_avoid_groups(prize.name, groups):
            print(f"Avoidance groups updated for '{prize.name}'.")
        else:
            print("Failed to update avoidance groups.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._view_prizes()
        raw = input(
            f"Enter the new order as serial numbers separated by spaces (1-{len(prizes)}): "
        ).strip()
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            print("Invalid input: please enter numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
            self._view_prizes()
        else:
            print(f"Invalid order: each number from 1 to {len(prizes)} must appear exactly once.")

    # -------------------------------------------------------------- lottery
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Please configure prizes first.")
            return
        if self.result_manager.has_winners():
            confirm = input("Previous results exist and will be cleared. Continue? (y/n): ")
            if confirm.strip().lower() != "y":
                return
            self.result_manager.clear()

        self.lottery = LotteryManager(self.users)
        total = len(prizes)
        print("\nLottery started!")
        for idx, prize in enumerate(prizes, start=1):
            print("-" * 60)
            print(f"Round {idx}/{total}: {prize.name}")
            print(f"Quantity: {prize.quantity}")
            print(f"Rules: {describe_rules(prize)}")
            print("-" * 60)
            winners = self._run_round(prize)
            print(f"Round {idx} results:")
            if winners:
                for position, user in enumerate(winners, start=1):
                    print(f"  {position}. {user.name} ({user.department})")
            else:
                print("  (no winners in this round)")
            self.lottery.finish_round(prize, winners)
        print("\nLottery finished!")
        self._show_results()

    def _run_round(self, prize: Prize) -> list[User]:
        """Run one prize round with pause / continue / terminate control."""
        assert self.lottery is not None
        winners: list[User] = []
        while len(winners) < prize.quantity:
            order = len(winners) + 1
            command = input(
                f"Drawing winner {order}/{prize.quantity}. Press Enter to draw, "
                "or type 'pause' / 'terminate': "
            ).strip().lower()

            if command == "terminate":
                print("Current round terminated and skipped.")
                break
            if command == "pause":
                print("Lottery paused.")
                if not self._wait_for_resume():
                    break
            elif command not in ("", "continue"):
                print("Unknown command.")
                continue

            print(f"Currently drawing the {_ordinal(order)} winner...")
            user = self.lottery.draw_one(prize)
            if user is None:
                print("No eligible candidates remain for this prize.")
                break
            self.result_manager.add_winner(user, prize)
            winners.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
        return winners

    @staticmethod
    def _wait_for_resume() -> bool:
        """Block while paused. Returns True to resume, False to terminate the round."""
        while True:
            command = input("Type 'continue' to resume or 'terminate' to end this round: ")
            command = command.strip().lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                print("Current round terminated and skipped.")
                return False
            print("Please type 'continue' or 'terminate'.")

    # -------------------------------------------------------------- results
    def _show_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        winners: list[Winner] = self.result_manager.get_sorted_winners(prizes)
        if not winners:
            print("No winners yet.")
            return
        print("\n=== Winner List (by prize level, then winning order) ===")
        for winner in winners:
            print(
                f"{winner.user.name} | {winner.user.department} | "
                f"{winner.prize_name} | {winner.won_at}"
            )

    def _export_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        _, message = self.result_manager.export_to_csv(prizes)
        print(message)


def main() -> None:
    """Application entry point."""
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting lottery system.")
