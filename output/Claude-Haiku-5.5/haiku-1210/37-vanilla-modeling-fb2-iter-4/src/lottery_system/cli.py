"""Command-line interface for the team building smart lottery system."""

import sys

from lottery_system.models import Prize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import (
    FALLBACK_DRAWER,
    FALLBACK_GROUP,
    PROTECTED_DRAWERS,
    SPECIAL_DRAWER,
    LotteryManager,
    normalize,
)
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

CMD_NEXT = "next"
CMD_TERMINATE = "terminate"


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def parse_int_list(raw: str):
    """Parse numbers separated by commas and/or spaces. Returns None if invalid."""
    tokens = raw.replace(",", " ").split()
    if not tokens:
        return None
    try:
        return [int(token) for token in tokens]
    except ValueError:
        return None


def describe_rules(prize: Prize) -> str:
    rules = ["previous winners are excluded"]
    drawer = prize.associated_drawer
    if drawer and normalize(drawer) == normalize(SPECIAL_DRAWER):
        rules.append("special rule: avoidance groups are NOT applied")
    elif prize.avoid_groups:
        rules.append("avoided groups: " + ", ".join(prize.avoid_groups))
    else:
        rules.append("no avoided groups")
    if drawer and normalize(drawer) == normalize(FALLBACK_DRAWER):
        rules.append(
            f"fallback protection: if {' and '.join(PROTECTED_DRAWERS)} "
            f"had no {FALLBACK_GROUP} winner in their last two draws, "
            f"only {FALLBACK_GROUP} members are eligible"
        )
    return "; ".join(rules)


class LotteryCLI:
    """Interactive menu-driven controller."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users = []
        self.lottery_manager = None
        self.lottery_done = False

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def ask(prompt: str) -> str:
        return input(prompt).strip()

    def ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = self.ask(prompt)
            try:
                value = int(raw)
                if value > 0:
                    return value
            except ValueError:
                pass
            print("Please enter a positive integer.")

    def select_groups(self) -> list[str]:
        groups = list(self.list_manager.get_group_info(self.users).keys()) if self.users else []
        if not groups:
            print("No participant list loaded; no avoidance groups can be selected.")
            return []
        while True:
            print("Available department groups:")
            for index, group in enumerate(groups, start=1):
                print(f"  {index}. {group}")
            raw = self.ask("Select avoidance groups by number, separated by commas (blank = none): ")
            if not raw:
                return []
            numbers = parse_int_list(raw)
            if numbers is None or any(n < 1 or n > len(groups) for n in numbers):
                print("Invalid selection, please try again.")
                continue
            return [groups[n - 1] for n in dict.fromkeys(numbers)]

    # --------------------------------------------------------------- main loop
    def run(self):
        print("Welcome to the Team Building Smart Lottery System")
        while True:
            print("\n========== Main Menu ==========")
            print("1. Load participant list")
            print("2. View department groups")
            print("3. Prize configuration")
            print("4. Reorder prizes")
            print("5. Start lottery")
            print("6. View / export results")
            print("0. Exit")
            choice = self.ask("Select an option: ")
            if choice == "1":
                self.menu_load_list()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.menu_prizes()
            elif choice == "4":
                self.menu_reorder()
            elif choice == "5":
                self.run_lottery()
            elif choice == "6":
                self.menu_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ---------------------------------------------------------- list management
    def menu_load_list(self):
        print("\n--- Load Participant List ---")
        print("1. Built-in default team building list")
        print("2. Upload custom txt list (each line: Name,Department Group)")
        print("0. Back")
        choice = self.ask("Select an option: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
            self._review_and_apply(users, errors)
        elif choice == "2":
            path = self.ask("Enter the path of the txt file: ")
            users, errors = self.list_manager.load_custom_list(path)
            if not users and any(error.startswith("File Error") for error in errors):
                for error in errors:
                    print(error)
                print("Upload terminated. Previous list unchanged.")
                return
            self._review_and_apply(users, errors)

    def _review_and_apply(self, users, errors) -> bool:
        valid, duplicates = self.list_manager.validate_users(users)
        problems = list(errors) + [
            f"Duplicate Entry - {user.name} ({user.department}) appears more than once"
            for user in duplicates
        ]
        if problems:
            print(f"\nFound {len(problems)} problem(s):")
            for problem in problems:
                print(f"  - {problem}")
            print(f"{len(valid)} valid participant(s) can be kept.")
            while True:
                choice = self.ask("[r] Remove invalid data and continue   [t] Terminate upload: ").lower()
                if choice == "r":
                    break
                if choice == "t":
                    print("Upload terminated. Previous list unchanged.")
                    return False
                print("Please enter 'r' or 't'.")
        if not valid:
            print("No valid participants found; list unchanged.")
            return False
        self.users = valid
        print(f"Loaded {len(valid)} participant(s).")
        return True

    def show_groups(self):
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\n--- Department Groups ---")
        for department, count in info.items():
            print(f"  {department}: {count} member(s)")

    # ------------------------------------------------------------ prize config
    def menu_prizes(self):
        while True:
            print("\n--- Prize Configuration ---")
            print("1. Load preset prizes")
            print("2. Add custom prize")
            print("3. Set avoidance groups for a prize")
            print("4. View prizes")
            print("0. Back")
            choice = self.ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(f"Error: {error}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.set_prize_groups()
            elif choice == "4":
                self.show_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def add_custom_prize(self):
        name = self.ask("Prize name: ")
        if not name:
            print("Prize name cannot be empty.")
            return
        quantity = self.ask_positive_int("Quantity: ")
        drawer = self.ask("Associated lottery person (leave blank for none): ") or None
        groups = self.select_groups()
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def set_prize_groups(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.show_prizes()
        index = self.ask_positive_int("Enter the serial number of the prize: ")
        if index > len(prizes):
            print("Invalid serial number.")
            return
        groups = self.select_groups()
        self.prize_manager.set_avoid_groups(prizes[index - 1].name, groups)
        print("Avoidance groups updated.")

    def show_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\n--- Prize List (lottery order) ---")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) or "None"
            drawer = prize.associated_drawer or "None"
            print(f"{index}. {prize.name} | quantity: {prize.quantity} | "
                  f"lottery person: {drawer} | avoid groups: {avoid}")

    def menu_reorder(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.show_prizes()
        raw = self.ask("Enter the new order as serial numbers (e.g. 2 1 3): ")
        order = parse_int_list(raw)
        if order is None:
            print("Invalid input. Please enter serial numbers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self.show_prizes()
        else:
            print("Invalid order. Each serial number from 1 to N must appear exactly once.")

    # ---------------------------------------------------------------- lottery
    def run_lottery(self):
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return
        if self.lottery_done:
            print("The lottery has already been completed in this session.")
            return

        self.lottery_manager = LotteryManager(self.users)
        total = len(prizes)
        for round_no, prize in enumerate(prizes, start=1):
            self.run_round(round_no, total, prize)

        self.lottery_done = True
        print("\n=== Lottery completed ===")
        self.show_results(prizes)

    def _await_command(self) -> str:
        """Wait for user command before each draw. Returns CMD_NEXT or CMD_TERMINATE."""
        while True:
            command = self.ask("[Enter] next draw | 'pause' | 'terminate': ").lower()
            if command in ("", "continue"):
                return CMD_NEXT
            if command == "terminate":
                return CMD_TERMINATE
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = self.ask("(paused) ").lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        return CMD_NEXT
                    if resume == "terminate":
                        return CMD_TERMINATE
                    print("Unknown command. Use 'continue' or 'terminate'.")
            print("Unknown command.")

    def run_round(self, round_no: int, total: int, prize: Prize):
        print(f"\n===== Round {round_no}/{total}: {prize.name} =====")
        print(f"Quantity: {prize.quantity}")
        print(f"Lottery person: {prize.associated_drawer or 'None'}")
        print(f"Rules: {describe_rules(prize)}")

        records = []
        for index in range(1, prize.quantity + 1):
            if not self.lottery_manager.eligible_participants(prize):
                print("No eligible participants remain for this prize; round ends.")
                break
            if self._await_command() == CMD_TERMINATE:
                print("Round terminated manually; skipping remaining winners.")
                break
            print(f"Currently drawing the {ordinal(index)} winner...")
            user = self.lottery_manager.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize; round ends.")
                break
            record = self.result_manager.add_winner(user, prize)
            records.append(record)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        print(f"--- Round {round_no} results ---")
        if records:
            for position, record in enumerate(records, start=1):
                print(f"  {position}. {record.user.name} ({record.user.department}) - {record.prize_name}")
        else:
            print("  (no winners in this round)")

    # ---------------------------------------------------------------- results
    def show_results(self, prizes):
        by_prize = self.result_manager.get_winners_by_prize(prizes)
        print("\n=== Winner List (by prize level, then winning order) ===")
        for prize in sorted(prizes, key=lambda p: p.level):
            winners = by_prize.get(prize.name, [])
            print(f"\n[{prize.name}] ({len(winners)}/{prize.quantity} drawn)")
            if not winners:
                print("  (no winners)")
            for position, winner in enumerate(winners, start=1):
                print(f"  {position}. {winner.user.name} ({winner.user.department}) - {winner.prize_name}")

    def menu_results(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.show_results(prizes)
        if self.ask("Export results to file? (y/N): ").lower() in ("y", "yes"):
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)


def main():
    app = LotteryCLI()
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting the lottery system.")
    sys.exit(0)
