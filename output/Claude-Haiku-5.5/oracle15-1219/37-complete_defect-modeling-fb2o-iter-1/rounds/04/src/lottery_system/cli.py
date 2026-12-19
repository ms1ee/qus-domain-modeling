"""Command-line interface for the team building lottery system."""

from __future__ import annotations

from typing import Callable

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.lottery_process import LotteryProcess
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

MAIN_MENU = """
========== Team Building Smart Lottery ==========
1. Load participant list
2. View department groups
3. Prize configuration
4. Start lottery
5. View winners
6. Export winner list
0. Exit
"""

PRIZE_MENU = """
---------- Prize Configuration ----------
1. Load preset prizes
2. Add custom prize
3. Adjust draw order
4. View prizes
0. Back
"""


class LotteryCLI:
    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        output: Callable[[str], None] = print,
    ):
        self._input = input_func
        self._out = output
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.process = LotteryProcess(input_func, output)
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self.completed_prizes: set[str] = set()

    def _ask(self, prompt: str) -> str:
        return self._input(prompt)

    # ----- main loop -------------------------------------------------------
    def run(self) -> None:
        while True:
            self._out(MAIN_MENU)
            choice = self._ask("Select an option: ").strip()
            if choice == "1":
                self._load_list()
            elif choice == "2":
                self._view_groups()
            elif choice == "3":
                self._prize_menu()
            elif choice == "4":
                self._start_lottery()
            elif choice == "5":
                self._show_winners()
            elif choice == "6":
                self._export()
            elif choice == "0":
                self._out("Goodbye.")
                return
            else:
                self._out("Invalid option, please try again.")

    # ----- participant list ------------------------------------------------
    def _load_list(self) -> None:
        self._out("1. Built-in default team building list")
        self._out("2. Custom txt file (each line: Name,Department Group)")
        mode = self._ask("Choose load mode: ").strip()
        if mode == "1":
            users, errors = self.list_manager.load_default_list()
            self._apply_users(users, errors)
        elif mode == "2":
            path = self._ask("Enter the txt file path: ").strip()
            users, errors = self.list_manager.load_custom_list(path)
            if not errors:
                self._apply_users(users, errors)
                return
            self._out("Validation found the following problems:")
            for error in errors:
                self._out(f"  - {error}")
            if not users:
                self._out("No valid data could be loaded. The list was not changed.")
                return
            while True:
                decision = self._ask(
                    "[R] Remove invalid entries and continue / [T] Terminate upload: "
                ).strip().upper()
                if decision == "R":
                    self._apply_users(users, [])
                    return
                if decision == "T":
                    self._out("Upload terminated. The list was not changed.")
                    return
                self._out("Please enter R or T.")
        else:
            self._out("Invalid load mode.")

    def _apply_users(self, users: list[User], errors: list[str]) -> None:
        self.users = list(users)
        if self.lottery is not None:
            self.lottery.users = list(self.users)
        self._out(f"Loaded {len(self.users)} valid participant(s).")

    def _view_groups(self) -> None:
        if not self.users:
            self._out("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._out("Department groups:")
        for group, count in info.items():
            self._out(f"  {group}: {count} person(s)")
        self._out(f"Total: {len(self.users)} person(s) in {len(info)} group(s)")

    # ----- prizes ----------------------------------------------------------
    def _prize_menu(self) -> None:
        while True:
            self._out(PRIZE_MENU)
            choice = self._ask("Select an option: ").strip()
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    self._out(f"  - {error}")
                if not errors:
                    self._out("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "4":
                self._show_prizes()
            elif choice == "0":
                return
            else:
                self._out("Invalid option, please try again.")

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ").strip()
        quantity_text = self._ask("Quantity: ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            self._out("Quantity must be an integer.")
            return
        groups_text = self._ask("Avoidance groups (comma separated, empty for none): ")
        groups = [g.strip() for g in groups_text.split(",") if g.strip()]
        if groups and self.users:
            known = set(self.list_manager.get_group_info(self.users))
            for group in groups:
                if group not in known:
                    self._out(f"Warning: group '{group}' does not exist in the current list.")
        drawer = self._ask("Associated lottery person (empty for none): ").strip() or None
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            self._out(f"Cannot add prize: {exc}")
            return
        self._out("Prize added.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._out("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask("Enter the new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in text.replace(",", " ").split()]
        except ValueError:
            self._out("Invalid input: serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._out("Draw order updated.")
        else:
            self._out("Invalid order: every prize serial number must appear exactly once.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._out("No prizes configured.")
            return
        for index, prize in enumerate(prizes, start=1):
            self._out(self._format_prize(index, prize))

    @staticmethod
    def _format_prize(index: int, prize: Prize) -> str:
        groups = ", ".join(prize.avoid_groups) or "None"
        drawer = prize.associated_drawer or "-"
        return (
            f"{index}. {prize.name} | Quantity: {prize.quantity} | "
            f"Lottery person: {drawer} | Avoid groups: {groups}"
        )

    # ----- lottery ---------------------------------------------------------
    def _start_lottery(self) -> None:
        if not self.users:
            self._out("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._out("Please configure prizes first.")
            return
        if self.lottery is None:
            self.lottery = LotteryManager(self.users)
        else:
            self.lottery.users = list(self.users)

        pending = [(number, prize) for number, prize in enumerate(prizes, start=1)
                   if prize.name not in self.completed_prizes]
        if not pending:
            self._out("All configured prizes have already been drawn.")
            return

        total = len(prizes)
        self._out(f"Starting lottery with {len(pending)} round(s).")
        for number, prize in pending:
            winners = self.process.run_round(
                self.lottery, self.result_manager, prize, number, total
            )
            self.completed_prizes.add(prize.name)
            self._print_round_results(prize, winners)

        self._out("")
        self._out("========== Lottery finished. Complete winner list ==========")
        self._show_winners()

    def _print_round_results(self, prize: Prize, winners: list[User]) -> None:
        self._out(f"--- Round results for {prize.name} (winning order) ---")
        if not winners:
            self._out("  No winners in this round.")
            return
        for index, user in enumerate(winners, start=1):
            self._out(f"  {index}. {user.name} ({user.department})")

    def _show_winners(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            self._out("No winners yet.")
            return
        self._out("Name | Department | Prize")
        for prize_name, winners in grouped.items():
            for winner in winners:
                self._out(
                    f"{winner.winning_order}. {winner.user.name} | "
                    f"{winner.user.department} | {prize_name}"
                )

    # ----- export ----------------------------------------------------------
    def _export(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not self.result_manager.get_all_winners():
            self._out("No winners to export yet.")
            return
        success, message = self.result_manager.export_to_csv(prizes)
        self._out(message)


def main() -> None:
    try:
        LotteryCLI().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting lottery system.")
