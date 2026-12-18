"""Command-line interface for the lottery system."""
from __future__ import annotations

from lottery_system.models import Prize, User, normalize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import Winner

MENU = """
========== Team Building Smart Lottery ==========
1. Load participant list (default / custom txt)
2. View department groups
3. Configure prizes
4. Start lottery
5. Exit
"""

PRIZE_MENU = """1. Load preset prizes
2. Add custom prize
3. Set prize order
0. Back"""


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotterySystemCLI:
    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.session: LotteryManager | None = None

    @staticmethod
    def ask(prompt: str) -> str:
        return input(prompt).strip()

    # ----- main loop -----------------------------------------------------
    def run(self) -> None:
        print("Welcome to the Team Building Smart Lottery System.")
        while True:
            print(MENU)
            choice = self.ask("Select an option: ")
            if choice == "1":
                self.load_list()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.configure_prizes()
            elif choice == "4":
                self.start_lottery()
            elif choice == "5":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ----- list management -----------------------------------------------
    def load_list(self) -> None:
        print("1. Built-in default team building list")
        print("2. Custom txt list (each line: Name,Department Group)")
        choice = self.ask("Select list source (1/2): ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self.ask("Enter txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Cancelled.")
            return

        valid = self.review_users(users, errors)
        if valid is None:
            print("Upload terminated. Previous list is unchanged.")
            return
        self.users = valid
        self.session = None
        print(f"Loaded {len(valid)} valid participant(s).")

    def review_users(self, users: list[User], errors: list[str]) -> list[User] | None:
        valid, duplicates = self.list_manager.validate_users(users)
        problems = list(errors) + [
            f"Duplicate Name: '{u.name}' ({u.department}) ignored, name already listed."
            for u in duplicates
        ]
        if not problems:
            return valid

        print(f"Found {len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        print(f"{len(valid)} valid participant(s) available.")
        while True:
            choice = self.ask(
                "Enter 'r' to remove invalid data and continue, "
                "or 't' to terminate upload: "
            ).lower()
            if choice == "r":
                return valid
            if choice == "t":
                return None
            print("Please enter 'r' or 't'.")

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Current valid department groups:")
        for index, (department, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {department}: {count} people")
        print(f"Total: {len(self.users)} people in {len(info)} groups")

    # ----- prize configuration -------------------------------------------
    def configure_prizes(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            self.print_prizes()
            print(PRIZE_MENU)
            choice = self.ask("Select an option: ")
            if choice == "1":
                for error in self.prize_manager.load_default_prizes():
                    print(f"  - {error}")
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def print_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("  (no prizes configured)")
            return
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"avoid groups: {avoid} | lottery person: {drawer}"
            )

    def read_positive_int(self, prompt: str) -> int:
        while True:
            raw = self.ask(prompt)
            if raw.isdigit() and int(raw) > 0:
                return int(raw)
            print("Please enter a positive integer.")

    def add_custom_prize(self) -> None:
        name = self.ask("Prize name: ")
        if not name:
            print("Prize name cannot be empty.")
            return
        quantity = self.read_positive_int("Quantity: ")
        avoid_groups = self.select_avoid_groups()
        drawer = self.ask("Associated lottery person (leave blank for none): ") or None
        try:
            self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
            print("Prize added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def select_avoid_groups(self) -> list[str]:
        source = self.users if self.users else self.list_manager.load_default_list()[0]
        groups = list(self.list_manager.get_group_info(source).keys())
        if not groups:
            return []
        print("Available department groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        while True:
            raw = self.ask(
                "Groups to avoid (numbers or names, comma-separated; blank for none): "
            )
            if not raw:
                return []
            selected: list[str] = []
            valid_selection = True
            for token in (part.strip() for part in raw.split(",")):
                if not token:
                    continue
                if token.isdigit() and 1 <= int(token) <= len(groups):
                    match = groups[int(token) - 1]
                else:
                    matches = [g for g in groups if normalize(g) == normalize(token)]
                    if not matches:
                        print(f"Unknown group: {token}")
                        valid_selection = False
                        break
                    match = matches[0]
                if match not in selected:
                    selected.append(match)
            if valid_selection:
                return selected

    def reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are needed to change the order.")
            return
        raw = self.ask(
            f"Enter new order as serial numbers 1-{len(prizes)} separated by spaces: "
        )
        try:
            order = [int(part) for part in raw.replace(",", " ").split()]
        except ValueError:
            print("Invalid input: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
        else:
            print(
                "Invalid order: each serial number from 1 to "
                f"{len(prizes)} must appear exactly once."
            )

    # ----- lottery process -----------------------------------------------
    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.session and self.session.result_manager.winners():
            answer = self.ask("A lottery has already been run. Start a new session? (y/n): ")
            if answer.lower() != "y":
                return

        self.session = LotteryManager(self.users)
        print("\n===== Lottery Start =====")
        for index, prize in enumerate(prizes, start=1):
            self.run_round(self.session, prize, index, len(prizes))

        self.show_summary(prizes)
        answer = self.ask("Export the winner list as CSV-format txt? (y/n): ")
        if answer.lower() == "y":
            _, message = self.session.result_manager.export_to_csv(prizes)
            print(message)

    def run_round(self, session: LotteryManager, prize: Prize, index: int, total: int) -> None:
        print(f"\n--- Round {index}/{total}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {session.describe_rule(prize)}")
        start = self.ask(
            "Press Enter to start this round (or type 'terminate' to skip it): "
        ).lower()
        if start == "terminate":
            print("Round skipped.")
            return

        round_winners: list[User] = []
        for position in range(1, prize.quantity + 1):
            print(f"Currently drawing the {ordinal(position)} winner...")
            winner = session.draw_one(prize)
            if winner is None:
                print("No eligible participants remain for this prize; round ends early.")
                break
            round_winners.append(winner)
            print(
                f"Congratulations {winner.name} ({winner.department}) "
                f"for winning {prize.name}"
            )
            if position == prize.quantity:
                break
            if self.after_draw_control() == "terminate":
                print("Round terminated by user.")
                break

        print(f"Round results for {prize.name}:")
        if round_winners:
            for user in round_winners:
                print(f"  - {user.name} ({user.department})")
        else:
            print("  (no winners)")

    def after_draw_control(self) -> str:
        """Handle process control between draws. Returns 'next' or 'terminate'."""
        while True:
            command = self.ask(
                "Press Enter for the next draw, 'pause' to pause, "
                "or 'terminate' to end this round: "
            ).lower()
            if command in ("", "next"):
                return "next"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume.")
                while True:
                    resume = self.ask("> ").lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        return "next"
                    if resume == "terminate":
                        return "terminate"
                    print("Type 'continue' to resume or 'terminate' to end this round.")
            print("Unknown command.")

    def show_summary(self, prizes: list[Prize]) -> None:
        if self.session is None:
            return
        grouped = self.session.result_manager.get_winners_by_prize(prizes)
        print("\n===== Final Winner List =====")
        for prize in prizes:
            print(f"{prize.name}:")
            winners: list[Winner] = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  - {winner.user.name} ({winner.user.department})")


def main() -> None:
    try:
        LotterySystemCLI().run()
    except (EOFError, KeyboardInterrupt):
        print("\nInput closed. Exiting.")
