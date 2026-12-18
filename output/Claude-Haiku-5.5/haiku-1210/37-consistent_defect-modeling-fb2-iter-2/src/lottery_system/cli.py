"""Command-line interface for the team building smart lottery system."""
from __future__ import annotations

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import (
    CHENG_RU_GROUP,
    LI_BIN,
    MA_JIAQI,
    LotteryManager,
    same_text,
)
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner

MAIN_MENU = """
========== Team Building Smart Lottery ==========
1. Load participant list
2. View department groups
3. Configure prizes
4. Start lottery
5. Exit
"""

PRIZE_MENU = """
---------- Prize Configuration ----------
1. Load preset prizes
2. Add custom prize
3. View prizes
4. Reorder prizes
0. Back
"""


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def describe_rules(prize: Prize) -> str:
    """Build a human-readable description of the rules applied to a prize."""
    rules: list[str] = []
    drawer = prize.associated_drawer
    if drawer and same_text(drawer, LI_BIN):
        rules.append("only previous winners are excluded (avoidance groups not applied)")
    else:
        rules.append("previous winners are excluded")
        if prize.avoid_groups:
            groups = ", ".join(prize.avoid_groups)
            rules.append(f"members of avoidance groups [{groups}] are drawn only after other members")
    if drawer and same_text(drawer, MA_JIAQI):
        rules.append(
            f"{CHENG_RU_GROUP} protection: if Chen Qixian and Jin Duo both drew "
            f"non-{CHENG_RU_GROUP} winners, only {CHENG_RU_GROUP} members are eligible"
        )
    if drawer:
        rules.insert(0, f"lottery person: {drawer}")
    return "; ".join(rules)


class LotteryCLI:
    """Interactive command-line controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []

    # ----- main loop ---------------------------------------------------
    def run(self) -> None:
        print("Welcome to the Team Building Smart Lottery System.")
        while True:
            print(MAIN_MENU)
            choice = input("Select an option: ").strip()
            if choice == "1":
                self._menu_load_list()
            elif choice == "2":
                self._show_groups()
            elif choice == "3":
                self._menu_prizes()
            elif choice == "4":
                self._start_lottery()
            elif choice == "5":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ----- list management ---------------------------------------------
    def _menu_load_list(self) -> None:
        print("1. Built-in default team building list")
        print("2. Upload custom txt list (format: Name,Department Group)")
        print("0. Back")
        choice = input("Select an option: ").strip()
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
            self._process_loaded_list(users, errors)
        elif choice == "2":
            path = input("Enter the txt file path: ").strip()
            users, errors = self.list_manager.load_custom_list(path)
            self._process_loaded_list(users, errors)

    def _process_loaded_list(self, users: list[User], errors: list[str]) -> None:
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self.users = valid
            print(f"Loaded {len(valid)} participants successfully.")
            return

        print("\nIssues found in the list:")
        for error in errors:
            print(f"  {error}")
        for dup in duplicates:
            print(f"  Duplicate Name: '{dup.name}' ({dup.department})")
        print(f"Valid entries (first occurrence of each name): {len(valid)}")

        while True:
            choice = input(
                "Enter 'r' to remove invalid/duplicate data and keep valid entries, "
                "or 't' to terminate the upload: "
            ).strip().lower()
            if choice == "r":
                self.users = valid
                if valid:
                    print(f"Loaded {len(valid)} participants after removing invalid data.")
                else:
                    print("No valid participants remain.")
                return
            if choice == "t":
                print("Upload terminated. The previous list (if any) is kept.")
                return
            print("Invalid choice, please enter 'r' or 't'.")

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded yet.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nCurrent department groups:")
        for department, count in info.items():
            print(f"  {department}: {count} people")

    # ----- prize management --------------------------------------------
    def _menu_prizes(self) -> None:
        while True:
            print(PRIZE_MENU)
            choice = input("Select an option: ").strip()
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(f"  {error}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._view_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _add_custom_prize(self) -> None:
        name = input("Prize name: ").strip()
        quantity = self._ask_positive_int("Quantity: ")
        groups_raw = input("Avoidance groups (comma-separated, blank for none): ")
        groups = [group.strip() for group in groups_raw.split(",") if group.strip()]
        drawer = input("Associated lottery person (blank for none): ").strip() or None
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = input(prompt).strip()
            try:
                value = int(raw)
            except ValueError:
                print("Please enter an integer.")
                continue
            if value >= 1:
                return value
            print("Value must be at least 1.")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize sequence:")
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Level: {prize.level} | Avoid groups: {groups} | Lottery person: {drawer}"
            )

    def _reorder_prizes(self) -> None:
        self._view_prizes()
        if not self.prize_manager.get_prizes():
            return
        raw = input("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            print("Invalid input: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
        else:
            print("Invalid order: every prize serial number must appear exactly once.")

    # ----- lottery process ---------------------------------------------
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return

        lottery = LotteryManager(self.users)
        self.result_manager = ResultManager()
        print("\nLottery started!")
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            self._run_round(lottery, prize, index, total)

        self._show_summary(prizes)
        self._maybe_export(prizes)

    def _run_round(self, lottery: LotteryManager, prize: Prize, index: int, total: int) -> None:
        print(f"\n=== Round {index}/{total}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {describe_rules(prize)}")

        round_winners: list[Winner] = []
        paused = False
        while len(round_winners) < prize.quantity:
            if not lottery.get_eligible_pool(prize):
                print("No eligible participants remain for this prize. Ending the round.")
                break

            if paused:
                command = input("Lottery paused. Type 'continue' to resume or 'terminate' to end this round: ").strip().lower()
                if command == "continue":
                    paused = False
                    print("Lottery resumed.")
                elif command == "terminate":
                    print("Round terminated by operator.")
                    break
                else:
                    print("Unknown command while paused.")
                continue

            command = input(
                "Press Enter to draw the next winner, or type 'pause' / 'terminate': "
            ).strip().lower()
            if command == "":
                position = len(round_winners) + 1
                print(f"Currently drawing the {ordinal(position)} winner...")
                user = lottery.draw_winner(prize)
                if user is None:
                    print("No eligible participants remain for this prize. Ending the round.")
                    break
                winner = self.result_manager.add_winner(user, prize)
                round_winners.append(winner)
                print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
            elif command == "pause":
                paused = True
                print("Lottery paused. Type 'continue' to resume.")
            elif command == "terminate":
                print("Round terminated by operator.")
                break
            elif command == "continue":
                print("Lottery is already running.")
            else:
                print("Unknown command.")

        if round_winners:
            print(f"\nRound results for {prize.name}:")
            for position, winner in enumerate(round_winners, start=1):
                print(f"  {position}. {winner.user.name} ({winner.user.department})")
        else:
            print(f"\nNo winners in this round for {prize.name}.")

    def _show_summary(self, prizes: list[Prize]) -> None:
        print("\n=========== Final Winner List ===========")
        print("(sorted by prize level from high to low, then winning order)")
        grouped = self.result_manager.get_winners_by_prize(prizes)
        for prize_name, winners in grouped.items():
            print(f"\n{prize_name}:")
            if not winners:
                print("  (no winners)")
                continue
            for position, winner in enumerate(winners, start=1):
                print(f"  {position}. {winner.user.name} ({winner.user.department})")

    def _maybe_export(self, prizes: list[Prize]) -> None:
        answer = input("\nExport the winner list to a txt file? (y/n): ").strip().lower()
        if answer == "y":
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)


def main() -> None:
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the lottery system.")
