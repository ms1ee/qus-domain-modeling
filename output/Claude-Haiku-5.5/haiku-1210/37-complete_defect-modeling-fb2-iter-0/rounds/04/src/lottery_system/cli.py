"""Command-line interface for the lottery system."""

from __future__ import annotations

from .constants import DRAWER_JIN_DUO  # noqa: F401  (kept for documentation parity)
from .models import Prize, User
from .services.list_manager import ListManager
from .services.lottery_manager import LotteryManager
from .services.prize_manager import PrizeManager
from .services.result_manager import ResultManager


MAIN_MENU = """
================ Main Menu ================
1. Load participant list
2. View department groups
3. Prize configuration
4. Start lottery
5. View results
6. Export results to CSV
0. Exit
"""

PRIZE_MENU = """
------------- Prize Configuration -------------
1. Load preset prizes
2. Add custom prize
3. View prizes
4. Adjust lottery order (serial numbers)
5. Set avoidance groups for a prize
0. Back
"""


def ordinal(n: int) -> str:
    """Return the English ordinal form of a positive integer (1st, 2nd, 11th...)."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive command-line controller for the whole lottery process."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery_manager: LotteryManager | None = None
        self.result_manager = ResultManager()

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = self._ask(prompt)
            try:
                value = int(raw)
                if value > 0:
                    return value
            except ValueError:
                pass
            print("Please enter a positive integer.")

    def _group_names(self) -> list[str]:
        return sorted({user.department for user in self.users})

    # --------------------------------------------------------------- main loop
    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building Smart Lottery System")
        print("=" * 60)
        try:
            while True:
                print(MAIN_MENU)
                choice = self._ask("Select an option: ")
                if choice == "1":
                    self.load_participant_list()
                elif choice == "2":
                    self.show_groups()
                elif choice == "3":
                    self.prize_menu()
                elif choice == "4":
                    self.start_lottery()
                elif choice == "5":
                    self.show_results()
                elif choice == "6":
                    self.export_results()
                elif choice == "0":
                    print("Goodbye!")
                    return
                else:
                    print("Invalid option, please try again.")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting the lottery system.")

    # ------------------------------------------------------------ list module
    def load_participant_list(self) -> None:
        print("\n1. Built-in default team building list")
        print("2. Upload custom txt list (each line: Name,Department Group)")
        print("0. Cancel")
        choice = self._ask("Select a loading mode: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter txt file path: ").strip('"').strip("'")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        verified = self._verify_list(users, errors)
        if verified is None:
            return
        self.users = verified
        self.lottery_manager = None
        print(f"Participant list loaded: {len(self.users)} valid participant(s).")
        self.show_groups()

    def _verify_list(self, users: list[User], errors: list[str]) -> list[User] | None:
        file_errors = [e for e in errors if e.startswith("File Error")]
        if file_errors:
            for error in file_errors:
                print(error)
            return None

        if errors:
            print(f"\nFound {len(errors)} invalid record(s):")
            for error in errors:
                print(f"  - {error}")
            while True:
                action = self._ask(
                    "Enter 'r' to remove invalid data and continue, or 'q' to terminate upload: "
                ).lower()
                if action == "r":
                    break
                if action == "q":
                    print("Upload terminated.")
                    return None
                print("Please enter 'r' or 'q'.")

        if not users:
            print("No valid participants found.")
            return None

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"\nFound {len(duplicates)} duplicate name(s):")
            for dup in duplicates:
                print(f"  - {dup.name} ({dup.department})")
            while True:
                action = self._ask(
                    "Enter 'r' to remove duplicates (keep first occurrence) and continue, "
                    "or 'q' to terminate upload: "
                ).lower()
                if action == "r":
                    break
                if action == "q":
                    print("Upload terminated.")
                    return None
                print("Please enter 'r' or 'q'.")

        if not valid:
            print("No valid participants remain.")
            return None
        return valid

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded. Please use option 1 first.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nCurrent department groups:")
        for index, (group, count) in enumerate(sorted(info.items()), start=1):
            print(f"  {index}. {group}: {count} person(s)")
        print(f"Total: {len(self.users)} participant(s) in {len(info)} group(s).")

    # ----------------------------------------------------------- prize module
    def prize_menu(self) -> None:
        while True:
            print(PRIZE_MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"  - {error}")
                if not errors:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.view_prizes()
            elif choice == "4":
                self.reorder_prizes_interactive()
            elif choice == "5":
                self.set_avoid_groups_interactive()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize list (lottery order):")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "-"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {avoid}"
            )

    def _select_groups(self) -> list[str]:
        groups = self._group_names()
        if not groups:
            print("No participant list loaded; avoidance groups cannot be selected.")
            return []
        print("\nAvailable department groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        raw = self._ask("Enter group numbers (or names) separated by commas, Enter to skip: ")
        if not raw:
            return []
        selected: list[str] = []
        for token in raw.split(","):
            item = token.strip()
            if not item:
                continue
            if item.isdigit() and 1 <= int(item) <= len(groups):
                group = groups[int(item) - 1]
            else:
                matches = [g for g in groups if g.casefold() == item.casefold()]
                if not matches:
                    print(f"Unknown group ignored: {item}")
                    continue
                group = matches[0]
            if group not in selected:
                selected.append(group)
        return selected

    def add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity = self._ask_positive_int("Prize quantity: ")
        drawer = self._ask("Associated lottery person (Enter to skip): ") or None
        groups = self._select_groups()
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize added: {prize.name}")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def reorder_prizes_interactive(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are needed to adjust the order.")
            return
        self.view_prizes()
        raw = self._ask("Enter new order as serial numbers (e.g. 3 1 2): ")
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery order updated.")
            self.view_prizes()
        else:
            print("Invalid order: each serial number must appear exactly once.")

    def set_avoid_groups_interactive(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.view_prizes()
        index = self._ask_positive_int("Enter the prize serial number: ")
        if index > len(prizes):
            print("Invalid serial number.")
            return
        prize = prizes[index - 1]
        groups = self._select_groups()
        if self.prize_manager.set_avoid_groups(prize.name, groups):
            print(f"Avoidance groups updated for '{prize.name}'.")

    # -------------------------------------------------------- lottery process
    def start_lottery(self) -> None:
        if not self.users:
            print("Please load the participant list first (option 1).")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Please configure prizes first (option 3).")
            return
        if self.result_manager.get_winners():
            confirm = self._ask("Existing results will be cleared. Start a new lottery? (y/n): ")
            if confirm.lower() != "y":
                return

        lottery = LotteryManager(self.users)
        results = ResultManager()
        self.lottery_manager = lottery
        self.result_manager = results

        total = len(prizes)
        print(f"\nLottery started: {total} round(s).")
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, total, prize, lottery, results)

        print("\nAll rounds completed.")
        self.show_results()
        if self._ask("Export results to CSV now? (y/n): ").lower() == "y":
            self.export_results()

    def _run_round(
        self,
        round_no: int,
        total: int,
        prize: Prize,
        lottery: LotteryManager,
        results: ResultManager,
    ) -> None:
        print(f"\n===== Round {round_no}/{total}: {prize.name} =====")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {lottery.describe_rules(prize)}")

        round_winners: list[User] = []
        for index in range(1, prize.quantity + 1):
            if not self._await_draw_command():
                print("Round terminated manually. Remaining winners skipped.")
                break
            print(f"Currently drawing the {ordinal(index)} winner...")
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize. Round ends early.")
                break
            round_winners.append(user)
            results.add_winner(user, prize)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        lottery.record_round_result(prize, round_winners)

        print(f"\nRound results for {prize.name}:")
        if not round_winners:
            print("  (no winners)")
        for winner in results.get_winners_by_prize([prize]).get(prize.name, []):
            print(f"  {winner.winning_order}. {winner.user.name} - {winner.user.department}")

    def _await_draw_command(self) -> bool:
        """Return True to draw the next winner, False to terminate the current round."""
        while True:
            cmd = self._ask("Press Enter to draw, or type 'pause' / 'terminate': ").lower()
            if cmd in ("", "continue"):
                return True
            if cmd == "terminate":
                return False
            if cmd == "pause":
                print("Lottery paused.")
                while True:
                    resume = self._ask("Type 'continue' to resume or 'terminate' to end this round: ").lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        return True
                    if resume == "terminate":
                        return False
                    print("Please enter 'continue' or 'terminate'.")
            print("Unknown command. Use Enter, 'pause' or 'terminate'.")

    # ----------------------------------------------------------------- results
    def show_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        winners = self.result_manager.get_winners()
        if not winners:
            print("No winners yet.")
            return
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n================ Winner List ================")
        for prize in prizes:
            prize_winners = grouped.get(prize.name, [])
            print(f"\n{prize.name} ({len(prize_winners)}/{prize.quantity})")
            if not prize_winners:
                print("  (no winners)")
            for winner in prize_winners:
                print(f"  {winner.winning_order:>3}. {winner.user.name} - {winner.user.department}")

    def export_results(self) -> None:
        if not self.result_manager.get_winners():
            print("No results to export.")
            return
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> int:
    LotteryCLI().run()
    return 0
