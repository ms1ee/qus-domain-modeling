"""Interactive command-line interface for the lottery system."""

import re

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager


class ExitRequested(Exception):
    """Raised when input stream ends or the user exits."""


def ask(prompt: str = "") -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        raise ExitRequested()


def ask_yes_no(prompt: str) -> bool:
    while True:
        answer = ask(f"{prompt} (y/n): ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please enter y or n.")


def ask_positive_int(prompt: str) -> int:
    while True:
        raw = ask(prompt)
        if raw.isdigit() and int(raw) > 0:
            return int(raw)
        print("Please enter a positive integer.")


def ordinal(n: int) -> str:
    if 11 <= n % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class App:
    """Application controller."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []

    # ----- top level -----------------------------------------------------
    def run(self) -> None:
        print("=" * 60)
        print("Company Team Building Smart Lottery System")
        print("=" * 60)
        if not self.setup_user_list():
            print("Goodbye.")
            return
        self.main_menu()
        print("Goodbye.")

    # ----- list setup ----------------------------------------------------
    def setup_user_list(self) -> bool:
        while True:
            print("\nSelect participant list source:")
            print("  1. Built-in team building default list")
            print("  2. Upload custom txt list")
            print("  0. Exit")
            choice = ask("Choice: ")
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
                for error in errors:
                    print(error)
                if not users:
                    print("Default list is empty; please choose another source.")
                    continue
                self.users = users
                print(f"Loaded {len(users)} participants.")
                return True
            if choice == "2":
                if self.load_custom_list():
                    return True
                continue
            if choice == "0":
                return False
            print("Invalid choice.")

    def load_custom_list(self) -> bool:
        raw_path = ask("Enter the path of the txt list (blank to cancel): ")
        path = raw_path.strip().strip('"').strip("'")
        if not path:
            return False

        users, errors = self.list_manager.load_custom_list(path)
        format_errors = [e for e in errors if "Format Error" in e]
        other_errors = [e for e in errors if "Format Error" not in e]
        if other_errors:
            for error in other_errors:
                print(error)
            return False

        if format_errors:
            print("The following lines have format errors:")
            for error in format_errors:
                print(f"  {error}")
            if not ask_yes_no("Ignore these invalid lines and continue with valid data?"):
                print("Upload terminated.")
                return False

        if not users:
            print("No valid participants found in the file.")
            return False

        valid_users, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names detected (repeated entries):")
            for user in duplicates:
                print(f"  {user.name} ({user.department})")
            if not ask_yes_no("Remove duplicate entries (keep first occurrence) and continue?"):
                print("Upload terminated.")
                return False
            users = valid_users

        self.users = users
        print(f"Loaded {len(users)} participants.")
        self.show_groups()
        return True

    def show_groups(self) -> list[str]:
        info = self.list_manager.get_group_info(self.users)
        groups = sorted(info)
        print(f"Valid department groups ({len(groups)}):")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}: {info[group]} people")
        return groups

    # ----- main menu -----------------------------------------------------
    def main_menu(self) -> None:
        while True:
            print("\nMain menu:")
            print("  1. View department groups")
            print("  2. Configure prizes")
            print("  3. Start lottery")
            print("  0. Exit")
            choice = ask("Choice: ")
            if choice == "1":
                self.show_groups()
            elif choice == "2":
                self.configure_prizes()
            elif choice == "3":
                self.start_lottery()
            elif choice == "0":
                return
            else:
                print("Invalid choice.")

    # ----- prize configuration -------------------------------------------
    def configure_prizes(self) -> None:
        while True:
            print("\nPrize configuration:")
            print("  1. Load preset prize library")
            print("  2. Add custom prize")
            print("  3. Set avoidance groups for a prize")
            print("  4. Adjust lottery order")
            print("  5. View prizes")
            print("  0. Back")
            choice = ask("Choice: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(error)
                if not errors:
                    print("Preset prizes loaded.")
                self.show_prizes()
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.set_avoid_groups()
            elif choice == "4":
                self.adjust_order()
            elif choice == "5":
                self.show_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid choice.")

    def show_prizes(self) -> list:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return prizes
        print("Current lottery order:")
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "None"
            avoid = ", ".join(prize.avoid_groups) or "None"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {avoid}"
            )
        return prizes

    def select_groups(self, groups: list[str]) -> list[str]:
        while True:
            raw = ask("Select avoidance groups by number or name, comma-separated (blank for none): ")
            if not raw:
                return []
            selected: list[str] = []
            valid = True
            for token in [t.strip() for t in raw.split(",") if t.strip()]:
                if token.isdigit() and 1 <= int(token) <= len(groups):
                    name = groups[int(token) - 1]
                else:
                    matches = [g for g in groups if g.casefold() == token.casefold()]
                    if not matches:
                        print(f"Unknown group: {token}")
                        valid = False
                        break
                    name = matches[0]
                if name not in selected:
                    selected.append(name)
            if valid:
                return selected

    def add_custom_prize(self) -> None:
        name = ask("Prize name: ")
        if not name:
            print("Cancelled.")
            return
        quantity = ask_positive_int("Quantity: ")
        drawer = ask("Associated lottery person (blank for none): ") or None
        groups = self.show_groups()
        avoid = self.select_groups(groups)
        try:
            self.prize_manager.add_prize(name, quantity, avoid, drawer)
            print(f"Prize added: {name}")
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")

    def set_avoid_groups(self) -> None:
        prizes = self.show_prizes()
        if not prizes:
            return
        index = self.ask_index("Select prize number: ", len(prizes))
        prize = prizes[index - 1]
        groups = self.show_groups()
        selected = self.select_groups(groups)
        self.prize_manager.set_avoid_groups(prize.name, selected)
        print(f"Avoidance groups updated for {prize.name}.")

    def adjust_order(self) -> None:
        prizes = self.show_prizes()
        if len(prizes) < 2:
            print("At least two prizes are needed to adjust the order.")
            return
        raw = ask(f"Enter new order as serial numbers 1-{len(prizes)} separated by spaces (e.g. 2 1 3): ")
        tokens = [t for t in re.split(r"[\s,]+", raw) if t]
        if not all(t.isdigit() for t in tokens):
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes([int(t) for t in tokens]):
            print("Lottery order updated.")
            self.show_prizes()
        else:
            print("Invalid order: each serial number must be used exactly once.")

    def ask_index(self, prompt: str, count: int) -> int:
        while True:
            raw = ask(prompt)
            if raw.isdigit() and 1 <= int(raw) <= count:
                return int(raw)
            print(f"Please enter a number between 1 and {count}.")

    # ----- lottery -------------------------------------------------------
    def start_lottery(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Please configure prizes first.")
            return
        if not self.users:
            print("No participants loaded.")
            return

        lottery = LotteryManager(self.users)
        print("\nLottery started. Commands: Enter = draw next, pause, continue, terminate")
        for position, prize in enumerate(prizes, start=1):
            self.run_round(lottery, prize, position, len(prizes))

        print("\n" + "=" * 60)
        print("Final winner list (by prize level, then winning order)")
        print("=" * 60)
        grouped = lottery.result_manager.get_winners_by_prize(prizes)
        for prize_name, winners in grouped.items():
            print(f"\n{prize_name} ({len(winners)} winner(s))")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  {winner.order}. {winner.user.name} ({winner.user.department})"
                )

        if ask_yes_no("\nExport the winner list to a txt/CSV file?"):
            _, message = lottery.result_manager.export_to_csv(prizes)
            print(message)

    def run_round(self, lottery: LotteryManager, prize, position: int, total: int) -> None:
        print("\n" + "-" * 60)
        print(f"Round {position}/{total}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {lottery.describe_rules(prize)}")
        print("-" * 60)

        round_winners: list[User] = []
        while len(round_winners) < prize.quantity:
            next_no = len(round_winners) + 1
            command = ask(
                f"Press Enter to draw the {ordinal(next_no)} winner "
                f"(or type pause / terminate): "
            ).lower()

            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                if not self.wait_for_resume():
                    print("Round terminated.")
                    break
                continue
            if command == "terminate":
                print("Round terminated.")
                break
            if command == "continue":
                print("Lottery is not paused.")
                continue
            if command != "":
                print("Unknown command. Press Enter to draw, or use pause / terminate.")
                continue

            print(f"Currently drawing the {ordinal(next_no)} winner...")
            user = lottery.draw_next(prize)
            if user is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            round_winners.append(user)
            print(
                f"Congratulations {user.name} ({user.department}) for winning {prize.name}!"
            )

        lottery.complete_round(prize, round_winners)
        if round_winners:
            print(f"\nRound results for {prize.name} (winning order):")
            for index, user in enumerate(round_winners, start=1):
                print(f"  {index}. {user.name} ({user.department})")
        else:
            print(f"\nNo winners in round for {prize.name}.")

    def wait_for_resume(self) -> bool:
        while True:
            command = ask("[paused] 'continue' or 'terminate': ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            print("Please type 'continue' or 'terminate'.")


def main() -> int:
    try:
        App().run()
    except (ExitRequested, KeyboardInterrupt):
        print("\nProgram exited.")
    return 0
