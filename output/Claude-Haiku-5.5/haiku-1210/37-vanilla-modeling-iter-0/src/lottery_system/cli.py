"""Command-line interface for the team building lottery system."""

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, sort_prizes_by_level

MAIN_MENU = """
==== Company Team Building Smart Lottery ====
1. Load participant list
2. View department groups
3. Manage prizes
4. Start lottery
5. View results / export
0. Exit"""

PRIZE_MENU = """
---- Prize Management ----
1. Load preset prizes
2. Show prizes
3. Add custom prize
4. Set avoidance groups for a prize
5. Reorder prizes
0. Back"""


def _ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryApp:
    """Interactive command-line application."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.result_manager: ResultManager | None = None
        self.result_prizes = []

    # ----- helpers -------------------------------------------------------
    def _ask(self, prompt: str) -> str:
        return input(prompt).strip()

    def run(self) -> None:
        print("Welcome to the Team Building Smart Lottery System.")
        while True:
            print(MAIN_MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._load_participants()
            elif choice == "2":
                self._show_groups()
            elif choice == "3":
                self._manage_prizes()
            elif choice == "4":
                self._start_lottery()
            elif choice == "5":
                self._view_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ----- participants --------------------------------------------------
    def _load_participants(self) -> None:
        print("1. Built-in default list")
        print("2. Custom txt file (each line: Name,Department Group)")
        choice = self._ask("Select a loading mode: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter the txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
            if errors:
                print("Validation issues found:")
                for error in errors:
                    print(f"  - {error}")
                print(f"{len(users)} valid participant(s) available.")
                decision = self._ask(
                    "Enter 'r' to remove invalid data and continue, "
                    "'q' to terminate the upload: "
                ).lower()
                if decision != "r":
                    print("Upload terminated. Participant list unchanged.")
                    return
        else:
            print("Invalid option.")
            return

        if not users:
            print("No valid participants were loaded.")
            return

        self.users = users
        self.result_manager = None
        self.result_prizes = []
        print(f"Loaded {len(users)} participant(s).")

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for department, count in info.items():
            print(f"  {department}: {count} person(s)")
        print(f"Total groups: {len(info)}, total participants: {len(self.users)}")

    # ----- prizes --------------------------------------------------------
    def _manage_prizes(self) -> None:
        while True:
            print(PRIZE_MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(f"  - {error}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._show_prizes()
            elif choice == "3":
                self._add_custom_prize()
            elif choice == "4":
                self._set_avoid_groups()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nLottery sequence:")
        for index, prize in enumerate(prizes, 1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {avoid}"
            )

    def _select_groups(self) -> list[str]:
        groups = sorted({user.department for user in self.users})
        if not groups:
            print("No participant list loaded; no group options available.")
            return []
        print("Available groups:")
        for index, group in enumerate(groups, 1):
            print(f"  {index}. {group}")
        raw = self._ask("Enter group numbers separated by commas (blank for none): ")
        selected: list[str] = []
        for token in raw.replace(" ", "").split(","):
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(groups):
                group = groups[int(token) - 1]
                if group not in selected:
                    selected.append(group)
            else:
                print(f"Ignored invalid selection: {token}")
        return selected

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            print("Prize name cannot be empty.")
            return
        raw_quantity = self._ask("Prize quantity: ")
        if not raw_quantity.isdigit() or int(raw_quantity) <= 0:
            print("Quantity must be a positive integer.")
            return
        drawer = self._ask("Associated lottery person (blank for none): ") or None
        groups = self._select_groups()
        try:
            self.prize_manager.add_prize(name, int(raw_quantity), groups, drawer)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print(f"Prize '{name}' added.")

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw_index = self._ask("Enter the prize number: ")
        if not raw_index.isdigit() or not (1 <= int(raw_index) <= len(prizes)):
            print("Invalid prize number.")
            return
        groups = self._select_groups()
        self.prize_manager.set_avoid_groups(int(raw_index) - 1, groups)
        print("Avoidance groups updated.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = self._ask(
            "Enter the new order as serial numbers separated by spaces or commas: "
        )
        tokens = raw.replace(",", " ").split()
        try:
            order = [int(token) for token in tokens]
        except ValueError:
            print("Invalid input: please enter numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
        else:
            print("Invalid order: each serial number must be used exactly once.")

    # ----- lottery -------------------------------------------------------
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return

        lottery = LotteryManager(self.users)
        results = ResultManager()
        print(f"\nThe lottery has {len(prizes)} round(s).")
        self._ask("Press Enter to start the lottery...")

        for index, prize in enumerate(prizes, 1):
            print("\n" + "=" * 60)
            print(f"Round {index}/{len(prizes)}: {prize.name}")
            print(f"Quantity: {prize.quantity}")
            print(f"Rule: {lottery.describe_rule(prize)}")
            print("=" * 60)

            winners = self._run_round(prize, lottery, results)
            lottery.finish_round(prize, winners)

            print(f"\nResults of Round {index}:")
            if not winners:
                print("  (no winners)")
            for position, user in enumerate(winners, 1):
                print(f"  {position}. {user.name} ({user.department})")

        self.result_manager = results
        self.result_prizes = prizes
        print("\nAll lottery rounds completed.")
        self._print_summary(results, prizes)
        if self._ask("Export the results now? (y/n): ").lower() == "y":
            self._export()

    def _await_command(self) -> str:
        """Wait for operator input before a draw. Returns 'draw' or 'terminate'."""
        paused = False
        while True:
            if paused:
                command = self._ask(
                    "Paused. Type 'continue' to resume or 'terminate' to end this round: "
                ).lower()
            else:
                command = self._ask(
                    "Press Enter to draw next, or type 'pause' / 'terminate': "
                ).lower()

            if command == "terminate":
                return "terminate"

            if paused:
                if command == "continue":
                    print("Lottery resumed.")
                    return "draw"
                print("Unknown command. Type 'continue' or 'terminate'.")
            else:
                if command == "":
                    return "draw"
                if command == "pause":
                    paused = True
                    print("Lottery paused.")
                elif command == "continue":
                    print("The lottery is not paused.")
                else:
                    print("Unknown command.")

    def _run_round(self, prize, lottery, results) -> list[User]:
        winners: list[User] = []
        for position in range(1, prize.quantity + 1):
            if self._await_command() == "terminate":
                print("Current round terminated; remaining winners for this prize are skipped.")
                break
            print(f"Currently drawing the {_ordinal(position)} winner...")
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize; the round ends.")
                break
            results.add_winner(user, prize)
            winners.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")
        return winners

    def _print_summary(self, results, prizes) -> None:
        ordered = sort_prizes_by_level(prizes)
        grouped = results.get_winners_by_prize(ordered)
        print("\n========== FINAL WINNER LIST ==========")
        for prize in ordered:
            winners = grouped.get(prize.name, [])
            print(f"\n{prize.name} ({len(winners)}/{prize.quantity} drawn)")
            if not winners:
                print("  (no winners)")
            for position, winner in enumerate(winners, 1):
                print(
                    f"  {position}. {winner.user.name} ({winner.user.department}) "
                    f"at {winner.winning_time:%Y-%m-%d %H:%M:%S}"
                )

    def _view_results(self) -> None:
        if self.result_manager is None:
            print("No lottery results yet.")
            return
        self._print_summary(self.result_manager, self.result_prizes)
        if self._ask("Export the results now? (y/n): ").lower() == "y":
            self._export()

    def _export(self) -> None:
        if self.result_manager is None:
            print("No lottery results to export.")
            return
        _, message = self.result_manager.export_to_csv(self.result_prizes)
        print(message)


def main() -> None:
    """Entry point for the command-line application."""
    try:
        LotteryApp().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting the lottery system.")


if __name__ == "__main__":
    main()
