"""Command-line interface for the team building lottery system."""

from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ordinal(n: int) -> str:
    """Return the English ordinal form of n (1st, 2nd, 11th, ...)."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive command-line controller."""

    MENU = """
========== Team Building Smart Lottery ==========
1. Load participant list
2. View department groups
3. Prize configuration
4. Start lottery
5. Export winner list (txt/CSV)
0. Exit
"""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users = []

    @staticmethod
    def ask(prompt: str = "") -> str:
        try:
            return input(prompt).strip()
        except EOFError:
            print()
            raise SystemExit(0)

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = self.ask(prompt)
            try:
                value = int(raw)
                if value > 0:
                    return value
            except ValueError:
                pass
            print("Please enter a positive integer.")

    # ----- main loop -----

    def run(self) -> None:
        print("Welcome to the Team Building Smart Lottery System.")
        while True:
            print(self.MENU)
            choice = self.ask("Select an option: ")
            if choice == "1":
                self.load_list()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.prize_menu()
            elif choice == "4":
                self.start_lottery()
            elif choice == "5":
                self.export_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ----- list management -----

    def load_list(self) -> None:
        print("1. Built-in default list\n2. Upload custom txt list")
        choice = self.ask("Select list source: ")

        if choice == "1":
            users, _ = self.list_manager.load_default_list()
            self.users = users
            print(f"Default list loaded: {len(users)} participants.")
            return

        if choice != "2":
            print("Invalid choice.")
            return

        path = self.ask("Enter path of txt file (each line: Name,Department Group): ")
        users, errors = self.list_manager.load_custom_list(path)
        if any(e.startswith("File Error") for e in errors):
            for e in errors:
                print(e)
            print("Upload terminated. Participant list unchanged.")
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self.users = valid
            print(f"Custom list loaded: {len(valid)} participants.")
            return

        print("Validation problems found:")
        for e in errors:
            print(f"  {e}")
        for d in duplicates:
            print(f"  Duplicate Name: {d.name} ({d.department}) - repeated entry")
        print(f"Valid participants: {len(valid)}")

        decision = self.ask(
            "Type 'remove' to delete invalid/duplicate data and load the valid entries, "
            "or 'terminate' to cancel the upload: "
        ).lower()
        if decision == "remove":
            self.users = valid
            print(f"Custom list loaded: {len(valid)} participants.")
        else:
            print("Upload terminated. Participant list unchanged.")

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for department, count in info.items():
            print(f"  {department}: {count} people")

    # ----- prize configuration -----

    def prize_menu(self) -> None:
        while True:
            print("\n--- Prize configuration ---")
            print("1. Load preset prizes\n2. Add custom prize\n3. View prizes\n4. Adjust prize order\n0. Back")
            choice = self.ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for e in errors:
                        print(f"Error: {e}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self.add_prize()
            elif choice == "3":
                self.show_prizes()
            elif choice == "4":
                self.reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def add_prize(self) -> None:
        name = self.ask("Prize name: ")
        quantity = self._ask_positive_int("Quantity: ")
        groups_raw = self.ask("Avoid groups (comma-separated, blank for none): ")
        drawer = self.ask("Associated lottery person (blank for none): ")
        groups = [g.strip() for g in groups_raw.split(",") if g.strip()]

        if self.users:
            known = self.list_manager.get_group_info(self.users)
            for g in groups:
                if g not in known:
                    print(f"Warning: group '{g}' does not exist in the current list.")

        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer or None)
        except ValueError as e:
            print(f"Error: {e}")
            return
        print(f"Prize added: {prize.name}")

    def show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for i, p in enumerate(prizes, 1):
            print(
                f"{i}. {p.name} | quantity: {p.quantity} | "
                f"avoid groups: {', '.join(p.avoid_groups) or 'None'} | "
                f"associated person: {p.associated_drawer or 'None'}"
            )

    def reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("Need at least two prizes to reorder.")
            return
        self.show_prizes()
        raw = self.ask(f"Enter new order as serial numbers (1-{len(prizes)}), e.g. '2 1 3': ")
        try:
            order = [int(x) for x in raw.replace(",", " ").split()]
        except ValueError:
            print("Invalid input.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self.show_prizes()
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # ----- lottery process -----

    def start_lottery(self) -> None:
        if not self.users:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.result_manager.get_all_winners():
            confirm = self.ask("Previous results exist and will be cleared. Continue? (y/n): ").lower()
            if confirm != "y":
                print("Lottery cancelled.")
                return
            self.result_manager = ResultManager()

        lottery = LotteryManager(self.users)
        print("\nLottery begins!")
        total = len(prizes)
        for index, prize in enumerate(prizes, 1):
            self.run_round(lottery, prize, index, total)

        self.show_final_results(prizes)

    def run_round(self, lottery: LotteryManager, prize, index: int, total: int) -> None:
        print(f"\n===== Round {index}/{total}: {prize.name} =====")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {lottery.describe_rules(prize)}")
        print("Commands: [Enter] draw next | 'pause' | 'terminate' (skip this round)")

        round_winners = []
        terminated = False
        while len(round_winners) < prize.quantity:
            command = self.ask("> ").lower()
            if command == "terminate":
                terminated = True
                break
            if command == "pause":
                if self.handle_pause() == "terminate":
                    terminated = True
                    break
            elif command != "":
                print("Unknown command.")
                continue

            position = len(round_winners) + 1
            print(f"Currently drawing the {ordinal(position)} winner...")
            winner = lottery.draw_one(prize)
            if winner is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            self.result_manager.add_winner(winner, prize)
            round_winners.append(winner)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")

        if terminated:
            remaining = prize.quantity - len(round_winners)
            print(f"Round terminated. Skipped {remaining} remaining award(s).")

        print(f"\nRound {index} results ({prize.name}):")
        if round_winners:
            for i, w in enumerate(round_winners, 1):
                print(f"  {i}. {w.name} ({w.department})")
        else:
            print("  No winners.")

    def handle_pause(self) -> str:
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = self.ask("(paused) > ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return "continue"
            if command == "terminate":
                return "terminate"
            print("Please type 'continue' or 'terminate'.")

    def show_final_results(self, prizes) -> None:
        print("\n===== Final winner list =====")
        if not self.result_manager.get_all_winners():
            print("No winners.")
            return
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("Name | Department | Prize")
        for p in prizes:
            for w in grouped.get(p.name, []):
                print(f"{w.user.name} | {w.user.department} | {p.name}")

    def export_results(self) -> None:
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> None:
    try:
        LotteryCLI().run()
    except KeyboardInterrupt:
        print("\nLottery interrupted. Exiting.")
