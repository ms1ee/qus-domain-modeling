"""Command-line interface for the lottery system."""

import os
import time

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

DRAW_DELAY_SECONDS = 0.5

MENU_TEXT = """
==== Company Team Building Smart Lottery System ====
1. Load default participant list
2. Upload custom participant list (txt)
3. View department groups
4. Prize configuration
5. Start lottery
6. View winner list
7. Export winner list (txt/CSV)
0. Exit
"""

PRIZE_MENU_TEXT = """
---- Prize Configuration ----
1. Load default prize library
2. Add custom prize
3. Set avoidance groups for a prize
4. Reorder lottery sequence
0. Back
"""


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive console application."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ----- helpers ------------------------------------------------------
    def _ask(self, prompt: str = "") -> str:
        return input(prompt).strip()

    def run(self) -> None:
        print("Welcome to the Team Building Smart Lottery System.")
        handlers = {
            "1": self.load_default_participants,
            "2": self.upload_custom_participants,
            "3": self.show_groups,
            "4": self.prize_menu,
            "5": self.start_lottery,
            "6": self.show_results,
            "7": self.export_results,
        }
        while True:
            print(MENU_TEXT)
            choice = self._ask("Select an option: ")
            if choice == "0":
                print("Goodbye!")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    # ----- participant list --------------------------------------------
    def load_default_participants(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._review_and_apply_users(users, errors)

    def upload_custom_participants(self) -> None:
        path = self._ask("Enter the path of the txt file (each line: Name,Department Group): ")
        path = path.strip('"').strip("'")
        if not path:
            print("Upload cancelled.")
            return
        if not os.path.isfile(path):
            print(f"File not found: {path}")
            return
        users, errors = self.list_manager.load_custom_list(path)
        self._review_and_apply_users(users, errors)

    def _review_and_apply_users(self, users: list[User], errors: list[str]) -> None:
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self.users = valid
            print(f"Loaded {len(valid)} participants successfully.")
            return

        print("Data problems detected:")
        for error in errors:
            print(f"  - {error}")
        for dup in duplicates:
            print(f"  - Duplicate name: {dup.name} ({dup.department})")
        print(f"Valid participants: {len(valid)}")
        print("Options:")
        print("  1) Remove invalid data (format errors and duplicates) and keep the rest")
        print("  2) Manually remove specific names")
        print("  3) Terminate upload (keep the previous list)")

        while True:
            choice = self._ask("Select an option: ")
            if choice == "1":
                self.users = valid
                print(f"Invalid data removed. Loaded {len(valid)} participants.")
                return
            if choice == "2":
                raw = self._ask("Enter names to remove (comma-separated): ")
                to_remove = {n.strip().casefold() for n in raw.split(",") if n.strip()}
                remaining = [u for u in valid if u.name.strip().casefold() not in to_remove]
                removed = len(valid) - len(remaining)
                self.users = remaining
                print(f"Removed {removed} participant(s). {len(remaining)} participants remain.")
                return
            if choice == "3":
                print("Upload terminated. The previous list is unchanged.")
                return
            print("Invalid choice, please try again.")

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print(f"Valid department groups ({len(info)}):")
        for department, count in info.items():
            print(f"  {department}: {count} people")
        print(f"Total participants: {len(self.users)}")

    # ----- prizes ------------------------------------------------------
    def prize_menu(self) -> None:
        while True:
            self._show_prizes()
            print(PRIZE_MENU_TEXT)
            choice = self._ask("Select an option: ")
            if choice == "0":
                return
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(f"  - {error}")
                else:
                    print("Default prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._edit_avoid_groups()
            elif choice == "4":
                self._reorder_prizes()
            else:
                print("Invalid option, please try again.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        print("\nCurrent prize sequence:")
        if not prizes:
            print("  No prizes configured.")
            return
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "None"
            groups = ", ".join(prize.avoid_groups) or "None"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Drawer: {drawer} | Avoid groups: {groups}"
            )

    def _select_groups(self) -> list[str]:
        groups = list(self.list_manager.get_group_info(self.users).keys()) if self.users else []
        if not groups:
            raw = self._ask("Enter avoidance group names separated by commas (blank for none): ")
            return [token.strip() for token in raw.split(",") if token.strip()]

        print("Available department groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        raw = self._ask("Enter group numbers separated by commas (blank for none): ")
        selected: list[str] = []
        for token in raw.split(","):
            token = token.strip()
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(groups):
                group = groups[int(token) - 1]
                if group not in selected:
                    selected.append(group)
            else:
                print(f"Ignored invalid selection: {token}")
        return selected

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            print("Cancelled: prize name is empty.")
            return
        quantity_raw = self._ask("Quantity: ")
        if not quantity_raw.isdigit() or int(quantity_raw) < 1:
            print("Invalid quantity. It must be a positive integer.")
            return
        drawer = self._ask("Associated lottery person (blank for none): ") or None
        groups = self._select_groups()
        try:
            self.prize_manager.add_prize(name, int(quantity_raw), groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")

    def _edit_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        raw = self._ask("Enter the prize number to edit: ")
        if not raw.isdigit() or not (1 <= int(raw) <= len(prizes)):
            print("Invalid prize number.")
            return
        index = int(raw) - 1
        groups = self._select_groups()
        self.prize_manager.set_avoid_groups(index, groups)
        print(f"Avoidance groups updated for '{prizes[index].name}'.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        raw = self._ask("Enter new order as serial numbers (e.g. 2 1 3): ")
        tokens = raw.replace(",", " ").split()
        try:
            order = [int(token) for token in tokens]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
        else:
            print("Invalid order: every current serial number must appear exactly once.")

    # ----- lottery -----------------------------------------------------
    def _control_point(self, prompt: str) -> bool:
        """Handle pause/continue/terminate commands. Returns True to keep drawing."""
        while True:
            command = self._ask(prompt).lower()
            if command in ("", "continue"):
                return True
            if command == "terminate":
                return False
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = self._ask("(paused) > ").lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        return True
                    if resume == "terminate":
                        return False
                    print("Unknown command. Type 'continue' or 'terminate'.")
            print("Unknown command. Press Enter to continue, or type 'pause' / 'terminate'.")

    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.result_manager.get_winners():
            answer = self._ask("Existing results will be cleared. Start a new lottery? (y/n): ")
            if answer.lower() not in ("y", "yes"):
                return

        self.result_manager = ResultManager()
        self.lottery = LotteryManager(self.users)

        print("\n=== Lottery started ===")
        print("Sequence:")
        for index, prize in enumerate(prizes, start=1):
            print(f"  {index}. {prize.name}")

        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, len(prizes), prize)

        print("\n=== All lottery rounds completed ===")
        self.show_results()

    def _run_round(self, index: int, total: int, prize) -> None:
        assert self.lottery is not None
        print(f"\n--- Round {index}/{total}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {self.lottery.describe_rule(prize)}")

        pool_size = self.lottery.eligible_count(prize)
        if pool_size == 0:
            print("No eligible candidates for this prize. Round skipped.")
            self.lottery.complete_round(prize, [])
            return

        target = min(prize.quantity, pool_size)
        if target < prize.quantity:
            print(f"Only {pool_size} eligible candidate(s); drawing {target} winner(s).")

        round_winners: list[User] = []
        while len(round_winners) < target:
            if not self._control_point("Press Enter to draw the next winner (or 'pause' / 'terminate'): "):
                print("Round terminated manually.")
                break
            position = len(round_winners) + 1
            print(f"Currently drawing the {ordinal(position)} winner...")
            time.sleep(DRAW_DELAY_SECONDS)
            user = self.lottery.draw_one(prize)
            if user is None:
                print("No eligible candidate left.")
                break
            round_winners.append(user)
            self.result_manager.add_winner(user, prize)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        self.lottery.complete_round(prize, round_winners)

        print(f"Round results for {prize.name}:")
        if not round_winners:
            print("  (no winners)")
        for position, user in enumerate(round_winners, start=1):
            print(f"  {position}. {user.name} ({user.department})")

    def show_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            print("No winners yet.")
            return
        print("\n=== Winner List (prize level high to low) ===")
        for prize_name, winners in grouped.items():
            if not winners:
                continue
            print(f"\n{prize_name}")
            for winner in winners:
                print(
                    f"  {winner.order}. {winner.user.name} ({winner.user.department}) "
                    f"- {winner.won_at}"
                )

    def export_results(self) -> None:
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> None:
    cli = LotteryCLI()
    try:
        cli.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
