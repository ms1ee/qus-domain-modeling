"""Command-line interaction for the lottery system."""

from __future__ import annotations

from lottery_system.console import InputReader
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager
from lottery_system.models import Prize, User
from lottery_system.utils import ordinal

MENU_TEXT = """
========== Team Building Smart Lottery ==========
1. Load participant list
2. View department groups
3. Prize configuration
4. Adjust prize order
5. Start lottery
6. View winner summary
7. Export winner list
0. Exit
=================================================="""


class LotteryApp:
    """Interactive console application."""

    def __init__(self, reader: InputReader | None = None,
                 draw_interval: float = 0.5, rng=None) -> None:
        self.reader = reader if reader is not None else InputReader()
        self.draw_interval = draw_interval
        self._rng = rng
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.results = ResultManager()
        self.run_prizes: list[Prize] = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ helpers
    def _ask(self, prompt: str) -> str:
        line = self.reader.get_line(prompt)
        if line is None:
            raise EOFError
        return line.strip()

    # --------------------------------------------------------------- main loop
    def run(self) -> None:
        self.reader.start()
        dispatch = {
            "1": self._load_participants,
            "2": self._show_groups,
            "3": self._prize_menu,
            "4": self._reorder_prizes,
            "5": self._start_lottery,
            "6": self._show_summary_option,
            "7": self._export,
        }
        try:
            while True:
                print(MENU_TEXT)
                choice = self._ask("Select an option: ")
                if choice == "0":
                    print("Goodbye!")
                    break
                action = dispatch.get(choice)
                if action is None:
                    print("Invalid option, please try again.")
                    continue
                action()
        except EOFError:
            print("\nInput closed. Exiting.")

    # ------------------------------------------------------- list management
    def _load_participants(self) -> None:
        print("1. Built-in default list\n2. Upload custom txt list\n0. Back")
        mode = self._ask("Choose load mode: ")
        if mode == "1":
            users, errors = self.list_manager.load_default_list()
        elif mode == "2":
            path = self._ask("Enter txt file path (lines: Name,Department Group): ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        for error in errors:
            print(error)

        valid_users, duplicates = self.list_manager.validate_users(users)
        for dup in duplicates:
            print(f"Duplicate Name: '{dup.name}' ({dup.department}) appears more than once and was ignored.")

        if errors or duplicates:
            while True:
                decision = self._ask(
                    "Type 'remove' to remove invalid/duplicate data and continue, "
                    "or 'terminate' to abort the upload: ").lower()
                if decision == "terminate":
                    print("Upload terminated. Participant list unchanged.")
                    return
                if decision == "remove":
                    break
                print("Please type 'remove' or 'terminate'.")

        if not valid_users:
            print("No valid participants found. Participant list unchanged.")
            return

        self.users = valid_users
        print(f"Loaded {len(self.users)} participants.")
        self._show_groups()

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nValid department groups:")
        for department, count in info.items():
            print(f"  - {department}: {count} people")
        print(f"Total: {len(self.users)} participants in {len(info)} groups")

    # ----------------------------------------------------- prize configuration
    def _prize_menu(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            print("1. Load preset prizes\n2. Add custom prize\n"
                  "3. Set avoidance groups for a prize\n4. View prizes\n0. Back")
            choice = self._ask("Select: ")
            if choice == "0":
                return
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"Note: {error}")
                print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._set_avoid_groups()
            elif choice == "4":
                self._show_prizes()
            else:
                print("Invalid option, please try again.")

    def _available_groups_text(self) -> str:
        if not self.users:
            return "(no participant list loaded)"
        return ", ".join(self.list_manager.get_group_info(self.users).keys())

    def _add_custom_prize(self) -> None:
        print(f"Available groups: {self._available_groups_text()}")
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Error: quantity must be a positive integer.")
            return
        drawer = self._ask("Associated lottery person (blank for none): ")
        groups_text = self._ask("Avoidance groups, comma-separated (blank for none): ")
        groups = [g.strip() for g in groups_text.split(",") if g.strip()]
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer or None)
            print(f"Prize added: {prize.name} (quantity {prize.quantity})")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask("Enter the serial number of the prize: ")
        try:
            index = int(text)
        except ValueError:
            print("Invalid serial number.")
            return
        if not 1 <= index <= len(prizes):
            print("Serial number out of range.")
            return
        print(f"Available groups: {self._available_groups_text()}")
        groups_text = self._ask("Avoidance groups, comma-separated (blank to clear): ")
        groups = [g.strip() for g in groups_text.split(",") if g.strip()]
        if self.prize_manager.set_avoid_groups(prizes[index - 1].name, groups):
            print("Avoidance groups updated.")
        else:
            print("Failed to update avoidance groups.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nCurrent lottery sequence:")
        for number, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(f"  {number}. {prize.name} | quantity: {prize.quantity} | "
                  f"level: {prize.level} | drawer: {drawer} | avoid: {groups}")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are needed to adjust the order.")
            return
        self._show_prizes()
        text = self._ask("Enter the new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(part) for part in text.replace(",", " ").split()]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._show_prizes()
        else:
            print(f"Invalid order: please use each number from 1 to {len(prizes)} exactly once.")

    # ------------------------------------------------------- lottery process
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return
        confirm = self._ask("Start the lottery now? (y/n): ").lower()
        if confirm not in ("y", "yes"):
            return

        self.results = ResultManager()
        self.lottery = LotteryManager(self.users, rng=self._rng)
        self.run_prizes = prizes

        print("\nLottery started. Commands: pause | continue | terminate")
        for number, prize in enumerate(prizes, start=1):
            self._run_round(number, len(prizes), prize)

        print("\nAll lottery rounds completed.")
        self._print_summary()

    def _run_round(self, number: int, total: int, prize: Prize) -> None:
        assert self.lottery is not None
        print(f"\n=== Round {number}/{total}: {prize.name} ===")
        print(f"Quantity: {prize.quantity} | Rule: {self.lottery.describe_rule(prize)}")

        drawn = 0
        paused = False
        round_winners: list[User] = []

        while drawn < prize.quantity:
            command = self.reader.poll(self.draw_interval)
            if command is not None:
                command = command.strip().lower()
                if command == "pause":
                    if paused:
                        print("Lottery is already paused.")
                    else:
                        paused = True
                        print("[Paused] Type 'continue' to resume or 'terminate' to skip this round.")
                elif command == "continue":
                    if paused:
                        paused = False
                        print("[Resumed] Drawing continues.")
                    else:
                        print("Lottery is not paused.")
                elif command == "terminate":
                    print("[Terminated] Current round ended early; moving on.")
                    break
                elif command == "":
                    pass
                else:
                    print(f"Unknown command '{command}'. Available: pause, continue, terminate.")
                continue

            if paused:
                if self.reader.closed:
                    print("Input closed; ending current round.")
                    break
                continue

            user = self.lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize.")
                break
            drawn += 1
            self.results.add_winner(user, prize)
            round_winners.append(user)
            print(f"Currently drawing the {ordinal(drawn)} winner...")
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        self.lottery.record_round_result(prize, round_winners)
        print(f"Round {number} finished: {len(round_winners)} of {prize.quantity} winner(s) drawn.")

    # ----------------------------------------------------- results and export
    def _show_summary_option(self) -> None:
        if not self.results.get_all_winners():
            print("No lottery results yet.")
            return
        self._print_summary()

    def _print_summary(self) -> None:
        grouped = self.results.get_winners_by_prize(self.run_prizes)
        print("\n========== Winner Summary ==========")
        for prize_name, winners in grouped.items():
            print(f"\n[{prize_name}]")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  {winner.winning_order:>3}. {winner.user.name} "
                      f"({winner.user.department}) - {winner.prize_name}")
        print("====================================")

    def _export(self) -> None:
        if not self.results.get_all_winners():
            print("No lottery results to export.")
            return
        success, message = self.results.export_to_csv(self.run_prizes)
        print(message if success else f"Error: {message}")
