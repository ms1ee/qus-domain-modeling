"""Command-line interface for the lottery system."""

from __future__ import annotations

import re

from .models import LOTTERY_PERSONS, get_prize_level
from .services.list_manager import ListManager
from .services.lottery_manager import LotteryManager
from .services.prize_manager import PrizeManager
from .services.result_manager import ResultManager


def ordinal(number: int) -> str:
    """Return the English ordinal form of a number, e.g. 1st, 2nd, 11th."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryCLI:
    """Interactive command-line controller."""

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.lottery_manager: LotteryManager | None = None

    # ---------------------------------------------------------------- helpers
    def _ask(self, prompt: str) -> str:
        try:
            return self._input(prompt).strip()
        except EOFError:
            self._print("")
            raise SystemExit(0)

    def _users(self):
        return self.list_manager.users

    # ------------------------------------------------------------------- menu
    def run(self) -> None:
        self._print("=" * 60)
        self._print(" Company Team Building Smart Lottery System")
        self._print("=" * 60)
        while True:
            self._print_main_menu()
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._load_default_list()
            elif choice == "2":
                self._load_custom_list()
            elif choice == "3":
                self._show_groups()
            elif choice == "4":
                self._prize_menu()
            elif choice == "5":
                self._start_lottery()
            elif choice == "6":
                self._export_results()
            elif choice == "0":
                self._print("Goodbye!")
                return
            else:
                self._print("Invalid option, please try again.")

    def _print_main_menu(self) -> None:
        self._print("")
        self._print("---------------- Main Menu ----------------")
        self._print("1. Load built-in default team building list")
        self._print("2. Upload custom txt list")
        self._print("3. View department groups")
        self._print("4. Prize configuration")
        self._print("5. Start lottery")
        self._print("6. Export winner list")
        self._print("0. Exit")
        self._print("-------------------------------------------")

    # ---------------------------------------------------------------- lists
    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._finish_list_load(users, errors, "built-in default list", "default")

    def _load_custom_list(self) -> None:
        path = self._ask("Enter the path of the txt file: ").strip('"').strip("'")
        users, errors = self.list_manager.load_custom_list(path)
        self._finish_list_load(users, errors, path, "custom")

    def _finish_list_load(self, users, errors, source, mode) -> None:
        if errors:
            self._print("The list contains the following problems:")
            for message in errors:
                self._print(f"  - {message}")
            choice = self._ask(
                f"Enter 'r' to remove invalid data and keep {len(users)} valid "
                f"participant(s), or 't' to terminate upload: "
            ).lower()
            if choice != "r":
                self._print("Upload terminated. The previous list is unchanged.")
                return
        if not users:
            self._print("No valid participants found. The list was not loaded.")
            return
        self.list_manager.commit_list(users, source, mode)
        self._print(f"Loaded {len(users)} participant(s) from {source}.")
        self._show_groups()

    def _show_groups(self) -> None:
        if not self._users():
            self._print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self._users())
        self._print("Department groups:")
        for index, (group, count) in enumerate(info.items(), start=1):
            self._print(f"  {index}. {group}: {count} member(s)")
        self._print(f"Total: {len(self._users())} participant(s)")

    # --------------------------------------------------------------- prizes
    def _prize_menu(self) -> None:
        while True:
            self._print("")
            self._print("------------- Prize Configuration -------------")
            self._print("1. Load preset prizes")
            self._print("2. Add custom prize")
            self._print("3. Set avoidance groups for a prize")
            self._print("4. Reorder lottery rounds")
            self._print("5. View prizes")
            self._print("0. Back to main menu")
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._load_presets()
            elif choice == "2":
                self._add_prize()
            elif choice == "3":
                self._set_avoid_groups()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                self._view_prizes()
            elif choice == "0":
                return
            else:
                self._print("Invalid option, please try again.")

    def _load_presets(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        if errors:
            for message in errors:
                self._print(f"  - {message}")
        else:
            self._print("Preset prizes loaded.")

    def _add_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            self._print("Prize name cannot be empty.")
            return
        quantity_text = self._ask("Prize quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            self._print("Quantity must be an integer.")
            return
        groups = self._select_groups(
            "Avoidance group numbers (comma separated, blank for none): "
        )
        drawer = self._select_drawer()
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            self._print(f"Error: {exc}")
            return
        self._print(f"Prize added: {prize.name} (quantity {prize.quantity}).")

    def _select_groups(self, prompt: str) -> list[str]:
        if not self._users():
            self._print("No participant list loaded; no avoidance groups can be set.")
            return []
        groups = list(self.list_manager.get_group_info(self._users()).keys())
        self._print("Available groups:")
        for index, group in enumerate(groups, start=1):
            self._print(f"  {index}. {group}")
        text = self._ask(prompt)
        if not text:
            return []
        try:
            numbers = [int(item) for item in re.split(r"[\s,]+", text) if item]
        except ValueError:
            self._print("Invalid group numbers; no avoidance groups were set.")
            return []
        if any(number < 1 or number > len(groups) for number in numbers):
            self._print("Group number out of range; no avoidance groups were set.")
            return []
        return [groups[number - 1] for number in numbers]

    def _select_drawer(self) -> str | None:
        self._print("Associated lottery person:")
        for index, person in enumerate(LOTTERY_PERSONS, start=1):
            self._print(f"  {index}. {person}")
        self._print("  0. None")
        while True:
            text = self._ask("Select lottery person: ")
            if text == "0":
                return None
            try:
                number = int(text)
            except ValueError:
                number = 0
            if 1 <= number <= len(LOTTERY_PERSONS):
                return LOTTERY_PERSONS[number - 1]
            self._print("Invalid selection, please try again.")

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        self._view_prizes()
        text = self._ask("Enter the prize number to update: ")
        try:
            index = int(text)
        except ValueError:
            self._print("Invalid prize number.")
            return
        if not 1 <= index <= len(prizes):
            self._print("Prize number out of range.")
            return
        prize = prizes[index - 1]
        groups = self._select_groups(
            f"Avoidance group numbers for '{prize.name}' (comma separated, blank for none): "
        )
        self.prize_manager.update_avoid_groups(prize.name, groups)
        self._print("Avoidance groups updated.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        self._view_prizes()
        text = self._ask(
            "Enter the new order as serial numbers separated by spaces "
            "(e.g. 2 1 3), or 'reset' for addition order: "
        ).lower()
        if text == "reset":
            self.prize_manager.reset_order()
            self._print("Order reset to addition order.")
            return
        try:
            order = [int(item) for item in re.split(r"[\s,]+", text) if item]
        except ValueError:
            self._print("Invalid order input.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._print("Lottery order updated.")
        else:
            self._print("Invalid order: every serial number must be used exactly once.")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        self._print("Lottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            self._print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"avoid groups: {groups} | lottery person: {drawer}"
            )

    # ------------------------------------------------------------- lottery
    def _start_lottery(self) -> None:
        if not self._users():
            self._print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("Please configure at least one prize first.")
            return
        self.lottery_manager = LotteryManager(self._users())
        self.result_manager = ResultManager()

        self._print("")
        self._print("The lottery starts now.")
        self._print("Commands: [Enter] draw next winner | pause | terminate (skip round)")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, len(prizes), prize)

        self._print_final_summary(prizes)
        if self._ask("Export the winner list to txt now? (y/n): ").lower() == "y":
            self._export_prizes(prizes)

    def _run_round(self, index: int, total: int, prize) -> None:
        lottery = self.lottery_manager
        self._print("")
        self._print(f"===== Round {index}/{total}: {prize.name} =====")
        self._print(f"Quantity: {prize.quantity}")
        self._print(f"Rules: {lottery.describe_rules(prize)}")

        round_winners = []
        terminated = False
        while len(round_winners) < prize.quantity:
            command = self._ask("[Enter] draw / pause / terminate: ").lower()
            if command == "pause":
                self._print("Lottery paused.")
                terminated = self._wait_while_paused()
                if terminated:
                    break
                continue
            if command == "terminate":
                terminated = True
                break
            if command not in ("", "draw"):
                self._print("Unknown command. Use Enter, 'pause' or 'terminate'.")
                continue

            position = len(round_winners) + 1
            self._print(f"Currently drawing the {ordinal(position)} winner...")
            user = lottery.draw_one(prize)
            if user is None:
                self._print("No eligible participants remain for this prize.")
                break
            self.result_manager.add_winner(user, prize)
            round_winners.append(user)
            self._print(
                f"Congratulations {user.name} ({user.department}) for winning {prize.name}!"
            )

        if terminated:
            self._print("This round was terminated and skipped.")
        self._print(
            f"Round result for {prize.name}: "
            f"{len(round_winners)} of {prize.quantity} winner(s)."
        )
        for position, user in enumerate(round_winners, start=1):
            self._print(f"  {position}. {user.name} ({user.department})")

    def _wait_while_paused(self) -> bool:
        """Block until 'continue' (returns False) or 'terminate' (returns True)."""
        while True:
            command = self._ask("Type 'continue' to resume or 'terminate' to end this round: ").lower()
            if command == "continue":
                self._print("Lottery resumed.")
                return False
            if command == "terminate":
                return True
            self._print("Unknown command.")

    def _print_final_summary(self, prizes) -> None:
        grouped = self.result_manager.get_winners_by_prize(prizes)
        self._print("")
        self._print("===== Final Winner List =====")
        for prize_name, winners in grouped.items():
            self._print(f"[{prize_name}]")
            if not winners:
                self._print("  (no winners)")
            for winner in winners:
                self._print(
                    f"  #{winner.order} {winner.user.name} | {winner.user.department} "
                    f"| {winner.prize_name}"
                )

    # -------------------------------------------------------------- export
    def _export_results(self) -> None:
        if not self.result_manager.get_winners():
            self._print("No lottery results yet.")
            return
        self._export_prizes(self.prize_manager.get_prizes())

    def _export_prizes(self, prizes) -> None:
        success, message = self.result_manager.export_to_csv(prizes)
        self._print(message)


def main() -> None:
    """Application entry point."""
    LotteryCLI().run()
