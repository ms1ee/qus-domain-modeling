"""Command-line interaction for the lottery system."""
from __future__ import annotations

from lottery_system.constants import LOTTERY_PERSONS
from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager, ordinal
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import Winner


MAIN_MENU = """
==================== Team Building Lottery ====================
1. Load participant list
2. View department groups
3. Prize configuration
4. Start lottery
5. Export winner list (CSV txt)
0. Exit
==============================================================
"""

PRIZE_MENU = """
---------------------- Prize configuration -----------------------
1. View prizes
2. Load preset prize library
3. Add custom prize
4. Configure avoidance groups for a prize
5. Reorder prizes (lottery sequence)
0. Back
------------------------------------------------------------------
"""


class LotteryCLI:
    """Interactive command-line controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ----- input helpers ----------------------------------------------
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    def _read_command(self, prompt: str) -> str:
        """Read a lottery control command; end of input terminates the round."""
        try:
            return input(prompt).strip().lower()
        except EOFError:
            print()
            return "terminate"

    def _ask_index(self, prompt: str, maximum: int, minimum: int = 1) -> int:
        while True:
            raw = self._ask(prompt)
            try:
                value = int(raw)
            except ValueError:
                print("Please enter a number.")
                continue
            if minimum <= value <= maximum:
                return value
            print(f"Please enter a number between {minimum} and {maximum}.")

    def _ask_int(self, prompt: str, minimum: int = 1) -> int:
        while True:
            raw = self._ask(prompt)
            try:
                value = int(raw)
            except ValueError:
                print("Please enter a valid integer.")
                continue
            if value >= minimum:
                return value
            print(f"Value must be at least {minimum}.")

    # ----- main loop ---------------------------------------------------
    def run(self) -> None:
        print("Welcome to the Team Building Smart Lottery System.")
        while True:
            print(MAIN_MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                self.load_participants()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.prize_menu()
            elif choice == "4":
                self.start_lottery()
            elif choice == "5":
                self.export_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option.")

    # ----- list management ---------------------------------------------
    def load_participants(self) -> None:
        print("1. Built-in default team building list")
        print("2. Upload custom txt list (each line: Name,Department Group)")
        choice = self._ask("Select list source: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Invalid choice.")
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if not valid:
            print("No valid participants found. Upload cancelled.")
            for error in errors:
                print(f"  - {error}")
            return

        if errors or duplicates:
            print("Issues detected in the list:")
            for error in errors:
                print(f"  - {error}")
            for user in duplicates:
                print(f"  - Duplicate name: {user.name} ({user.department}) - will be ignored")
            answer = self._ask(
                "Type 'remove' to discard invalid/duplicate data and continue, "
                "or 'terminate' to cancel the upload: "
            ).lower()
            if answer != "remove":
                print("Upload terminated. No changes made.")
                return

        self.users = valid
        print(f"Loaded {len(valid)} valid participants.")

    def _group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for index, (department, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {department}: {count} people")

    # ----- prize configuration -----------------------------------------
    def prize_menu(self) -> None:
        while True:
            print(PRIZE_MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                self.show_prizes()
            elif choice == "2":
                self.load_preset_prizes()
            elif choice == "3":
                self.add_custom_prize()
            elif choice == "4":
                self.configure_avoid_groups()
            elif choice == "5":
                self.reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Lottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "None"
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {avoid}"
            )

    def load_preset_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        for error in errors:
            print(f"  - {error}")
        if not errors:
            print("Preset prize library loaded.")

    def add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity = self._ask_int("Quantity: ", 1)
        print("Associated lottery person:")
        for index, person in enumerate(LOTTERY_PERSONS, start=1):
            print(f"  {index}. {person}")
        print("  0. None")
        selection = self._ask_index("Select lottery person number: ", len(LOTTERY_PERSONS), 0)
        drawer = LOTTERY_PERSONS[selection - 1] if selection else None
        avoid_groups = self._select_groups()
        try:
            self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
            print(f"Prize '{name.strip()}' added.")
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")

    def configure_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.show_prizes()
        index = self._ask_index("Select prize number: ", len(prizes))
        prize = prizes[index - 1]
        groups = self._select_groups()
        if self.prize_manager.update_avoid_groups(prize.name, groups):
            print(f"Avoidance groups for '{prize.name}' updated.")
        else:
            print("Failed to update avoidance groups.")

    def _select_groups(self) -> list[str]:
        groups = self._group_names()
        if not groups:
            print("(No participant list loaded; no avoidance groups available.)")
            return []
        print("Department groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        while True:
            raw = self._ask("Enter group numbers to avoid, separated by commas (blank for none): ")
            if not raw:
                return []
            try:
                indexes = [int(token) for token in raw.replace(" ", ",").split(",") if token]
            except ValueError:
                print("Invalid input. Please enter numbers separated by commas.")
                continue
            if any(i < 1 or i > len(groups) for i in indexes):
                print("One or more group numbers are out of range.")
                continue
            selected: list[str] = []
            for i in indexes:
                if groups[i - 1] not in selected:
                    selected.append(groups[i - 1])
            return selected

    def reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.show_prizes()
        raw = self._ask("Enter new order as serial numbers, e.g. 2,1,3: ")
        try:
            order = [int(token) for token in raw.replace(" ", ",").split(",") if token]
        except ValueError:
            print("Invalid input. Please enter serial numbers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # ----- lottery -----------------------------------------------------
    def _show_winner(self, winner: Winner) -> None:
        print(
            f"Congratulations {winner.user.name} ({winner.user.department}) "
            f"for winning {winner.prize_name}!"
        )

    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        self.lottery = LotteryManager(self.users)
        print("\n=================== Lottery Start ===================")
        for round_no, prize in enumerate(prizes, start=1):
            print(f"\n--- Round {round_no}: {prize.name} (Quantity: {prize.quantity}) ---")
            print(f"Rule: {self.lottery.describe_rule(prize)}")
            winners = self.lottery.run_round(
                prize,
                read_command=self._read_command,
                on_winner=self._show_winner,
            )
            print(
                f"Round {round_no} finished (status: {self.lottery.last_round_status}). "
                f"Winners this round: {len(winners)}"
            )
            for winner in winners:
                print(
                    f"  #{winner.order} {winner.user.name} ({winner.user.department}) "
                    f"- {winner.prize_name}"
                )

        print("\n=================== Lottery Finished ===================")
        self._show_summary(prizes)

    def _show_summary(self, prizes) -> None:
        if self.lottery is None:
            print("No lottery results yet.")
            return
        grouped = self.lottery.result_manager.get_winners_by_prize(prizes)
        print("Complete winner list:")
        for prize in prizes:
            print(f"{prize.name}:")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  #{winner.order} {winner.user.name} ({winner.user.department}) "
                    f"- {winner.prize_name}"
                )

    def export_results(self) -> None:
        if self.lottery is None:
            print("No lottery results to export. Run the lottery first.")
            return
        success, message = self.lottery.result_manager.export_to_csv(
            self.prize_manager.get_prizes()
        )
        print(message)


def main() -> None:
    try:
        LotteryCLI().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting lottery system.")
