"""Command-line interface for the lottery process."""
from __future__ import annotations

import time

from lottery_system.models import (
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    normalize,
    sort_prizes_by_level,
)
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

DRAW_DELAY_SECONDS = 0.9
SEPARATOR = "=" * 64


def _ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryApp:
    """Interactive application controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.result_manager = ResultManager()
        self.has_results = False

    # ------------------------------------------------------------------ utils
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    # ------------------------------------------------------------------- main
    def run(self) -> None:
        print(SEPARATOR)
        print("  Company Team Building Smart Lottery System")
        print(SEPARATOR)
        while True:
            self._print_main_menu()
            choice = self._ask("Select an option: ")
            if choice == "1":
                self.menu_list()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.menu_prizes()
            elif choice == "4":
                self.start_lottery()
            elif choice == "5":
                self.show_results()
            elif choice == "6":
                self.export_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    @staticmethod
    def _print_main_menu() -> None:
        print("\n[Main Menu]")
        print("1. Load participant list")
        print("2. View department groups")
        print("3. Prize configuration")
        print("4. Start lottery")
        print("5. View winner list")
        print("6. Export results to file")
        print("0. Exit")

    # ------------------------------------------------------------ list module
    def menu_list(self) -> None:
        print("\n[List Management]")
        print("1. Load built-in default team building list")
        print("2. Upload custom txt list")
        print("0. Back")
        choice = self._ask("Select: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
            self._apply_loaded_list(users, errors)
        elif choice == "2":
            path = self._ask("Enter txt file path: ").strip('"').strip("'")
            users, errors = self.list_manager.load_custom_list(path)
            self._apply_loaded_list(users, errors)

    def _apply_loaded_list(self, users: list[User], errors: list[str]) -> None:
        if errors:
            print(f"\n{len(errors)} invalid line(s) found:")
            for error in errors:
                print(f"  {error}")
            print("Options: [R] remove invalid lines and continue   [T] terminate upload")
            if normalize(self._ask("Select (R/T): ")) != "r":
                print("Upload terminated. Current list unchanged.")
                return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"\n{len(duplicates)} duplicate name(s) found:")
            for user in duplicates:
                print(f"  Duplicate: {user.name} ({user.department})")
            print("Options: [K] keep first occurrences and continue   [T] terminate upload")
            if normalize(self._ask("Select (K/T): ")) != "k":
                print("Upload terminated. Current list unchanged.")
                return

        if not valid:
            print("No valid users loaded. Current list unchanged.")
            return

        self.users = valid
        print(f"Loaded {len(valid)} participants.")
        self.show_groups()

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\n[Department Groups]")
        for department, count in info.items():
            print(f"  {department}: {count} people")
        print(f"  Total: {len(self.users)} people in {len(info)} groups")

    # ----------------------------------------------------------- prize module
    def menu_prizes(self) -> None:
        while True:
            print("\n[Prize Configuration]")
            self._print_prizes()
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. Set avoidance groups for a prize")
            print("4. Reorder prize sequence")
            print("5. Remove a prize")
            print("0. Back")
            choice = self._ask("Select: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"  {error}")
                print("Preset prize library loaded.")
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.set_avoid_groups()
            elif choice == "4":
                self.reorder_prizes()
            elif choice == "5":
                self.remove_prize()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _print_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("  No prizes configured.")
            return
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) or "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {avoid}"
            )

    def _choose_groups(self) -> list[str]:
        groups = list(self.list_manager.get_group_info(self.users).keys()) if self.users else []
        if groups:
            print("Available groups:")
            for index, group in enumerate(groups, start=1):
                print(f"  {index}. {group}")
            print("Enter group numbers or names separated by commas (blank for none).")
        else:
            print("No list loaded: enter group names separated by commas (blank for none).")
        raw = self._ask("Groups: ")
        selected: list[str] = []
        for token in [part.strip() for part in raw.split(",") if part.strip()]:
            if groups and token.isdigit():
                index = int(token)
                if not 1 <= index <= len(groups):
                    print(f"Invalid group number ignored: {token}")
                    continue
                name = groups[index - 1]
            elif groups:
                name = next((g for g in groups if normalize(g) == normalize(token)), None)
                if name is None:
                    print(f"Unknown group ignored: {token}")
                    continue
            else:
                name = token
            if name not in selected:
                selected.append(name)
        return selected

    def add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            print("Cancelled.")
            return
        quantity_raw = self._ask("Quantity: ")
        try:
            quantity = int(quantity_raw)
        except ValueError:
            print("Quantity must be an integer. Cancelled.")
            return
        groups = self._choose_groups()
        drawer = self._ask("Associated lottery person (blank for none): ") or None
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        raw = self._ask("Prize number: ")
        if not raw.isdigit() or not 1 <= int(raw) <= len(prizes):
            print("Invalid prize number.")
            return
        prize = prizes[int(raw) - 1]
        groups = self._choose_groups()
        if self.prize_manager.set_avoid_groups(prize.name, groups):
            print(f"Avoidance groups updated for '{prize.name}'.")

    def reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        raw = self._ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(item) for item in raw.split()]
        except ValueError:
            print("Invalid order: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
        else:
            print("Invalid order: must contain every serial number exactly once.")

    def remove_prize(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        raw = self._ask("Prize number to remove: ")
        if not raw.isdigit() or not 1 <= int(raw) <= len(prizes):
            print("Invalid prize number.")
            return
        prize = prizes[int(raw) - 1]
        if self.prize_manager.remove_prize(prize.name):
            print(f"Prize '{prize.name}' removed.")

    # ------------------------------------------------------- lottery process
    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.has_results:
            answer = normalize(self._ask("Previous results will be cleared. Start a new lottery? (y/n): "))
            if answer != "y":
                return

        self.result_manager = ResultManager()
        lottery = LotteryManager(self.users)
        print("\nThe lottery begins!")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(lottery, prize, index, len(prizes))
        self.has_results = True
        print("\nAll lottery rounds completed.")
        self._print_summary()

    def _run_round(self, lottery: LotteryManager, prize: Prize, index: int, total: int) -> None:
        print(f"\n{SEPARATOR}")
        print(f"Round {index}/{total}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {self._describe_rules(prize)}")
        print(SEPARATOR)

        drawn = 0
        terminated = False
        while drawn < prize.quantity:
            if lottery.count_eligible(prize) == 0:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            command = self._await_command(drawn + 1)
            if command == "terminate":
                terminated = True
                break

            number = drawn + 1
            print(f"Currently drawing the {_ordinal(number)} winner", end="", flush=True)
            for _ in range(3):
                time.sleep(DRAW_DELAY_SECONDS / 3)
                print(".", end="", flush=True)
            print()

            user = lottery.draw(prize)
            if user is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            self.result_manager.add_winner(user, prize)
            drawn += 1
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        winners = self.result_manager.get_winners_by_prize([prize])[prize.name]
        print(f"\nRound {index} results ({len(winners)}/{prize.quantity} drawn):")
        if not winners:
            print("  (no winners)")
        for winner in winners:
            print(f"  {winner.sequence}. {winner.user.name} ({winner.user.department})")
        if terminated:
            print("Round terminated by operator.")

    def _await_command(self, next_number: int) -> str:
        """Wait for operator input before the next draw. Returns 'draw' or 'terminate'."""
        while True:
            command = normalize(
                self._ask(
                    f"Press Enter to draw winner #{next_number}, or type 'pause' / 'terminate': "
                )
            )
            if command == "":
                return "draw"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = normalize(self._ask("> "))
                    if resume == "continue":
                        print("Lottery resumed.")
                        return "draw"
                    if resume == "terminate":
                        return "terminate"
                    print("Please type 'continue' or 'terminate'.")
            print("Unknown command. Use Enter, 'pause' or 'terminate'.")

    @staticmethod
    def _describe_rules(prize: Prize) -> str:
        rules = ["previous winners excluded"]
        drawer = normalize(prize.associated_drawer)
        if drawer == normalize(LI_BIN):
            rules.append("relaxed rules (avoidance groups ignored)")
        elif prize.avoid_groups:
            rules.append("avoid groups: " + ", ".join(prize.avoid_groups))
        if prize.associated_drawer:
            rules.append(f"lottery person: {prize.associated_drawer}")
        if drawer == normalize(MA_JIAQI):
            rules.append("Cheng Ru group protection applies if triggered")
        return "; ".join(rules)

    # --------------------------------------------------------------- results
    def show_results(self) -> None:
        if not self.has_results:
            print("No results yet.")
            return
        self._print_summary()

    def _print_summary(self) -> None:
        prizes = sort_prizes_by_level(self.prize_manager.get_prizes())
        by_prize = self.result_manager.get_winners_by_prize(prizes)
        print(f"\n{SEPARATOR}")
        print("FINAL WINNER LIST (highest prize level first)")
        print(SEPARATOR)
        for prize in prizes:
            print(f"\n{prize.name} (quantity: {prize.quantity})")
            winners = by_prize.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for order, winner in enumerate(winners, start=1):
                print(f"  {order}. {winner.user.name} ({winner.user.department})")

    def export_results(self) -> None:
        if not self.has_results:
            print("No results to export yet.")
            return
        _, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> int:
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the lottery system.")
    return 0
