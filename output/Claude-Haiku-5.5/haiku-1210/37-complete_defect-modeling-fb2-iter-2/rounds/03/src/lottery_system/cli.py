"""Command-line interaction for the lottery system."""
from __future__ import annotations

from lottery_system.constants import LI_BIN
from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager, describe_rules
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive command-line controller."""

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._output = output_func
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self.lottery_completed = False

    # ----- helpers -------------------------------------------------------
    def _print(self, text: str = "") -> None:
        self._output(text)

    def _ask(self, prompt: str) -> str:
        return self._input(prompt)

    # ----- main loop -----------------------------------------------------
    def run(self) -> None:
        self._print("=" * 60)
        self._print("Company Team Building Smart Lottery System")
        self._print("=" * 60)
        try:
            while True:
                self._print("\n--- Main Menu ---")
                self._print("1. Participant list management")
                self._print("2. View department groups")
                self._print("3. Prize configuration")
                self._print("4. Start lottery")
                self._print("5. View current results")
                self._print("6. Export results")
                self._print("0. Exit")
                choice = self._ask("Select an option: ").strip()
                if choice == "1":
                    self._list_menu()
                elif choice == "2":
                    self._view_groups()
                elif choice == "3":
                    self._prize_menu()
                elif choice == "4":
                    self._run_lottery()
                elif choice == "5":
                    self._view_results()
                elif choice == "6":
                    self._export_results()
                elif choice == "0":
                    self._print("Goodbye!")
                    break
                else:
                    self._print("Invalid option, please try again.")
        except (EOFError, KeyboardInterrupt):
            self._print("\nExiting system.")

    # ----- participant list ----------------------------------------------
    def _list_menu(self) -> None:
        self._print("\n--- Participant List ---")
        self._print("1. Load built-in default team building list")
        self._print("2. Upload custom txt list (format: Name,Department Group)")
        self._print("0. Back")
        choice = self._ask("Select an option: ").strip()
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
            self._verify_and_accept(users, errors)
        elif choice == "2":
            path = self._ask("Enter txt file path: ").strip()
            users, errors = self.list_manager.load_custom_list(path)
            self._verify_and_accept(users, errors)

    def _verify_and_accept(self, users: list[User], errors: list[str]) -> None:
        if errors:
            self._print(f"Found {len(errors)} format error(s):")
            for error in errors:
                self._print(f"  {error}")

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            self._print(f"Found {len(duplicates)} duplicate name(s) (later occurrences ignored):")
            for user in duplicates:
                self._print(f"  Duplicate: {user.name} ({user.department})")

        if not errors and not duplicates:
            self._accept_list(valid)
            return

        if not valid:
            self._print("No valid participants found. Upload terminated.")
            return

        self._print("Options: 'r' = remove invalid/duplicate data and keep valid records; 't' = terminate upload")
        choice = self._ask("Your choice: ").strip().lower()
        if choice == "r":
            self._accept_list(valid)
        else:
            self._print("Upload terminated. Previous list kept.")

    def _accept_list(self, valid: list[User]) -> None:
        self.users = list(valid)
        self.result_manager = ResultManager()
        self.lottery = None
        self.lottery_completed = False
        self._print(f"Participant list loaded: {len(self.users)} participant(s).")

    def _view_groups(self) -> None:
        if not self.users:
            self._print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._print("\nDepartment Group | Members")
        self._print("-" * 40)
        for dept, count in info.items():
            self._print(f"{dept} | {count}")
        self._print(f"Total groups: {len(info)}, total participants: {len(self.users)}")

    # ----- prizes --------------------------------------------------------
    def _prize_menu(self) -> None:
        while True:
            self._print("\n--- Prize Configuration ---")
            self._print("1. Load preset prize library")
            self._print("2. Add custom prize")
            self._print("3. View prizes")
            self._print("4. Reorder lottery sequence")
            self._print("0. Back")
            choice = self._ask("Select an option: ").strip()
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        self._print(f"  {error}")
                else:
                    self._print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._show_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                self._print("Invalid option, please try again.")

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ").strip()
        if not name:
            self._print("Prize name cannot be empty.")
            return
        quantity_raw = self._ask("Quantity: ").strip()
        try:
            quantity = int(quantity_raw)
        except ValueError:
            self._print("Quantity must be an integer.")
            return
        if self.users:
            groups = list(self.list_manager.get_group_info(self.users).keys())
            self._print("Available department groups: " + ", ".join(groups))
        raw_groups = self._ask("Avoidance groups (comma separated, blank for none): ")
        avoid = [g.strip() for g in raw_groups.split(",") if g.strip()]
        drawer = self._ask("Associated lottery person (blank for none): ").strip() or None
        try:
            prize = self.prize_manager.add_prize(name, quantity, avoid, drawer)
            self._print(f"Prize added: {prize.name} x{prize.quantity}")
        except ValueError as exc:
            self._print(f"Failed to add prize: {exc}")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        for idx, prize in enumerate(prizes, start=1):
            self._print(f"{idx}. {prize.name} | Quantity: {prize.quantity}")
            self._print(f"   Rules: {describe_rules(prize)}")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        self._show_prizes()
        raw = self._ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(x) for x in raw.split()]
        except ValueError:
            self._print("Invalid input: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._print("Lottery sequence updated.")
        else:
            self._print("Invalid order: every serial number must be used exactly once.")

    # ----- lottery -------------------------------------------------------
    def _run_lottery(self) -> None:
        if not self.users:
            self._print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        if self.lottery_completed:
            self._print("Lottery already completed for this list. Load a new list to start over.")
            return

        self.lottery = LotteryManager(self.users)
        self._print(f"\nStarting lottery: {len(prizes)} round(s).")
        for idx, prize in enumerate(prizes, start=1):
            self._run_round(idx, prize)

        self.lottery_completed = True
        self._print("\n=== Lottery Complete: Final Winner List ===")
        self._show_winner_summary(prizes)

        choice = self._ask("Export results now? (y/n): ").strip().lower()
        if choice == "y":
            self._export_results()

    def _await_command(self) -> str:
        """Returns 'draw' to proceed or 'terminate' to end the current round."""
        while True:
            command = self._ask("[Enter] = draw next | 'pause' | 'terminate': ").strip().lower()
            if command == "":
                return "draw"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                self._print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = self._ask("> ").strip().lower()
                    if resume == "continue":
                        self._print("Lottery resumed.")
                        return "draw"
                    if resume == "terminate":
                        return "terminate"
                    self._print("Unknown command. Use 'continue' or 'terminate'.")
            self._print("Unknown command.")

    def _run_round(self, idx: int, prize) -> None:
        self._print(f"\n--- Round {idx}: {prize.name} ---")
        self._print(f"Quantity: {prize.quantity}")
        self._print(f"Rules: {describe_rules(prize)}")

        round_winners: list[User] = []
        for k in range(1, prize.quantity + 1):
            if self._await_command() == "terminate":
                self._print("Round terminated manually. Remaining draws skipped.")
                break
            self._print(f"Currently drawing the {ordinal(k)} winner...")
            user = self.lottery.draw_winner(prize)
            if user is None:
                self._print("No eligible participants remain for this prize. Round ends early.")
                break
            self.result_manager.add_winner(user, prize)
            round_winners.append(user)
            self._print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        self.lottery.record_round_result(prize, round_winners)

        self._print(f"--- Round {idx} results ---")
        if round_winners:
            for position, user in enumerate(round_winners, start=1):
                self._print(f"{position}. {user.name} ({user.department})")
        else:
            self._print("No winners in this round.")

    def _show_winner_summary(self, prizes) -> None:
        grouped = self.result_manager.get_winners_by_prize(prizes)
        for prize in prizes:
            self._print(f"{prize.name}:")
            winners = grouped.get(prize.name, [])
            if not winners:
                self._print("  (no winners)")
            for winner in winners:
                self._print(f"  {winner.user.name} ({winner.user.department})")

    def _view_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not self.result_manager.get_winners():
            self._print("No results yet.")
            return
        self._show_winner_summary(prizes)

    def _export_results(self) -> None:
        if not self.result_manager.get_winners():
            self._print("No results to export yet.")
            return
        _, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        self._print(message)


def main() -> None:
    LotteryCLI().run()
