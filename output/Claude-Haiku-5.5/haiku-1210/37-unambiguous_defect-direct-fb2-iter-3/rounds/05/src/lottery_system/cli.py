"""Command-line interface for the team building lottery system."""

from __future__ import annotations

from typing import Callable

from lottery_system.models import (
    LI_BIN,
    MA_JIAQI,
    User,
    normalize,
)
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ordinal(number: int) -> str:
    """Return an English ordinal string such as 1st, 2nd, 11th."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemCLI:
    """Interactive text menu driving all modules."""

    def __init__(
        self,
        input_func: Callable[[str], str] | None = None,
        output_func: Callable[..., None] | None = None,
    ) -> None:
        self._input = input_func or input
        self._print = output_func or print
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.results = ResultManager()

    # ------------------------------------------------------------------ helpers
    def _ask(self, prompt: str) -> str:
        return self._input(prompt).strip()

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = self._ask(prompt)
            try:
                value = int(raw)
            except ValueError:
                self._print("Please enter a whole number.")
                continue
            if value >= 1:
                return value
            self._print("Value must be at least 1.")

    # --------------------------------------------------------------- main menu
    def run(self) -> None:
        self._print("=== Company Team Building Smart Lottery System ===")
        while True:
            self._print("\n--- Main Menu ---")
            self._print("1. Team list management")
            self._print("2. Prize configuration")
            self._print("3. Start lottery")
            self._print("4. View / export results")
            self._print("0. Exit")
            choice = self._ask("Select: ")
            if choice == "1":
                self._menu_list()
            elif choice == "2":
                self._menu_prizes()
            elif choice == "3":
                self._start_lottery()
            elif choice == "4":
                self._menu_results()
            elif choice == "0":
                self._print("Goodbye!")
                return
            else:
                self._print("Invalid option, please try again.")

    # ------------------------------------------------------- list management
    def _menu_list(self) -> None:
        while True:
            self._print("\n--- Team List Management ---")
            self._print("1. Load built-in default team list")
            self._print("2. Upload custom txt list (format: Name,Department per line)")
            self._print("3. View department groups and member counts")
            self._print("0. Back")
            choice = self._ask("Select: ")
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
                self._review_import(users, errors)
            elif choice == "2":
                path = self._ask("Enter txt file path: ")
                users, errors = self.list_manager.load_custom_list(path)
                self._review_import(users, errors)
            elif choice == "3":
                self._show_groups()
            elif choice == "0":
                return
            else:
                self._print("Invalid option, please try again.")

    def _review_import(self, users: list[User], errors: list[str]) -> None:
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self.users = valid
            self._print(f"Loaded {len(valid)} users successfully.")
            return

        self._print("Problems detected in the list:")
        for error in errors:
            self._print(f"  {error}")
        for dup in duplicates:
            self._print(f"  Duplicate Name: {dup.name} ({dup.department})")
        self._print(f"Valid entries: {len(valid)}")
        choice = self._ask(
            "Enter 'r' to remove invalid/duplicate data and keep valid entries, "
            "or 't' to terminate the upload: "
        ).lower()
        if choice == "r":
            if not valid:
                self._print("No valid entries remain. Upload terminated; previous list kept.")
                return
            self.users = valid
            self._print(f"Loaded {len(valid)} users after removing invalid data.")
        else:
            self._print("Upload terminated; previous list kept.")

    def _show_groups(self) -> None:
        if not self.users:
            self._print("No list loaded yet.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._print(f"Total: {len(self.users)} people in {len(info)} groups")
        for department, count in sorted(info.items()):
            self._print(f"  {department}: {count}")

    # ------------------------------------------------------ prize management
    def _menu_prizes(self) -> None:
        while True:
            self._print("\n--- Prize Configuration ---")
            self._print("1. Load preset prize library")
            self._print("2. Add custom prize")
            self._print("3. Set avoidance groups for a prize")
            self._print("4. Reorder lottery sequence")
            self._print("5. View prize list")
            self._print("0. Back")
            choice = self._ask("Select: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        self._print(f"  {error}")
                else:
                    self._print("Preset prizes loaded.")
            elif choice == "2":
                self._add_prize()
            elif choice == "3":
                self._set_avoid_groups()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                self._show_prizes()
            elif choice == "0":
                return
            else:
                self._print("Invalid option, please try again.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            self._print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {drawer} | avoid groups: {groups}"
            )

    def _add_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            self._print("Cancelled: prize name is empty.")
            return
        quantity = self._ask_positive_int("Quantity: ")
        drawer = self._ask(
            "Associated lottery person (blank for none; e.g. Chen Qixian, Jin Duo, Li Bin, Ma Jiaqi): "
        ) or None
        groups_raw = self._ask("Avoidance groups, comma-separated (blank for none): ")
        groups = [group.strip() for group in groups_raw.split(",") if group.strip()]
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            self._print(f"Error: {exc}")
            return
        self._print(f"Prize added: {prize.name} (quantity {prize.quantity})")

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        self._show_prizes()
        if self.users:
            info = self.list_manager.get_group_info(self.users)
            self._print("Available groups: " + ", ".join(sorted(info)))
        number = self._ask_positive_int("Prize number to configure: ")
        if number > len(prizes):
            self._print("Invalid prize number.")
            return
        raw = self._ask("Avoidance groups, comma-separated (blank to clear): ")
        groups = [group.strip() for group in raw.split(",") if group.strip()]
        if self.prize_manager.set_avoid_groups(number - 1, groups):
            self._print("Avoidance groups updated.")
        else:
            self._print("Failed to update avoidance groups.")

    def _reorder_prizes(self) -> None:
        if not self.prize_manager.get_prizes():
            self._print("No prizes configured.")
            return
        self._show_prizes()
        raw = self._ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            self._print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._print("Lottery sequence updated:")
            self._show_prizes()
        else:
            self._print("Invalid order: each serial number must be used exactly once.")

    # ------------------------------------------------------------- lottery
    def _start_lottery(self) -> None:
        if not self.users:
            self._print("Please load the team list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("Please configure prizes first.")
            return
        confirm = self._ask("Start the lottery now? (y/n): ").lower()
        if confirm not in ("y", "yes"):
            return

        self.results = ResultManager()
        manager = LotteryManager(self.users, result_manager=self.results)
        self._print(
            "\nLottery started. At each draw prompt: press Enter to draw, "
            "'pause' to interrupt, 'terminate' to skip the current round."
        )
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            self._run_round(manager, prize, index, total)
        self._print("\n=== Lottery finished ===")
        self._show_results()

    def _run_round(self, manager: LotteryManager, prize, index: int, total: int) -> None:
        self._print(f"\n=== Round {index}/{total}: {prize.name} ===")
        self._print(f"Quantity: {prize.quantity}")
        self._print(f"Rules: {self._describe_rules(manager, prize)}")

        round_winners: list[User] = []
        for position in range(1, prize.quantity + 1):
            if not self._wait_for_command():
                break
            self._print(f"Currently drawing the {ordinal(position)} winner...")
            user = manager.draw_one(prize)
            if user is None:
                self._print("No eligible candidates remain for this prize. Round ends.")
                break
            round_winners.append(user)
            self._print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        manager.end_round(prize, round_winners)
        self._print(f"\nRound results for {prize.name}:")
        if round_winners:
            for number, user in enumerate(round_winners, start=1):
                self._print(f"  {number}. {user.name} ({user.department})")
        else:
            self._print("  (no winners in this round)")

    def _wait_for_command(self) -> bool:
        """Handle lottery control commands. Returns False if the round is terminated."""
        while True:
            command = self._ask("Press Enter to draw next (or 'pause' / 'terminate'): ").lower()
            if command == "":
                return True
            if command == "terminate":
                self._print("Round terminated; moving to the next round.")
                return False
            if command == "pause":
                self._print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = self._ask("(paused) > ").lower()
                    if resume == "continue":
                        self._print("Lottery resumed.")
                        return True
                    if resume == "terminate":
                        self._print("Round terminated; moving to the next round.")
                        return False
                    self._print("Please type 'continue' or 'terminate'.")
            self._print("Unknown command. Use Enter, 'pause' or 'terminate'.")

    def _describe_rules(self, manager: LotteryManager, prize) -> str:
        rules: list[str] = []
        if prize.associated_drawer:
            rules.append(f"lottery person: {prize.associated_drawer}")
        rules.append("previous winners are excluded")
        drawer = normalize(prize.associated_drawer)
        if drawer == normalize(LI_BIN):
            rules.append("relaxed rules for Li Bin: avoidance groups not applied")
        elif prize.avoid_groups:
            rules.append("avoidance groups excluded: " + ", ".join(prize.avoid_groups))
        if drawer == normalize(MA_JIAQI) and manager.is_cheng_ru_protection_active():
            rules.append("Cheng Ru group protection active: only Cheng Ru group members are eligible")
        return "; ".join(rules)

    # ------------------------------------------------------------- results
    def _show_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.results.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            self._print("No results yet.")
            return
        self._print("\n=== Winner List ===")
        for prize_name, winners in grouped.items():
            self._print(f"\n{prize_name}:")
            if not winners:
                self._print("  (no winners)")
                continue
            for number, winner in enumerate(winners, start=1):
                self._print(
                    f"  {number}. {winner.user.name} ({winner.user.department})"
                )

    def _menu_results(self) -> None:
        while True:
            self._print("\n--- Results ---")
            self._print("1. View winner list")
            self._print("2. Export winner list to txt file")
            self._print("0. Back")
            choice = self._ask("Select: ")
            if choice == "1":
                self._show_results()
            elif choice == "2":
                success, message = self.results.export_to_csv(self.prize_manager.get_prizes())
                self._print(message if success else f"Error: {message}")
            elif choice == "0":
                return
            else:
                self._print("Invalid option, please try again.")


def main() -> None:
    """Entry point for the interactive program."""
    cli = LotterySystemCLI()
    try:
        cli.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
