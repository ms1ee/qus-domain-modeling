"""Command-line interaction for the lottery system."""

from __future__ import annotations

from lottery_system.models import Prize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager, describe_rule
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

MAIN_MENU = """
========== Team Building Smart Lottery ==========
1. Load built-in default list
2. Load custom txt list
3. View department groups
4. Prize management
5. Start lottery
6. View winner results
7. Export results to txt
0. Exit
"""

PRIZE_MENU = """
---------- Prize Management ----------
1. Load default prize library
2. Add custom prize
3. Configure avoidance groups / lottery person
4. Reorder prizes
5. List prizes
0. Back
"""


def _ask(prompt: str) -> str:
    return input(prompt).strip()


def _ask_int(prompt: str) -> int | None:
    text = _ask(prompt)
    try:
        return int(text)
    except ValueError:
        return None


def ordinal(n: int) -> str:
    """Return an English ordinal such as 1st, 2nd, 3rd, 11th."""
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
        self.users: list = []
        self.lottery: LotteryManager | None = None
        self.lottery_done = False

    # ----- main loop -----------------------------------------------------

    def run(self) -> None:
        print("Welcome to the Team Building Smart Lottery System.")
        while True:
            print(MAIN_MENU)
            choice = _ask("Select an option: ")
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
                self._show_results()
            elif choice == "7":
                self._export_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ----- list management -----------------------------------------------

    def _set_users(self, users: list) -> None:
        self.users = list(users)
        self.lottery = None
        self.lottery_done = False
        self.result_manager = ResultManager()
        print(f"Participant list loaded: {len(self.users)} valid participants.")

    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        valid, duplicates = self.list_manager.validate_users(users)
        for message in errors:
            print(message)
        for user in duplicates:
            print(f"Duplicate ignored: {user.name} ({user.department})")
        self._set_users(valid)

    def _load_custom_list(self) -> None:
        path = _ask("Enter the path of the txt list (Name,Department Group per line): ")
        path = path.strip('"')
        users, errors = self.list_manager.load_custom_list(path)
        valid, duplicates = self.list_manager.validate_users(users)

        if errors:
            print("Problems found in the file:")
            for message in errors:
                print(f"  {message}")
        if duplicates:
            print("Duplicate names found (later occurrences):")
            for user in duplicates:
                print(f"  {user.name} ({user.department})")

        if errors or duplicates:
            choice = _ask(
                "Type 'remove' to discard invalid/duplicate data and continue, "
                "or 'terminate' to cancel the upload: "
            ).lower()
            if choice != "remove":
                print("Upload terminated. Current list unchanged.")
                return

        if not valid:
            print("No valid participants found. Current list unchanged.")
            return
        self._set_users(valid)

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for group, count in info.items():
            print(f"  {group}: {count} people")

    # ----- prize management ----------------------------------------------

    def _prize_menu(self) -> None:
        while True:
            print(PRIZE_MENU)
            choice = _ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for message in errors:
                    print(f"Error: {message}")
                if not errors:
                    print("Default prize library loaded.")
            elif choice == "2":
                self._add_prize()
            elif choice == "3":
                self._configure_prize()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                self._print_prizes(self.prize_manager.get_prizes())
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _print_prizes(self, prizes: list[Prize]) -> None:
        if not prizes:
            print("No prizes configured.")
            return
        print("Lottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Avoid groups: {avoid} | Lottery person: {drawer}"
            )

    def _add_prize(self) -> None:
        name = _ask("Prize name: ")
        quantity = _ask_int("Quantity: ")
        if quantity is None:
            print("Error: quantity must be an integer.")
            return
        groups_raw = _ask("Avoidance groups (comma separated, empty for none): ")
        drawer = _ask("Lottery person (empty for none): ")
        try:
            self.prize_manager.add_prize(
                name,
                quantity,
                [g for g in groups_raw.split(",")],
                drawer or None,
            )
            print("Prize added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _configure_prize(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prizes(prizes)
        position = _ask_int("Prize number to configure: ")
        if position is None or not 1 <= position <= len(prizes):
            print("Invalid prize number.")
            return
        if self.users:
            groups = ", ".join(self.list_manager.get_group_info(self.users).keys())
            print(f"Available groups: {groups}")
        groups_raw = _ask("Avoidance groups (comma separated, empty for none): ")
        drawer = _ask("Lottery person (empty for none, e.g. Li Bin): ")
        ok = self.prize_manager.update_prize_rules(
            position, [g for g in groups_raw.split(",")], drawer or None
        )
        print("Rules updated." if ok else "Error: could not update rules.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prizes(prizes)
        raw = _ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(x) for x in raw.split()]
        except ValueError:
            print("Error: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._print_prizes(self.prize_manager.get_prizes())
        else:
            print("Error: the order must contain every serial number exactly once.")

    # ----- lottery process -----------------------------------------------

    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return
        if self.lottery_done:
            print("The lottery has already been completed. Load a list to start again.")
            return
        if self.lottery is None:
            self.lottery = LotteryManager(self.users)

        print("\nLottery starts!")
        print("Commands: [Enter] draw next | 'pause' | 'terminate' (end current round)")
        for index, prize in enumerate(prizes, start=1):
            print(f"\n----- Round {index}/{len(prizes)} -----")
            print(f"Prize: {prize.name} | Quantity: {prize.quantity}")
            print(f"Rule: {describe_rule(prize)}")
            round_winners = self._run_round(prize)
            self.lottery.finish_round(prize, round_winners)
            print(f"Round {index} finished: {len(round_winners)}/{prize.quantity} drawn.")

        self.lottery_done = True
        print("\n===== Lottery finished. Winner list =====")
        self._print_summary(prizes)

    def _run_round(self, prize: Prize) -> list:
        winners: list = []
        while len(winners) < prize.quantity:
            command = _ask("[Enter]=draw next / pause / terminate: ").lower()
            if command == "pause":
                if not self._pause_loop():
                    break
                continue
            if command == "terminate":
                print("Current round terminated early.")
                break
            if command != "":
                print("Unknown command. Press Enter to draw, or type 'pause' / 'terminate'.")
                continue

            print(f"Currently drawing the {ordinal(len(winners) + 1)} winner...")
            user = self.lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize.")
                break
            winners.append(user)
            self.result_manager.add_winner(user, prize)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
        return winners

    def _pause_loop(self) -> bool:
        """Wait while paused. Returns True to resume, False to terminate the round."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = _ask("paused> ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                print("Current round terminated early.")
                return False
            print("Please type 'continue' or 'terminate'.")

    # ----- results -------------------------------------------------------

    def _print_summary(self, prizes: list[Prize]) -> None:
        grouped = self.result_manager.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            print("No winners yet.")
            return
        for prize_name, winners in grouped.items():
            print(f"\n{prize_name}:")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  {winner.user.name} ({winner.user.department})")

    def _show_results(self) -> None:
        self._print_summary(self.prize_manager.get_prizes())

    def _export_results(self) -> None:
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> None:
    """Run the interactive lottery application."""
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting lottery system.")
