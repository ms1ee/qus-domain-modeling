"""Command-line interface for the lottery process."""

import re

from lottery_system.models import CHEN_QIXIAN, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager, describe_rules
from lottery_system.services.prize_manager import PrizeManager

DRAWER_OPTIONS = [CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN]


def ordinal(number: int) -> str:
    """Return an English ordinal such as 1st, 2nd, 11th."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemCLI:
    """Interactive menu-driven lottery application."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ main loop
    def run(self) -> None:
        while True:
            print("\n=== Team Building Smart Lottery System ===")
            print("1. Participant list management")
            print("2. Prize configuration")
            print("3. Start lottery")
            print("4. Export last results")
            print("0. Exit")
            choice = input("Select an option: ").strip()
            if choice == "1":
                self._menu_lists()
            elif choice == "2":
                self._menu_prizes()
            elif choice == "3":
                self._start_lottery()
            elif choice == "4":
                self._export()
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------ list management
    def _menu_lists(self) -> None:
        while True:
            print("\n-- Participant List --")
            print(f"Current list: {len(self.users)} participant(s)")
            print("1. Load built-in default list")
            print("2. Upload custom txt list")
            print("3. View department groups")
            print("0. Back")
            choice = input("Select an option: ").strip()
            if choice == "1":
                self._load_default_list()
            elif choice == "2":
                self._load_custom_list()
            elif choice == "3":
                self._view_groups()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        for error in errors:
            print(error)
        self.users = users
        print(f"Default list loaded: {len(users)} participant(s).")

    def _load_custom_list(self) -> None:
        path = input("Enter the path of the .txt list file (blank to cancel): ").strip()
        if not path:
            return
        users, errors = self.list_manager.load_custom_list(path)
        if not users and errors:
            for error in errors:
                print(error)
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if errors or duplicates:
            print("\nIssues found in the uploaded list:")
            for error in errors:
                print(f"  {error}")
            for dup in duplicates:
                print(f"  Duplicate Name: '{dup.name}' ({dup.department}) appears more than once.")
            choice = input(
                "Type 'remove' to drop invalid/duplicate entries and continue, "
                "or 'quit' to terminate the upload: "
            ).strip().lower()
            if choice != "remove":
                print("Upload terminated. Current list unchanged.")
                return
            users = valid

        if not users:
            print("No valid participants found. Current list unchanged.")
            return
        self.users = users
        print(f"Custom list loaded: {len(users)} participant(s).")

    def _view_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for index, (department, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {department}: {count} person(s)")

    # ------------------------------------------------------------- prize config
    def _menu_prizes(self) -> None:
        while True:
            print("\n-- Prize Configuration --")
            print("1. Load preset prizes")
            print("2. Add custom prize")
            print("3. Adjust lottery order")
            print("4. View prizes")
            print("0. Back")
            choice = input("Select an option: ").strip()
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(error)
                if not errors:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_prize()
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "4":
                self._print_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _add_prize(self) -> None:
        name = input("Prize name: ").strip()
        quantity_text = input("Quantity: ").strip()
        if not quantity_text.isdigit():
            print("Quantity must be a positive integer.")
            return
        drawer = self._choose_drawer()
        groups = self._choose_avoid_groups()
        try:
            prize = self.prize_manager.add_prize(name, int(quantity_text), groups, drawer)
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")
            return
        print(
            f"Prize added: {prize.name} (quantity {prize.quantity}, "
            f"lottery person: {prize.associated_drawer or 'none'}, "
            f"avoid groups: {', '.join(prize.avoid_groups) or 'none'})"
        )

    def _choose_drawer(self) -> str | None:
        print("Associated lottery person:")
        for index, drawer in enumerate(DRAWER_OPTIONS, start=1):
            print(f"  {index}. {drawer}")
        print("  0. None")
        raw = input("Select a number or type a name (blank for none): ").strip()
        if not raw or raw == "0":
            return None
        if raw.isdigit():
            index = int(raw)
            if 1 <= index <= len(DRAWER_OPTIONS):
                return DRAWER_OPTIONS[index - 1]
            print("Unknown number, no lottery person set.")
            return None
        return raw

    def _choose_avoid_groups(self) -> list[str]:
        if self.users:
            groups = list(self.list_manager.get_group_info(self.users).keys())
            print("Department groups to avoid:")
            for index, group in enumerate(groups, start=1):
                print(f"  {index}. {group}")
            raw = input("Enter numbers separated by commas (blank for none): ").strip()
        else:
            groups = []
            print("No participant list loaded; you may type group names directly.")
            raw = input("Enter group names separated by commas (blank for none): ").strip()
        if not raw:
            return []
        selected: list[str] = []
        for token in (part.strip() for part in raw.split(",")):
            if not token:
                continue
            if token.isdigit() and groups:
                index = int(token)
                if 1 <= index <= len(groups):
                    selected.append(groups[index - 1])
                else:
                    print(f"Ignored unknown group number {token}.")
            else:
                selected.append(token)
        return selected

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are required to reorder.")
            return
        self._print_prizes()
        raw = input("Enter the new order as serial numbers (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in re.split(r"[\s,]+", raw.strip()) if token]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery order updated.")
        else:
            print(f"Invalid order: must be a permutation of 1 to {len(prizes)}.")

    def _print_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nLottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {prize.associated_drawer or 'none'} | "
                f"avoid groups: {', '.join(prize.avoid_groups) or 'none'}"
            )

    # ------------------------------------------------------------ lottery flow
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return

        lottery = LotteryManager(self.users)
        self.lottery = lottery
        print("\n##### Lottery started #####")
        print("Commands during a round: Enter = draw next, 'pause', 'terminate' = skip round.")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(lottery, prize, index, len(prizes))
        print("\n##### Lottery finished #####")
        self._show_final_summary(lottery, prizes)

    def _run_round(self, lottery: LotteryManager, prize, index: int, total: int) -> None:
        print(f"\n=== Round {index}/{total}: {prize.name} ===")
        print(f"Quantity: {prize.quantity} | Lottery person: {prize.associated_drawer or 'none'}")
        print(f"Rule: {describe_rules(prize)}")

        lottery.start_round()
        drawn = 0
        while drawn < prize.quantity:
            command = input("[Enter] draw next | pause | terminate: ").strip().lower()
            if command == "terminate":
                print("Round terminated and skipped.")
                break
            if command == "pause":
                print("Lottery paused.")
                if self._wait_while_paused() == "terminate":
                    print("Round terminated and skipped.")
                    break
                print("Lottery resumed.")
            elif command not in ("", "continue"):
                print("Unknown command. Press Enter to draw, or type pause / terminate.")
                continue

            print(f"Currently drawing the {ordinal(drawn + 1)} winner...")
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible candidates remain for this round; round ends early.")
                break
            drawn += 1
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        round_winners = lottery.complete_round(prize)
        self._print_round_results(prize, round_winners)

    def _wait_while_paused(self) -> str:
        while True:
            command = input("Paused. Type 'continue' to resume or 'terminate' to skip: ").strip().lower()
            if command == "continue":
                return "continue"
            if command == "terminate":
                return "terminate"
            print("Unknown command. Type 'continue' or 'terminate'.")

    def _print_round_results(self, prize, winners) -> None:
        print(f"\nResults for {prize.name}:")
        if not winners:
            print("  (no winners in this round)")
            return
        for index, user in enumerate(winners, start=1):
            print(f"  {index}. {user.name} ({user.department})")

    def _show_final_summary(self, lottery: LotteryManager, prizes) -> None:
        grouped = lottery.results.get_winners_by_prize(prizes)
        print("\n===== Final Winner List (by prize level) =====")
        for prize_name, winners in grouped.items():
            print(f"\n[{prize_name}]")
            if not winners:
                print("  (no winners)")
                continue
            for index, winner in enumerate(winners, start=1):
                print(f"  {index}. {winner.user.name} ({winner.user.department})")

    # ----------------------------------------------------------------- export
    def _export(self) -> None:
        if self.lottery is None:
            print("No lottery results available yet.")
            return
        success, message = self.lottery.results.export_to_csv(self.prize_manager.get_prizes())
        print(message if success else message)


def main() -> None:
    """Application entry point."""
    try:
        LotterySystemCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting lottery system.")
