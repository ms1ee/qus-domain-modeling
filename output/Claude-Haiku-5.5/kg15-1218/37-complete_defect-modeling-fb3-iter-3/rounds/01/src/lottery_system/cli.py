"""Command-line interface for the team building smart lottery system."""

from __future__ import annotations

import os

from lottery_system.constants import normalize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


MENU = """
========== Team Building Smart Lottery System ==========
1. Load built-in default participant list
2. Upload custom participant list (.txt, "Name,Department Group")
3. View department groups and member counts
4. Prize management
5. Reorder prize sequence
6. Start lottery
7. Export winner list
0. Exit
"""

PRIZE_MENU = """
--- Prize management ---
1. View prizes
2. Add custom prize
3. Load preset prize library
4. Configure avoidance groups and associated lottery person
0. Back
"""


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive console controller for the whole lottery process."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list = []
        self.lottery: LotteryManager | None = None
        self.results: ResultManager | None = None

    def _ask(self, prompt: str) -> str:
        return input(prompt)

    # ------------------------------------------------------------------ main loop
    def run(self) -> None:
        print("Welcome to the Team Building Smart Lottery System.")
        handlers = {
            "1": self._load_default,
            "2": self._load_custom,
            "3": self._show_groups,
            "4": self._prize_menu,
            "5": self._reorder_prizes,
            "6": self._start_lottery,
            "7": self._export,
        }
        while True:
            print(MENU)
            choice = self._ask("Select an option: ").strip()
            if choice == "0":
                print("Goodbye!")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    # ------------------------------------------------------------ list management
    def _load_default(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._apply_loaded_list(users, errors)

    def _load_custom(self) -> None:
        path = self._ask("Enter the path of the txt file: ").strip().strip('"')
        if not path:
            print("No path entered. Upload cancelled.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        self._apply_loaded_list(users, errors)

    def _apply_loaded_list(self, users, errors) -> None:
        valid, duplicates = self.list_manager.validate_users(users)
        issues = list(errors)
        for user in duplicates:
            issues.append(f"Duplicate Name: '{user.name}' ({user.department}) is already listed")

        if not issues:
            self.users = valid
            print(f"Loaded {len(valid)} participants successfully.")
            return

        print("Validation found the following issues:")
        for i, message in enumerate(issues, start=1):
            print(f"  {i}. {message}")
        print(f"{len(valid)} valid participant(s) found.")
        choice = self._ask(
            "Enter 'R' to remove invalid data and keep valid participants, "
            "or 'T' to terminate the upload: "
        ).strip().lower()
        if choice == "r":
            if valid:
                self.users = valid
                print(f"Invalid data removed. Loaded {len(valid)} participants.")
            else:
                print("No valid participants remain. Upload terminated; previous list kept.")
        else:
            print("Upload terminated. Previous participant list is kept.")

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded yet.")
            return
        info = self.list_manager.get_group_info(self.users)
        print(f"Valid groups: {len(info)} | Total participants: {len(self.users)}")
        for i, (department, count) in enumerate(info.items(), start=1):
            print(f"  {i}. {department}: {count} people")

    # ------------------------------------------------------------- prize config
    def _prize_menu(self) -> None:
        while True:
            print(PRIZE_MENU)
            choice = self._ask("Select an option: ").strip()
            if choice == "1":
                self._show_prizes()
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._load_presets()
            elif choice == "4":
                self._configure_prize()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Current lottery sequence:")
        for i, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) or "None"
            preset = " [preset]" if prize.is_preset else ""
            print(
                f"  {i}. {prize.name}{preset} | Quantity: {prize.quantity} | "
                f"Lottery person: {prize.associated_drawer or 'None'} | Avoid groups: {groups}"
            )

    def _ask_positive_int(self, prompt: str) -> int | None:
        while True:
            raw = self._ask(prompt).strip()
            if not raw:
                return None
            try:
                value = int(raw)
            except ValueError:
                print("Please enter a valid integer.")
                continue
            if value > 0:
                return value
            print("Please enter a positive integer.")

    def _ask_index(self, prompt: str, count: int) -> int | None:
        raw = self._ask(prompt).strip()
        if not raw:
            return None
        try:
            value = int(raw)
        except ValueError:
            print("Invalid number.")
            return None
        if 1 <= value <= count:
            return value - 1
        print("Number out of range.")
        return None

    def _select_groups(self) -> list[str]:
        groups = list(self.list_manager.get_group_info(self.users).keys()) if self.users else []
        if groups:
            print("Available department groups:")
            for i, name in enumerate(groups, start=1):
                print(f"  {i}. {name}")
        raw = self._ask(
            "Select avoidance groups (numbers or names, comma-separated; blank for none): "
        ).strip()
        selected: list[str] = []
        seen: set[str] = set()
        for token in (t.strip() for t in raw.split(",")):
            if not token:
                continue
            if token.isdigit() and groups:
                index = int(token)
                if 1 <= index <= len(groups):
                    name = groups[index - 1]
                else:
                    print(f"Ignored invalid group number {token}.")
                    continue
            else:
                name = token
            key = normalize(name)
            if key not in seen:
                seen.add(key)
                selected.append(name)
        return selected

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ").strip()
        if not name:
            print("Prize name cannot be empty. Cancelled.")
            return
        quantity = self._ask_positive_int("Prize quantity: ")
        if quantity is None:
            print("Invalid quantity. Cancelled.")
            return
        groups = self._select_groups()
        drawer = self._ask("Associated lottery person (blank for none): ").strip() or None
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")
            return
        print(f"Prize added: {prize.name} (quantity {prize.quantity}).")

    def _load_presets(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        if errors:
            for message in errors:
                print(message)
        else:
            print("Preset prize library loaded.")

    def _configure_prize(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        index = self._ask_index("Select the prize number to configure: ", len(prizes))
        if index is None:
            print("Cancelled.")
            return
        prize = prizes[index]
        print(f"Configuring '{prize.name}'. Current avoid groups: {', '.join(prize.avoid_groups) or 'None'}")
        groups = self._select_groups()
        drawer = self._ask(
            f"Associated lottery person (current: {prize.associated_drawer or 'None'}; blank for none): "
        ).strip() or None
        prize.avoid_groups = groups
        prize.associated_drawer = drawer
        print("Prize configuration updated.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = self._ask(
            "Enter the new order as serial numbers separated by spaces (e.g. 2 1 3), blank to cancel: "
        ).strip()
        if not raw:
            print("Cancelled.")
            return
        try:
            order = [int(x) for x in raw.replace(",", " ").split()]
        except ValueError:
            print("Invalid input. Please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
            self._show_prizes()
        else:
            print(f"Invalid order. Please list each serial number from 1 to {len(prizes)} exactly once.")

    # ---------------------------------------------------------------- lottery
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return
        if self.results is not None and self.results.winners:
            confirm = self._ask("A previous lottery exists and will be cleared. Start a new one? (y/n): ")
            if confirm.strip().lower() != "y":
                print("Lottery cancelled.")
                return

        self.lottery = LotteryManager(self.users)
        self.results = ResultManager()

        print("\nLottery sequence:")
        for i, prize in enumerate(prizes, start=1):
            print(f"  {i}. {prize.name} (quantity {prize.quantity})")

        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, prize)

        self._print_summary(prizes)

    def _run_round(self, round_no: int, prize) -> None:
        lottery = self.lottery
        results = self.results
        assert lottery is not None and results is not None

        print(f"\n===== Round {round_no}: {prize.name} =====")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {lottery.describe_rule(prize)}")
        available = lottery.eligible_count(prize)
        if available < prize.quantity:
            print(f"Warning: only {available} eligible participant(s) currently available.")

        lottery.begin_round(prize)
        round_winners = []
        paused = False
        drawn = 0

        while drawn < prize.quantity:
            if paused:
                cmd = self._ask("[PAUSED] Type 'continue' to resume or 'terminate' to end this round: ").strip().lower()
                if cmd == "continue":
                    paused = False
                    print("Lottery resumed.")
                elif cmd == "terminate":
                    print("Round terminated and skipped.")
                    break
                else:
                    print("Lottery is paused. Type 'continue' or 'terminate'.")
                continue

            print(f"Currently drawing the {ordinal(drawn + 1)} winner...")
            cmd = self._ask("Press Enter to draw, or type 'pause' / 'terminate': ").strip().lower()
            if cmd == "pause":
                paused = True
                print("Lottery paused.")
                continue
            if cmd == "terminate":
                print("Round terminated and skipped.")
                break
            if cmd:
                print("Unknown command.")
                continue

            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize.")
                break
            winner = results.add_winner(user, prize)
            round_winners.append(winner)
            drawn += 1
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        lottery.end_round(prize)

        print(f"\n--- Results of Round {round_no}: {prize.name} ---")
        if not round_winners:
            print("No winners in this round.")
        for i, winner in enumerate(round_winners, start=1):
            print(f"  {i}. {winner.user.name} ({winner.user.department})")

    def _print_summary(self, prizes) -> None:
        if self.results is None:
            return
        grouped = self.results.get_winners_by_prize(prizes)
        print("\n========== Complete Winner List ==========")
        print(f"{'Name':<20} {'Department':<28} Prize")
        for prize in prizes:
            for winner in sorted(grouped.get(prize.name, []), key=lambda w: w.winning_order):
                print(f"{winner.user.name:<20} {winner.user.department:<28} {prize.name}")
        if not self.results.winners:
            print("No winners were drawn.")

    # ----------------------------------------------------------------- export
    def _export(self) -> None:
        if self.results is None or not self.results.winners:
            print("No lottery results to export yet.")
            return
        _, message = self.results.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> None:
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExited.")
