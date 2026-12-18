"""Command-line interaction for the lottery process."""

import re

from lottery_system.models import normalize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

SEPARATOR = "=" * 60


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryCLI:
    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users = []
        self.lottery: LotteryManager | None = None

    @staticmethod
    def _ask(prompt: str = "") -> str:
        return input(prompt).strip()

    # ----- main flow -----------------------------------------------------
    def run(self) -> None:
        print(SEPARATOR)
        print("  Company Team Building Smart Lottery System")
        print(SEPARATOR)
        if not self._setup_list():
            print("Program terminated.")
            return
        if not self._setup_prizes():
            print("Program terminated.")
            return
        self._run_all_rounds()
        self._show_final_results()
        choice = self._ask("Export winner list to file? (y/n): ").lower()
        if choice == "y":
            _, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
            print(message)
        print("Thank you for using the lottery system.")

    # ----- list setup ----------------------------------------------------
    def _setup_list(self) -> bool:
        while True:
            print("\n--- List Setup ---")
            print("1. Load built-in default team building list")
            print("2. Upload custom txt list (format: Name,Department Group)")
            print("0. Exit")
            choice = self._ask("Select: ")
            if choice == "0":
                return False
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = self._ask("Enter txt file path: ").strip("\"'")
                users, errors = self.list_manager.load_custom_list(path)
            else:
                print("Invalid option.")
                continue

            valid = self._verify_users(users, errors)
            if valid is None:
                continue
            self.users = valid
            print(f"\nLoaded {len(self.users)} valid participant(s).")
            self._print_group_info()
            return True

    def _verify_users(self, users, errors):
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            print(f"List verified: {len(valid)} participant(s).")
            return valid

        if errors:
            print(f"\nFound {len(errors)} format error(s):")
            for error in errors:
                print(f"  {error}")
        if duplicates:
            print(f"\nFound {len(duplicates)} duplicate name(s) (first occurrence kept):")
            for user in duplicates:
                print(f"  {user.name} ({user.department})")

        print("Enter 'r' to remove invalid/duplicate data and continue, "
              "or 'q' to terminate the upload.")
        while True:
            choice = self._ask("Choice (r/q): ").lower()
            if choice == "r":
                if not valid:
                    print("No valid data remains; upload terminated.")
                    return None
                print(f"{len(valid)} valid participant(s) kept.")
                return valid
            if choice == "q":
                print("Upload terminated.")
                return None
            print("Invalid choice.")

    def _group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    def _print_group_info(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        if not info:
            print("  (none)")
        for index, (department, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {department}: {count} people")

    # ----- prize setup ---------------------------------------------------
    def _setup_prizes(self) -> bool:
        while True:
            print("\n--- Prize Setup ---")
            print("1. Load preset prizes")
            print("2. Add custom prize")
            print("3. View prize list")
            print("4. Reorder lottery sequence")
            print("5. View department groups")
            print("6. Start lottery")
            print("0. Exit")
            choice = self._ask("Select: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(f"  {error}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._print_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                self._print_group_info()
            elif choice == "6":
                if not self.prize_manager.get_prizes():
                    print("No prizes configured yet.")
                    continue
                return True
            elif choice == "0":
                return False
            else:
                print("Invalid option.")

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Quantity: ")
        if not quantity_text.isdigit() or int(quantity_text) <= 0:
            print("Quantity must be a positive integer.")
            return
        groups = self._choose_avoid_groups()
        drawer = self._ask("Associated lottery person (Enter to skip): ")
        try:
            self.prize_manager.add_prize(name, int(quantity_text), groups, drawer or None)
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")
            return
        print("Prize added.")

    def _choose_avoid_groups(self) -> list[str]:
        groups = self._group_names()
        if not groups:
            return []
        print("Available department groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        raw = self._ask("Avoidance groups (numbers or names, comma-separated; Enter for none): ")
        selected: list[str] = []
        for token in [t.strip() for t in re.split(r"[,;]", raw) if t.strip()]:
            if token.isdigit() and 1 <= int(token) <= len(groups):
                group = groups[int(token) - 1]
            else:
                matches = [g for g in groups if normalize(g) == normalize(token)]
                if not matches:
                    print(f"Unknown group ignored: {token}")
                    continue
                group = matches[0]
            if group not in selected:
                selected.append(group)
        return selected

    def _print_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nLottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) or "-"
            drawer = prize.associated_drawer or "-"
            print(f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                  f"drawer: {drawer} | avoid groups: {avoid}")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are needed to reorder.")
            return
        self._print_prizes()
        raw = self._ask("Enter new sequence as serial numbers, e.g. '2 1 3': ")
        order = [int(x) for x in re.findall(r"\d+", raw)]
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
        else:
            print("Invalid sequence; every serial number must appear exactly once.")

    # ----- lottery process -----------------------------------------------
    def _run_all_rounds(self) -> None:
        self.lottery = LotteryManager(self.users)
        prizes = self.prize_manager.get_prizes()
        print(f"\nLottery starts with {len(prizes)} round(s).")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, prize)
        print("\nAll rounds completed.")

    def _run_round(self, index: int, prize) -> None:
        print("\n" + SEPARATOR)
        print(f"Round {index}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {self.lottery.describe_rules(prize)}")
        print(SEPARATOR)

        round_winners = []
        for position in range(1, prize.quantity + 1):
            command = self._await_command()
            if command == "terminate":
                print("Round terminated by operator; skipping to the next round.")
                break
            print(f"Currently drawing the {ordinal(position)} winner...")
            winner = self.lottery.draw_one(prize)
            if winner is None:
                print("No eligible candidates remain; this round ends.")
                break
            self.result_manager.add_winner(winner, prize)
            round_winners.append(winner)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")

        self.lottery.finish_round(prize)
        print(f"\nRound {index} results ({len(round_winners)} winner(s)):")
        if not round_winners:
            print("  (none)")
        for winner in round_winners:
            print(f"  {winner.name} ({winner.department})")

    def _await_command(self) -> str:
        """Returns 'draw' or 'terminate'. Handles pause / continue control."""
        while True:
            command = self._ask("[Enter] draw | 'pause' | 'terminate' > ").lower()
            if command == "":
                return "draw"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = self._ask("paused > ").lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        return "draw"
                    if resume == "terminate":
                        return "terminate"
                    print("Invalid command. Use 'continue' or 'terminate'.")
            print("Unknown command. Press Enter to draw, or type 'pause' / 'terminate'.")

    # ----- results -------------------------------------------------------
    def _show_final_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        winners_map = self.result_manager.get_winners_by_prize(prizes)
        print("\n" + SEPARATOR)
        print("FINAL WINNER LIST (prize level high to low)")
        print(SEPARATOR)
        for prize_name, winners in winners_map.items():
            print(f"\n[{prize_name}]")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  {winner.order}. {winner.user.name} ({winner.user.department})")


def main() -> None:
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting lottery system.")
