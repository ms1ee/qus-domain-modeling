"""Command-line interface for the lottery process."""
from __future__ import annotations

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager, describe_prize_rules
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def _ask(prompt: str = "") -> str:
    return input(prompt).strip()


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryApp:
    """Interactive application controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []

    # ------------------------------------------------------------------ menus
    def run(self) -> None:
        print("=== Company Team Building Smart Lottery System ===")
        while True:
            print("\nMain Menu")
            print("1. Load participant list")
            print("2. View department groups")
            print("3. Configure prizes")
            print("4. Start lottery")
            print("5. View / export results")
            print("0. Exit")
            choice = _ask("Select: ")
            if choice == "1":
                self.load_participants()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.prize_menu()
            elif choice == "4":
                self.start_lottery()
            elif choice == "5":
                self.show_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------- participant list
    def load_participants(self) -> None:
        print("\nLoad participant list")
        print("1. Built-in default list")
        print("2. Upload custom txt list (format per line: Name,Department)")
        print("0. Back")
        choice = _ask("Select: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = _ask("Enter txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        if errors:
            print("\nProblems found:")
            for error in errors:
                print(f"  - {error}")

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("\nDuplicate names found (later occurrences):")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")

        if errors or duplicates:
            print(f"\nValid entries: {len(valid)}")
            while True:
                decision = _ask(
                    "Enter 'R' to remove invalid/duplicate data and continue, "
                    "or 'T' to terminate upload: "
                ).upper()
                if decision == "T":
                    print("Upload terminated. Participant list unchanged.")
                    return
                if decision == "R":
                    break
                print("Please enter R or T.")

        if not valid:
            print("No valid participants available. Participant list unchanged.")
            return

        self.users = valid
        print(f"Loaded {len(valid)} participants.")
        self.show_groups()

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for index, (dept, count) in enumerate(info.items(), 1):
            print(f"  {index}. {dept}: {count} people")
        print(f"Total: {len(self.users)} people")

    # ------------------------------------------------------------ prize setup
    def prize_menu(self) -> None:
        while True:
            print("\nPrize Configuration")
            print("1. Load preset prizes")
            print("2. Add custom prize")
            print("3. View prizes")
            print("4. Reorder lottery sequence")
            print("0. Back")
            choice = _ask("Select: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(error)
                print("Preset prizes loaded.")
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.view_prizes()
            elif choice == "4":
                self.reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = _ask(prompt)
            try:
                value = int(raw)
            except ValueError:
                print("Please enter a whole number.")
                continue
            if value < 1:
                print("Please enter a number greater than 0.")
                continue
            return value

    def _select_avoid_groups(self) -> list[str]:
        if not self.users:
            print("No participant list loaded; no avoidance groups available.")
            return []
        groups = sorted(self.list_manager.get_group_info(self.users).keys())
        print("Available groups:")
        for index, group in enumerate(groups, 1):
            print(f"  {index}. {group}")
        while True:
            raw = _ask("Enter group numbers to avoid, separated by commas (blank = none): ")
            if not raw:
                return []
            try:
                indexes = [int(item.strip()) for item in raw.split(",") if item.strip()]
            except ValueError:
                print("Please enter valid numbers.")
                continue
            if any(i < 1 or i > len(groups) for i in indexes):
                print("Group number out of range.")
                continue
            return sorted({groups[i - 1] for i in indexes})

    def add_custom_prize(self) -> None:
        name = _ask("Prize name: ")
        if not name:
            print("Prize name cannot be empty.")
            return
        quantity = self._ask_positive_int("Quantity: ")
        avoid_groups = self._select_avoid_groups()
        drawer = _ask("Associated lottery person (blank for none): ")
        try:
            self.prize_manager.add_prize(name, quantity, avoid_groups, drawer or None)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Could not add prize: {exc}")

    def view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nLottery sequence:")
        for index, prize in enumerate(prizes, 1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"avoid groups: {avoid} | lottery person: {drawer}"
            )

    def reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.view_prizes()
        raw = _ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(item) for item in raw.split()]
        except ValueError:
            print("Invalid input: please enter serial numbers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
            self.view_prizes()
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # ---------------------------------------------------------------- lottery
    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Please configure prizes first.")
            return
        if self.result_manager.all_winners():
            confirm = _ask("Previous results will be cleared. Start a new lottery? (y/n): ")
            if confirm.lower() != "y":
                return

        self.result_manager = ResultManager()
        lottery = LotteryManager(self.users)

        print("\n=== Lottery start ===")
        total = len(prizes)
        for index, prize in enumerate(prizes, 1):
            print(f"\n--- Round {index}/{total}: {prize.name} ---")
            print(f"Quantity: {prize.quantity}")
            print(f"Rules: {describe_prize_rules(prize)}")
            if lottery.fallback_applies(prize):
                print("[Cheng Ru group protection is ACTIVE for this round]")
            self._run_round(lottery, prize)
            lottery.finish_round(prize)
            self._print_round_results(prize)

        print("\n=== All rounds completed ===")
        self._print_final_summary()
        if _ask("Export results to txt file? (y/n): ").lower() == "y":
            self._export()

    def _run_round(self, lottery: LotteryManager, prize: Prize) -> None:
        drawn = 0
        while drawn < prize.quantity:
            print(
                f"Currently drawing the {_ordinal(drawn + 1)} winner "
                f"({drawn + 1}/{prize.quantity})"
            )
            command = _ask("Press Enter to draw, or type 'pause' / 'terminate': ").lower()
            if command == "pause":
                if self._paused_loop():
                    continue
                print("Current round terminated. Skipping remaining draws of this prize.")
                return
            if command == "terminate":
                print("Current round terminated. Skipping remaining draws of this prize.")
                return
            if command:
                print("Unknown command.")
                continue

            winner = lottery.draw_one(prize)
            if winner is None:
                print("No eligible participants remain for this prize. Round ends.")
                return
            drawn += 1
            self.result_manager.add_winner(winner, prize)
            print(
                f"Congratulations {winner.name} ({winner.department}) "
                f"for winning {prize.name}"
            )

    def _paused_loop(self) -> bool:
        """Returns True to resume, False to terminate the current round."""
        print("Lottery paused.")
        while True:
            command = _ask("Type 'continue' to resume or 'terminate' to end this round: ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            print("Unknown command.")

    def _print_round_results(self, prize: Prize) -> None:
        winners = self.result_manager.get_round_winners(prize.name)
        print(f"\nRound results for {prize.name}: {len(winners)} winner(s)")
        for index, winner in enumerate(winners, 1):
            print(f"  {index}. {winner.user.name} ({winner.user.department})")

    def _print_final_summary(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n=== Complete Winner List (highest level first) ===")
        for prize_name, winners in grouped.items():
            print(f"\n{prize_name}")
            if not winners:
                print("  (no winners)")
                continue
            for index, winner in enumerate(winners, 1):
                print(f"  {index}. {winner.user.name} ({winner.user.department})")

    def show_results(self) -> None:
        if not self.result_manager.all_winners():
            print("No results yet. Run the lottery first.")
            return
        self._print_final_summary()
        if _ask("Export results to txt file? (y/n): ").lower() == "y":
            self._export()

    def _export(self) -> None:
        prizes = self.prize_manager.get_prizes()
        _, message = self.result_manager.export_to_csv(prizes)
        print(message)


def main() -> None:
    app = LotteryApp()
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
