"""Command-line interface for the lottery system."""

from __future__ import annotations

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


MAIN_MENU = """
========== Team Building Smart Lottery ==========
1. Load default team building list
2. Upload custom txt list
3. View department groups
4. Manage prizes
5. Start lottery
6. Export winner list
0. Exit
"""


def ask(prompt: str) -> str:
    return input(prompt).strip()


def ask_yes_no(prompt: str) -> bool:
    while True:
        answer = ask(f"{prompt} (y/n): ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please enter y or n.")


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive command-line controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.lottery_manager: LotteryManager | None = None
        self.users: list[User] = []

    # ------------------------------------------------------------------ main
    def run(self) -> None:
        while True:
            print(MAIN_MENU)
            choice = ask("Select an option: ")
            if choice == "1":
                self.load_default_list()
            elif choice == "2":
                self.upload_custom_list()
            elif choice == "3":
                self.show_groups()
            elif choice == "4":
                self.manage_prizes()
            elif choice == "5":
                self.start_lottery()
            elif choice == "6":
                self.export_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------- list mgmt
    def load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._review_and_apply(users, errors)

    def upload_custom_list(self) -> None:
        path = ask("Enter the path of the txt list (blank to cancel): ")
        if not path:
            return
        users, errors = self.list_manager.load_custom_list(path)
        if not users:
            print("Upload failed: no valid participants found.")
            for error in errors:
                print("  " + error)
            return
        self._review_and_apply(users, errors)

    def _review_and_apply(self, users: list[User], errors: list[str]) -> None:
        if errors:
            print("Format errors found:")
            for error in errors:
                print("  " + error)
            if not ask_yes_no("Remove these invalid lines and continue?"):
                print("Upload terminated.")
                return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names found (later occurrences):")
            for dup in duplicates:
                print(f"  {dup.name} ({dup.department})")
            if not ask_yes_no("Remove the duplicate entries and continue?"):
                print("Upload terminated.")
                return

        if not valid:
            print("No valid participants to load.")
            return

        self.users = valid
        self.lottery_manager = None
        print(f"Loaded {len(valid)} participants.")

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for department in sorted(info):
            print(f"  {department}: {info[department]} people")

    # ----------------------------------------------------------- prize mgmt
    def manage_prizes(self) -> None:
        while True:
            print("\n--- Prize Management ---")
            self._print_prizes()
            print("1. Add custom prize")
            print("2. Reorder prizes")
            print("3. Load preset prizes")
            print("0. Back")
            choice = ask("Select an option: ")
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._reorder_prizes()
            elif choice == "3":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print("  " + error)
                else:
                    print("Preset prizes loaded.")
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _print_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for index, prize in enumerate(prizes, 1):
            print(
                f"{index}. {prize.name} | quantity: {prize.quantity} | "
                f"drawer: {prize.associated_drawer or '-'} | "
                f"avoid: {', '.join(prize.avoid_groups) or '-'}"
            )

    def _add_prize(self) -> None:
        name = ask("Prize name: ")
        if not name:
            print("Prize name cannot be empty.")
            return
        try:
            quantity = int(ask("Quantity: "))
            if quantity <= 0:
                raise ValueError
        except ValueError:
            print("Quantity must be a positive integer.")
            return
        avoid_groups = self._select_groups()
        drawer = ask("Associated lottery person (blank for none): ") or None
        try:
            prize = self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize added: {prize.name}")

    def _select_groups(self) -> list[str]:
        if not self.users:
            print("No participant list loaded; no avoidance groups available.")
            return []
        groups = sorted(self.list_manager.get_group_info(self.users))
        print("Available groups:")
        for index, group in enumerate(groups, 1):
            print(f"  {index}. {group}")
        raw = ask("Select avoidance groups by number, comma separated (blank for none): ")
        selected: list[str] = []
        for token in raw.replace(" ", "").split(","):
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(groups):
                group = groups[int(token) - 1]
                if group not in selected:
                    selected.append(group)
            else:
                print(f"Ignored invalid group selection: {token}")
        return selected

    def _reorder_prizes(self) -> None:
        if len(self.prize_manager.get_prizes()) < 2:
            print("At least two prizes are needed to reorder.")
            return
        raw = ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
        else:
            print("Invalid order: must contain every serial number exactly once.")

    # ------------------------------------------------------------- lottery
    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        if self.result_manager.all_winners():
            if not ask_yes_no("A previous lottery has results. Start a new lottery and clear them?"):
                return
            self.result_manager = ResultManager()

        self.lottery_manager = LotteryManager(self.users)
        print("\n===== Lottery started =====")
        print("Controls after each winner: Enter = next draw | 'pause' = pause | 'terminate' = end round")
        for number, prize in enumerate(prizes, 1):
            self._run_round(number, len(prizes), prize)
        print("\n===== Lottery finished =====")
        self._show_final_results(prizes)

    def _run_round(self, number: int, total: int, prize: Prize) -> None:
        assert self.lottery_manager is not None
        print(f"\n--- Round {number}/{total}: {prize.name} ---")
        print(f"Quantity: {prize.quantity} | Rule: {prize.rule_description}")
        if (
            prize.associated_drawer
            and prize.associated_drawer.casefold() == "ma jiaqi"
            and self.lottery_manager.fallback_active()
        ):
            print("Notice: Cheng Ru Group protection is active for this round.")

        round_winners: list[User] = []
        for index in range(1, prize.quantity + 1):
            print(f"Currently drawing the {ordinal(index)} winner...")
            user = self.lottery_manager.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize. Skipping the rest of this round.")
                break
            self.result_manager.add_winner(user, prize)
            round_winners.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")
            if index < prize.quantity and self._control_draw():
                break

        self.lottery_manager.finish_round(prize, round_winners)
        print(f"Round {number} results:")
        if round_winners:
            for user in round_winners:
                print(f"  {user.name} ({user.department})")
        else:
            print("  No winners in this round.")

    def _control_draw(self) -> bool:
        """Handle manual control between draws. Returns True if the round is terminated."""
        while True:
            command = ask("[Enter] next draw | 'pause' | 'terminate': ").lower()
            if command in ("", "continue"):
                return False
            if command == "terminate":
                print("Round terminated; skipping remaining draws.")
                return True
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = ask("> ").lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        return False
                    if resume == "terminate":
                        print("Round terminated; skipping remaining draws.")
                        return True
                    print("Unknown command. Use 'continue' or 'terminate'.")
            print("Unknown command. Use Enter, 'pause' or 'terminate'.")

    def _show_final_results(self, prizes: list[Prize]) -> None:
        grouped = self.result_manager.get_winners_by_prize(prizes)
        if not self.result_manager.all_winners():
            print("No winners were drawn.")
            return
        print("\n===== Complete Winner List =====")
        for prize_name, winners in grouped.items():
            print(f"{prize_name}:")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  #{winner.order} {winner.user.name} - {winner.user.department}")

    # -------------------------------------------------------------- export
    def export_results(self) -> None:
        if not self.result_manager.all_winners():
            print("No results to export yet.")
            return
        _, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> None:
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
