"""Command-line interface controlling the whole lottery process."""

from __future__ import annotations

from .models import User, sort_prizes_by_level
from .services.list_manager import ListManager
from .services.lottery_manager import LotteryManager
from .services.prize_manager import PrizeManager
from .services.result_manager import ResultManager

MAIN_MENU = """
==========================================
  Team Building Smart Lottery System
==========================================
1. Load participant list
2. View department groups
3. Prize configuration
4. Start lottery
5. View / export results
0. Exit
"""

PRIZE_MENU = """
--- Prize Configuration ---
1. View prizes
2. Load preset prizes
3. Add custom prize
4. Reorder prizes
0. Back
"""


def _ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryCLI:
    """Interactive command-line controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery_manager: LotteryManager | None = None
        self.result_manager = ResultManager()
        self.lottery_done = False

    # ----- helpers -----
    def _ask(self, prompt: str) -> str:
        return input(prompt).strip()

    def run(self) -> None:
        print(MAIN_MENU)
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
                self.results_menu()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ----- participant list -----
    def load_participants(self) -> None:
        print("1. Built-in default team building list")
        print("2. Upload custom txt list (format: Name,Department per line)")
        print("0. Cancel")
        choice = self._ask("Select a source: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        for error in errors:
            print(error)

        valid_users, duplicates = self.list_manager.validate_users(users)
        for duplicate in duplicates:
            print(
                f"Duplicate Name: '{duplicate.name}' ({duplicate.department}) "
                "was already listed and has been ignored."
            )

        if errors or duplicates:
            print(f"Found {len(errors)} format error(s) and {len(duplicates)} duplicate(s).")
            while True:
                action = self._ask(
                    "Enter 'r' to remove invalid data and continue, or 'q' to terminate upload: "
                ).lower()
                if action == "q":
                    print("Upload terminated. Participant list unchanged.")
                    return
                if action == "r":
                    break
                print("Invalid input, please enter 'r' or 'q'.")

        if not valid_users:
            print("No valid participants found. Participant list unchanged.")
            return

        self.users = valid_users
        self.lottery_manager = None
        self.lottery_done = False
        print(f"Loaded {len(valid_users)} participant(s).")
        self.show_groups()

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for group in sorted(info):
            print(f"  {group}: {info[group]} member(s)")

    # ----- prizes -----
    def prize_menu(self) -> None:
        while True:
            print(PRIZE_MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._view_prizes()
            elif choice == "2":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(error)
                if not errors:
                    print("Preset prizes loaded.")
            elif choice == "3":
                self._add_custom_prize()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize sequence:")
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "Any"
            groups = ", ".join(prize.avoid_groups) or "None"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {groups}"
            )

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            print("Prize name cannot be empty.")
            return
        try:
            quantity = int(self._ask("Quantity: "))
        except ValueError:
            print("Quantity must be an integer.")
            return
        drawer = self._ask("Associated lottery person (optional, Enter to skip): ") or None
        groups_text = self._ask("Avoidance groups, comma-separated (optional): ")
        avoid = [group.strip() for group in groups_text.split(",") if group.strip()]
        if self.users:
            known = {user.department for user in self.users}
            for group in avoid:
                if group not in known:
                    print(f"Warning: group '{group}' not found in the current participant list.")
        try:
            self.prize_manager.add_prize(name, quantity, avoid, drawer)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print("Prize added.")

    def _reorder_prizes(self) -> None:
        if not self.prize_manager.get_prizes():
            print("No prizes configured.")
            return
        self._view_prizes()
        text = self._ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(item) for item in text.replace(",", " ").split()]
        except ValueError:
            print("Invalid input, serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._view_prizes()
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # ----- lottery process -----
    def start_lottery(self) -> None:
        if not self.users:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.lottery_done:
            confirm = self._ask("A lottery has already been completed. Start a new one? (y/n): ")
            if confirm.lower() != "y":
                return

        self.lottery_manager = LotteryManager(self.users)
        self.result_manager = ResultManager()
        self.lottery_done = False

        print("\nDuring a round: press Enter to draw the next winner, type 'pause' to pause,")
        print("or 'terminate' to end the current round and skip to the next one.")

        total = len(prizes)
        for round_number, prize in enumerate(prizes, start=1):
            self._run_round(round_number, total, prize)

        self.lottery_done = True
        print("\nLottery process finished.")
        self._print_summary()
        choice = self._ask("Export the winner list now? (y/n): ")
        if choice.lower() == "y":
            self._export_results()

    def _run_round(self, round_number: int, total: int, prize) -> None:
        lottery = self.lottery_manager
        assert lottery is not None
        print(f"\n===== Round {round_number}/{total}: {prize.name} =====")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {lottery.describe_rules(prize)}")

        round_winners = []
        while len(round_winners) < prize.quantity:
            if lottery.eligible_count(prize) == 0:
                print("No eligible candidates remain for this prize; round ends early.")
                break

            command = self._ask("Press Enter to draw, or type 'pause' / 'terminate': ").lower()
            if command == "terminate":
                print("Round terminated by operator; skipping to the next round.")
                break
            if command == "pause":
                if not self._wait_while_paused():
                    print("Round terminated by operator; skipping to the next round.")
                    break
            elif command not in ("",):
                print("Unknown command. Press Enter to draw, 'pause' or 'terminate'.")
                continue

            position = len(round_winners) + 1
            print(f"Currently drawing the {_ordinal(position)} winner...")
            user = lottery.draw_winner(prize)
            if user is None:
                print("No eligible candidates remain for this prize; round ends early.")
                break
            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        lottery.finish_round(prize)

        print(f"\nRound {round_number} results ({prize.name}):")
        if not round_winners:
            print("  (no winners)")
        for winner in round_winners:
            print(
                f"  #{winner.winning_order} {winner.user.name} ({winner.user.department})"
            )

    def _wait_while_paused(self) -> bool:
        """Block until 'continue' (returns True) or 'terminate' (returns False)."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = self._ask("> ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            print("Please type 'continue' or 'terminate'.")

    # ----- results -----
    def results_menu(self) -> None:
        if not self.lottery_done:
            print("No completed lottery yet. Run the lottery first.")
            return
        self._print_summary()
        choice = self._ask("Export the winner list to a txt file? (y/n): ")
        if choice.lower() == "y":
            self._export_results()

    def _print_summary(self) -> None:
        prizes = sort_prizes_by_level(self.prize_manager.get_prizes())
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n===== Final Winner List =====")
        for prize in prizes:
            print(f"{prize.name}:")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
                continue
            for winner in winners:
                print(
                    f"  #{winner.winning_order} {winner.user.name} "
                    f"({winner.user.department})"
                )

    def _export_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        success, message = self.result_manager.export_to_csv(prizes)
        print(message if success else message)


def main() -> None:
    """Application entry point."""
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the lottery system.")
