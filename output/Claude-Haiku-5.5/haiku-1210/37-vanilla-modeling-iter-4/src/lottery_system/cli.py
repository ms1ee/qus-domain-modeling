"""Command-line interface controlling the lottery process."""

from __future__ import annotations

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager

MAIN_MENU = """
========== Team Building Smart Lottery ==========
1. Load participant list
2. View department groups
3. Prize configuration
4. Start lottery
5. View winner summary
6. Export winner list
0. Exit"""

PRIZE_MENU = """
---------- Prize Configuration ----------
1. View prizes
2. Load preset prizes
3. Add custom prize
4. Reorder prizes
0. Back"""


def ordinal(n: int) -> str:
    """Return the English ordinal for n (1st, 2nd, 3rd, 11th, ...)."""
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
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self.last_prizes: list[Prize] = []

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _ask(self, prompt: str) -> str:
        return input(prompt).strip()

    def _group_info(self) -> dict[str, int]:
        return self.list_manager.get_group_info(self.users)

    def _print_groups(self) -> None:
        info = self._group_info()
        if not info:
            print("No participant list loaded.")
            return
        print("Department groups:")
        for index, (group, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {group}: {count} people")

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        actions = {
            "1": self.load_participants,
            "2": self.show_groups,
            "3": self.prize_menu,
            "4": self.start_lottery,
            "5": self.show_summary,
            "6": self.export_results,
        }
        while True:
            print(MAIN_MENU)
            choice = self._ask("Select an option: ")
            if choice == "0":
                print("Goodbye!")
                return
            action = actions.get(choice)
            if action is None:
                print("Invalid option.")
                continue
            action()

    # ------------------------------------------------------------------
    # List management
    # ------------------------------------------------------------------
    def load_participants(self) -> None:
        print("1. Built-in default list")
        print("2. Custom txt file (each line: Name,Department Group)")
        print("0. Cancel")
        choice = self._ask("Select source: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter txt file path: ")
            if not path:
                print("No path given.")
                return
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        for error in errors:
            print(error)
        valid, duplicates = self.list_manager.validate_users(users)
        for dup in duplicates:
            print(f"Duplicate Name: '{dup.name}' ({dup.department}) appears more than once; it will be ignored.")

        if errors or duplicates:
            print(f"Found {len(errors)} format error(s) and {len(duplicates)} duplicate(s).")
            while True:
                cmd = self._ask(
                    "Type 'remove' to drop invalid data and continue, "
                    "or 'terminate' to abort the upload: "
                ).casefold()
                if cmd == "remove":
                    users = valid
                    break
                if cmd == "terminate":
                    print("Upload terminated. The previous list is kept.")
                    return
                print("Please type 'remove' or 'terminate'.")
        else:
            users = valid

        if not users:
            print("No valid participants were loaded.")
            return
        self.users = users
        print(f"Loaded {len(users)} participants.")
        self._print_groups()

    def show_groups(self) -> None:
        self._print_groups()

    # ------------------------------------------------------------------
    # Prize configuration
    # ------------------------------------------------------------------
    def prize_menu(self) -> None:
        actions = {
            "1": self.show_prizes,
            "2": self.load_preset_prizes,
            "3": self.add_custom_prize,
            "4": self.reorder_prizes,
        }
        while True:
            print(PRIZE_MENU)
            choice = self._ask("Select an option: ")
            if choice == "0":
                return
            action = actions.get(choice)
            if action is None:
                print("Invalid option.")
                continue
            action()

    def show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Prize order:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {drawer} | avoid groups: {avoid}"
            )

    def load_preset_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        for error in errors:
            print(error)
        print("Preset prizes loaded.")

    def _select_groups(self) -> list[str]:
        groups = list(self._group_info().keys())
        if groups:
            print("Available groups:")
            for index, group in enumerate(groups, start=1):
                print(f"  {index}. {group}")
        raw = self._ask("Avoidance groups (comma-separated numbers or names, blank for none): ")
        selected: list[str] = []
        for token in (t.strip() for t in raw.split(",")):
            if not token:
                continue
            if token.isdigit() and groups and 1 <= int(token) <= len(groups):
                name = groups[int(token) - 1]
            else:
                name = token
            if name not in selected:
                selected.append(name)
        return selected

    def add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            print("Prize name must not be empty.")
            return
        qty_text = self._ask("Quantity: ")
        if not qty_text.isdigit() or int(qty_text) < 1:
            print("Quantity must be a positive integer.")
            return
        groups = self._select_groups()
        drawer = self._ask("Associated lottery person (blank for none): ") or None
        try:
            self.prize_manager.add_prize(name, int(qty_text), groups, drawer)
        except ValueError as exc:
            print(exc)
            return
        print("Prize added.")

    def reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.show_prizes()
        raw = self._ask("Enter new order as current serial numbers (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            print("Invalid order: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self.show_prizes()
        else:
            print(f"Invalid order: must be a permutation of 1..{len(prizes)}.")

    # ------------------------------------------------------------------
    # Lottery process
    # ------------------------------------------------------------------
    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return

        self.lottery = LotteryManager(self.users)
        self.last_prizes = prizes
        print("\n===== Lottery started =====")
        print("Commands during a round: Enter = draw next, 'pause', 'terminate'.")
        for number, prize in enumerate(prizes, start=1):
            self._run_round(number, prize)
        print("\n===== Lottery finished =====")
        self.show_summary()
        if self._ask("Export the winner list now? (y/n): ").casefold() in ("y", "yes"):
            self.export_results()

    def _read_command(self, prompt: str) -> str:
        return self._ask(prompt).casefold()

    def _wait_before_draw(self) -> bool:
        """Handle process control. Returns False if the current round is terminated."""
        while True:
            cmd = self._read_command("Press Enter to draw the next winner (or 'pause' / 'terminate'): ")
            if cmd in ("", "continue"):
                return True
            if cmd == "terminate":
                return False
            if cmd == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    sub = self._read_command("[paused] > ")
                    if sub == "continue":
                        print("Lottery resumed.")
                        return True
                    if sub == "terminate":
                        return False
                    print("While paused, type 'continue' or 'terminate'.")
            print("Unknown command. Use Enter, 'pause' or 'terminate'.")

    def _run_round(self, number: int, prize: Prize) -> None:
        assert self.lottery is not None
        print(f"\n--- Round {number}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {self.lottery.describe_rule(prize)}")

        if self.lottery.eligible_count(prize) == 0:
            print("No eligible participants for this prize. Round skipped.")
            self.lottery.finish_round(prize, [])
            return

        winners: list[User] = []
        while len(winners) < prize.quantity:
            if not self._wait_before_draw():
                print("Round terminated by operator.")
                break
            position = len(winners) + 1
            print(f"Currently drawing the {ordinal(position)} winner...")
            user = self.lottery.draw_next(prize)
            if user is None:
                print("No eligible participants remain. Round ends early.")
                break
            winners.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        self.lottery.finish_round(prize, winners)
        print(f"Round {number} complete: {len(winners)}/{prize.quantity} winner(s) drawn.")

    def show_summary(self) -> None:
        if self.lottery is None or not self.last_prizes:
            print("No lottery results yet.")
            return
        grouped = self.lottery.result_manager.get_winners_by_prize(self.last_prizes)
        print("\n========== Winner List ==========")
        for prize_name, winners in grouped.items():
            print(f"\n[{prize_name}]")
            if not winners:
                print("  (no winners)")
                continue
            for index, winner in enumerate(winners, start=1):
                print(
                    f"  {index}. {winner.user.name} ({winner.user.department}) - {prize_name}"
                )

    def export_results(self) -> None:
        if self.lottery is None or not self.last_prizes:
            print("No lottery results to export.")
            return
        _, message = self.lottery.result_manager.export_to_csv(self.last_prizes)
        print(message)


def main() -> None:
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
