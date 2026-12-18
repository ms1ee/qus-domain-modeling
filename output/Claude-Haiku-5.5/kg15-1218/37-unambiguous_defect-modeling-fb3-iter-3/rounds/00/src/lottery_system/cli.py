"""Command-line interface controlling list loading, prize setup and the lottery process."""

from lottery_system.models import normalize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

SEPARATOR = "-" * 64


def ask(prompt):
    return input(prompt).strip()


def ask_yes_no(prompt):
    return ask(prompt).lower() in ("y", "yes")


def ordinal(number):
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemCLI:
    """Interactive controller for the whole lottery process."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users = []
        self.list_loaded = False

    # ----- main loop -----------------------------------------------------
    def run(self):
        print(SEPARATOR)
        print("  Company Team Building Event - Smart Lottery System")
        print(SEPARATOR)
        while True:
            print("\nMain Menu")
            print("  1. Load built-in default team building list")
            print("  2. Upload custom txt list")
            print("  3. View department groups")
            print("  4. Prize configuration")
            print("  5. Start lottery")
            print("  0. Exit")
            choice = ask("Select an option: ")
            if choice == "1":
                self._load_list(self.list_manager.load_default_list)
            elif choice == "2":
                path = ask("Enter txt file path: ").strip('"')
                if path:
                    self._load_list(lambda p=path: self.list_manager.load_custom_list(p))
                else:
                    print("No path entered.")
            elif choice == "3":
                self._show_groups()
            elif choice == "4":
                self._prize_menu()
            elif choice == "5":
                self._start_lottery()
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Invalid option, please try again.")

    # ----- list management -----------------------------------------------
    def _load_list(self, loader):
        users, errors = loader()
        valid_users, duplicates = self.list_manager.validate_users(users)

        print(f"Loaded {len(users)} entries.")
        for error in errors:
            print(f"  {error}")
        for dup in duplicates:
            print(
                f"  Duplicate Name at Line {dup.line_number}: {dup.name} ({dup.department}) "
                f"- name already listed earlier"
            )

        if errors or duplicates:
            print(
                f"Found {len(errors)} format error(s) and {len(duplicates)} duplicate(s). "
                f"Invalid and duplicate entries are removed."
            )
            if not ask_yes_no(
                f"Continue with {len(valid_users)} valid participant(s)? (y = continue, n = terminate upload): "
            ):
                print("Upload terminated. The previous list is kept.")
                return

        if not valid_users:
            print("No valid participants found. The list was not loaded.")
            return

        self.users = valid_users
        self.list_loaded = True
        print(f"List loaded: {len(valid_users)} valid participant(s).")
        self._show_groups()

    def _show_groups(self):
        if not self.list_loaded:
            print("No participant list loaded.")
            return
        counts = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for index, (group, count) in enumerate(counts.items(), start=1):
            print(f"  {index}. {group}: {count} people")

    # ----- prize configuration -------------------------------------------
    def _prize_menu(self):
        while True:
            print("\nPrize Configuration")
            self._print_prizes(self.prize_manager.get_prizes())
            print("  1. Load preset prize library")
            print("  2. Add custom prize")
            print("  3. Reorder prizes (lottery sequence)")
            print("  0. Back")
            choice = ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"  {error}")
                if not errors:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    @staticmethod
    def _print_prizes(prizes):
        if not prizes:
            print("  (no prizes configured)")
            return
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) or "-"
            drawer = prize.associated_drawer or "-"
            print(f"  {index}. {prize.name} | quantity: {prize.quantity} | drawer: {drawer} | avoid: {avoid}")

    def _ask_positive_int(self, prompt):
        while True:
            raw = ask(prompt)
            if raw.isdigit() and int(raw) > 0:
                return int(raw)
            print("Please enter a positive integer.")

    def _ask_groups(self):
        names = list(self.list_manager.get_group_info(self.users).keys())
        if names:
            print("Available groups:")
            for index, name in enumerate(names, start=1):
                print(f"  {index}. {name}")
        while True:
            raw = ask("Avoidance groups (comma-separated numbers or names, blank for none): ")
            if not raw:
                return []
            selected = []
            valid = True
            for token in [t.strip() for t in raw.split(",") if t.strip()]:
                if token.isdigit() and 1 <= int(token) <= len(names):
                    match = names[int(token) - 1]
                else:
                    match = next((n for n in names if normalize(n) == normalize(token)), None)
                if match is None:
                    print(f"Unknown group: {token}")
                    valid = False
                    break
                if match not in selected:
                    selected.append(match)
            if valid:
                return selected

    def _add_custom_prize(self):
        name = ask("Prize name: ")
        if not name:
            print("Prize name must not be empty.")
            return
        quantity = self._ask_positive_int("Quantity: ")
        groups = self._ask_groups()
        drawer = ask("Associated lottery person (blank for none): ") or None
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _reorder_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are needed to reorder.")
            return
        self._print_prizes(prizes)
        raw = ask(f"Enter new order as serial numbers (1-{len(prizes)}) separated by spaces: ")
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            print("Invalid input: please enter numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
            self._print_prizes(self.prize_manager.get_prizes())
        else:
            print(f"Invalid order: each serial number from 1 to {len(prizes)} must appear exactly once.")

    # ----- lottery process -----------------------------------------------
    def _start_lottery(self):
        if not self.list_loaded:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return

        self.result_manager = ResultManager()
        lottery = LotteryManager(self.users)

        for index, prize in enumerate(prizes, start=1):
            print(SEPARATOR)
            print(f"Round {index}/{len(prizes)}: {prize.name}")
            print(f"Quantity: {prize.quantity}")
            print(f"Rule: {lottery.describe_rule(prize)}")
            print("Press Enter to draw the next winner, or type 'pause' / 'terminate'.")
            round_winners = self._run_round(lottery, prize)
            lottery.finish_round(prize, round_winners)
            self._print_round_results(prize, round_winners)

        print(SEPARATOR)
        self._print_summary(prizes)

    def _run_round(self, lottery, prize):
        winners = []
        while len(winners) < prize.quantity:
            if not lottery.has_eligible(prize):
                print("No eligible participants remain for this prize. The round ends early.")
                break

            command = ask("> ").lower()
            if command == "pause":
                if self._pause_loop() == "terminate":
                    print("Round terminated. Remaining quantity is skipped.")
                    break
                continue
            if command == "terminate":
                print("Round terminated. Remaining quantity is skipped.")
                break
            if command == "continue":
                print("The lottery is already running.")
                continue
            if command != "":
                print("Unknown command. Press Enter to draw, or type 'pause' / 'terminate'.")
                continue

            position = len(winners) + 1
            print(f"Currently drawing the {ordinal(position)} winner...")
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize. The round ends early.")
                break
            winners.append(user)
            self.result_manager.add_winner(user, prize)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")
        return winners

    @staticmethod
    def _pause_loop():
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = ask("paused> ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return "continue"
            if command == "terminate":
                return "terminate"
            print("Please type 'continue' or 'terminate'.")

    @staticmethod
    def _print_round_results(prize, winners):
        print(f"Round results for {prize.name}:")
        if not winners:
            print("  (no winners)")
            return
        for index, user in enumerate(winners, start=1):
            print(f"  {index}. {user.name} ({user.department})")

    def _print_summary(self, prizes):
        print("FINAL WINNER LIST (by prize level, high to low)")
        grouped = self.result_manager.get_winners_by_prize(prizes)
        for prize_name, winners in grouped.items():
            print(f"\n{prize_name}")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  {winner.winning_order}. {winner.user.name} "
                    f"({winner.user.department}) - {winner.prize_name}"
                )
        print(SEPARATOR)
        if ask_yes_no("Export the winner list to a file? (y/n): "):
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)


def main():
    try:
        return LotterySystemCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the lottery system.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
