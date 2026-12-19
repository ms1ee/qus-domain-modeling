"""Command-line interface for the team building smart lottery system."""

from __future__ import annotations

from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


MAIN_MENU = """
==============================
 Team Building Smart Lottery
==============================
 1. Load built-in default list
 2. Upload custom txt list
 3. View department groups
 4. Manage prizes
 5. Start lottery
 6. Export winner list
 0. Exit
"""

PRIZE_MENU = """
--- Prize Management ---
 1. View prizes
 2. Load preset prizes
 3. Add custom prize
 4. Reorder lottery rounds
 0. Back
"""


class LotteryApp:
    def __init__(self, input_func=input, output_func=print) -> None:
        self._input = input_func
        self._output = output_func
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list = []

    # ----- helpers ------------------------------------------------------
    def _print(self, message: str = "") -> None:
        self._output(message)

    def _ask(self, prompt: str) -> str:
        return self._input(prompt).strip()

    def _show_errors(self, errors: list[str]) -> None:
        for error in errors:
            self._print(error)

    def _groups(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    # ----- main loop ----------------------------------------------------
    def run(self) -> None:
        while True:
            self._print(MAIN_MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._load_default_list()
            elif choice == "2":
                self._upload_custom_list()
            elif choice == "3":
                self._show_groups()
            elif choice == "4":
                self._manage_prizes()
            elif choice == "5":
                self._start_lottery()
            elif choice == "6":
                self._export_results()
            elif choice == "0":
                self._print("Goodbye.")
                break
            else:
                self._print("Invalid option, please try again.")

    # ----- list management ----------------------------------------------
    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._show_errors(errors)
        self.users = users
        self._print(f"Loaded {len(users)} built-in team building entries.")

    def _upload_custom_list(self) -> None:
        path = self._ask("Enter path of custom txt list (each line: Name,Department Group): ")
        if not path:
            self._print("No path given.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        if not errors:
            self.users = users
            self._print(f"Loaded {len(users)} entries.")
            return

        self._show_errors(errors)
        self._print(f"{len(users)} valid entries found.")
        while True:
            choice = self._ask(
                "Enter 'r' to remove invalid data and keep valid entries, "
                "or 't' to terminate upload: "
            ).lower()
            if choice == "r":
                if users:
                    self.users = users
                    self._print(f"Loaded {len(users)} valid entries; invalid data removed.")
                else:
                    self._print("No valid entries remain; upload discarded.")
                return
            if choice == "t":
                self._print("Upload terminated. Previous list kept.")
                return
            self._print("Invalid choice.")

    def _show_groups(self) -> None:
        if not self.users:
            self._print("No list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._print("Current valid department groups:")
        for index, (department, count) in enumerate(info.items(), start=1):
            self._print(f"  {index}. {department}: {count} people")

    # ----- prize management ---------------------------------------------
    def _manage_prizes(self) -> None:
        while True:
            self._print(PRIZE_MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._view_prizes()
            elif choice == "2":
                self._load_default_prizes()
            elif choice == "3":
                self._add_custom_prize()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                self._print("Invalid option, please try again.")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        for index, prize in enumerate(prizes, start=1):
            self._print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"drawer: {prize.associated_drawer or 'Any'} | "
                f"avoid groups: {', '.join(prize.avoid_groups) or 'None'}"
            )

    def _load_default_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        if errors:
            self._show_errors(errors)
        else:
            self._print("Preset prizes loaded.")

    def _choose_avoid_groups(self) -> list[str]:
        groups = self._groups()
        if groups:
            self._print("Available department groups:")
            for index, group in enumerate(groups, start=1):
                self._print(f"  {index}. {group}")
        text = self._ask("Avoid groups (numbers or names, comma separated; blank for none): ")
        selected: list[str] = []
        for token in [t.strip() for t in text.split(",") if t.strip()]:
            if token.isdigit():
                index = int(token)
                if groups and 1 <= index <= len(groups):
                    name = groups[index - 1]
                else:
                    self._print(f"Ignoring invalid group number {token}.")
                    continue
            else:
                name = token
            if name not in selected:
                selected.append(name)
        return selected

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            self._print("Quantity must be an integer.")
            return
        avoid_groups = self._choose_avoid_groups()
        drawer = self._ask("Associated lottery person (blank for none): ") or None
        try:
            self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
        except ValueError as exc:
            self._print(f"Cannot add prize: {exc}")
            return
        self._print(f"Prize '{name.strip()}' added.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        self._view_prizes()
        text = self._ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in text.split()]
        except ValueError:
            self._print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._print("Prize order updated.")
        else:
            self._print("Invalid order: every serial number must appear exactly once.")

    # ----- lottery ------------------------------------------------------
    def _start_lottery(self) -> None:
        if not self.users:
            self._print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("Please configure prizes first.")
            return
        if self.result_manager.get_winners():
            confirm = self._ask("Previous results will be replaced. Start new lottery? (y/n): ")
            if confirm.lower() != "y":
                return

        self.result_manager = ResultManager()
        lottery = LotteryManager(self.users)
        self._print("\n=== Lottery started ===")

        for round_no, prize in enumerate(prizes, start=1):
            self._print(f"\n--- Round {round_no}: {prize.name} ---")
            self._print(f"Quantity: {prize.quantity}")
            for rule in lottery.describe_rules(prize):
                self._print(f"  Rule: {rule}")
            self._print(f"  Eligible candidates now: {len(lottery.get_eligible_pool(prize))}")

            winners = self._run_round(lottery, prize)
            lottery.finish_round(prize)

            self._print(f"Round {round_no} results:")
            if not winners:
                self._print("  (no winners)")
            for index, user in enumerate(winners, start=1):
                self._print(f"  {index}. {user.name} ({user.department})")

        self._print("\n=== Lottery finished: complete winner list ===")
        self._print_summary(prizes)

    def _run_round(self, lottery: LotteryManager, prize) -> list:
        drawn: list = []
        paused = False
        while len(drawn) < prize.quantity:
            if paused:
                command = self._ask(
                    "Lottery PAUSED. Type 'continue' to resume or 'terminate' to end this round: "
                ).lower()
                if command == "continue":
                    paused = False
                    self._print("Lottery resumed.")
                elif command == "terminate":
                    self._print("Round terminated by operator.")
                    break
                else:
                    self._print("Unknown command.")
                continue

            self._print(f"Currently drawing the {ordinal(len(drawn) + 1)} winner...")
            user = lottery.draw_one(prize)
            if user is None:
                self._print("No eligible candidates remain for this prize.")
                break
            drawn.append(user)
            self.result_manager.add_winner(user, prize)
            self._print(
                f"Congratulations {user.name} ({user.department}) for winning {prize.name}"
            )

            if len(drawn) >= prize.quantity:
                break
            command = self._ask(
                "Press Enter to continue, 'pause' to pause, 'terminate' to end this round: "
            ).lower()
            if command == "pause":
                paused = True
                self._print("Lottery paused.")
            elif command == "terminate":
                self._print("Round terminated by operator.")
                break
            elif command not in ("", "continue"):
                self._print("Unknown command, continuing.")
        return drawn

    def _print_summary(self, prizes) -> None:
        grouped = self.result_manager.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            self._print("No winners recorded.")
            return
        self._print("Name | Department | Prize")
        for prize in prizes:
            for winner in grouped.get(prize.name, []):
                self._print(f"{winner.user.name} | {winner.user.department} | {prize.name}")

    # ----- export -------------------------------------------------------
    def _export_results(self) -> None:
        if not self.result_manager.get_winners():
            self._print("No results to export yet.")
            return
        _, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        self._print(message)


def main() -> int:
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
    return 0
