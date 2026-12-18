"""Command-line interaction for the team building lottery system."""

from __future__ import annotations

import re

from lottery_system.models import (
    CHENG_RU_GROUP,
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    drawer_is,
)
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

MAIN_MENU = """
==== Team Building Smart Lottery System ====
1. Load participant list
2. View department groups
3. Configure prizes
4. Start lottery
5. View results and export
0. Exit
"""


def _ask(prompt: str) -> str:
    return input(prompt).strip()


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _split_tokens(text: str) -> list[str]:
    return [token for token in re.split(r"[\s,]+", text.strip()) if token]


def describe_rule(prize: Prize) -> str:
    """Build a human-readable description of the rules for a prize round."""
    rules = ["previous winners are excluded"]
    if drawer_is(prize, LI_BIN):
        rules.append("special rule for Li Bin: avoidance groups are NOT applied")
    elif prize.avoid_groups:
        rules.append("avoided groups: " + ", ".join(prize.avoid_groups))
    if drawer_is(prize, MA_JIAQI):
        rules.append(
            f"{CHENG_RU_GROUP} protection: if neither of the last two results of "
            f"{CHEN_QIXIAN} and {JIN_DUO} contained {CHENG_RU_GROUP} members, "
            f"only {CHENG_RU_GROUP} members are eligible"
        )
    return "; ".join(rules)


class LotterySystemApp:
    """Interactive application controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ menus
    def run(self) -> None:
        while True:
            print(MAIN_MENU)
            choice = _ask("Select an option: ")
            if choice == "1":
                self.load_list_menu()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.prize_menu()
            elif choice == "4":
                self.start_lottery()
            elif choice == "5":
                self.show_results_menu()
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------ list module
    def load_list_menu(self) -> None:
        print("1. Use built-in default list")
        print("2. Upload custom txt list (each line: Name,Department Group)")
        choice = _ask("Choose a mode: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = _ask("Enter the txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Invalid choice.")
            return

        if errors:
            print("Verification issues found:")
            for error in errors:
                print(f"  {error}")

        valid_users, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names found (only the first occurrence is kept):")
            for user in duplicates:
                print(f"  {user.name} ({user.department})")

        if errors or duplicates:
            action = _ask(
                "Enter 'r' to remove invalid/duplicate data and continue, "
                "or 'q' to terminate the upload: "
            ).lower()
            if action != "r":
                print("Upload terminated.")
                return

        if not valid_users:
            print("No valid participants loaded.")
            return

        self.users = valid_users
        self.lottery = LotteryManager(self.users)
        self.result_manager = ResultManager()
        print(f"Loaded {len(self.users)} participants.")
        self.show_groups()

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for index, (group, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {group}: {count} people")

    def _group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    # ----------------------------------------------------------- prize module
    def prize_menu(self) -> None:
        while True:
            self._print_prizes()
            print("1. Load preset prizes")
            print("2. Add custom prize")
            print("3. Reorder prizes")
            print("0. Back")
            choice = _ask("Select an option: ")
            if choice == "1":
                for error in self.prize_manager.load_default_prizes():
                    print(error)
                print("Preset prizes processed.")
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.reorder_prizes_menu()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _print_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        print("\nCurrent lottery sequence:")
        if not prizes:
            print("  (no prizes configured)")
            return
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "none"
            groups = ", ".join(prize.avoid_groups) or "none"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {drawer} | avoid groups: {groups}"
            )

    def add_custom_prize(self) -> None:
        name = _ask("Prize name: ")
        raw_quantity = _ask("Quantity: ")
        if not raw_quantity.isdigit() or int(raw_quantity) < 1:
            print("Quantity must be a positive integer.")
            return
        drawer = _ask("Associated lottery person (blank for none): ") or None
        groups = self._select_avoid_groups()
        try:
            self.prize_manager.add_prize(name, int(raw_quantity), groups, drawer)
            print("Prize added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _select_avoid_groups(self) -> list[str]:
        groups = self._group_names()
        if not groups:
            print("No groups available (load a participant list first). No avoidance groups set.")
            return []
        print("Available groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        raw = _ask("Enter group numbers to avoid (comma separated, blank for none): ")
        selected: list[str] = []
        for token in _split_tokens(raw):
            if token.isdigit() and 1 <= int(token) <= len(groups):
                group = groups[int(token) - 1]
                if group not in selected:
                    selected.append(group)
            else:
                print(f"Ignoring invalid group selection: {token}")
        return selected

    def reorder_prizes_menu(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes to reorder.")
            return
        raw = _ask("Enter new order as serial numbers (e.g. 2 1 3): ")
        tokens = _split_tokens(raw)
        try:
            order = [int(token) for token in tokens]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # -------------------------------------------------------- lottery control
    def start_lottery(self) -> None:
        if not self.users or self.lottery is None:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.result_manager.get_winners():
            print("The lottery has already been run for this list. Reload the list to restart.")
            return

        print("\nLottery starting. Commands: [Enter] draw, 'pause', 'terminate' (skip round).")
        for round_no, prize in enumerate(prizes, start=1):
            print(f"\n=== Round {round_no}: {prize.name} ===")
            print(f"Quantity: {prize.quantity}")
            print(f"Lottery person: {prize.associated_drawer or 'none'}")
            print(f"Rule: {describe_rule(prize)}")

            round_winners = self._run_round(prize)

            print(f"\nRound {round_no} results ({prize.name}):")
            if not round_winners:
                print("  No winners in this round.")
            for index, user in enumerate(round_winners, start=1):
                print(f"  {index}. {user.name} ({user.department})")
            self.lottery.finish_round(prize, round_winners)

        print("\nAll rounds completed.")
        self._print_summary(prizes)

    def _run_round(self, prize: Prize) -> list[User]:
        winners: list[User] = []
        while len(winners) < prize.quantity:
            position = len(winners) + 1
            print(f"Currently drawing the {_ordinal(position)} winner...")
            command = _ask("Press Enter to draw, or type 'pause' / 'terminate': ").lower()

            if command == "terminate":
                print("Round terminated; skipping to the next round.")
                break
            if command == "pause":
                if not self._paused_loop():
                    break
            elif command != "":
                print("Unknown command.")
                continue

            user = self.lottery.draw_one(prize)
            if user is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            winners.append(user)
            self.result_manager.add_winner(user, prize)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")
        return winners

    def _paused_loop(self) -> bool:
        """Wait while paused. Returns True to resume, False to terminate the round."""
        print("Lottery paused.")
        while True:
            command = _ask("Type 'continue' to resume or 'terminate' to end this round: ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                print("Round terminated; skipping to the next round.")
                return False
            print("Unknown command.")

    # ---------------------------------------------------------------- results
    def _print_summary(self, prizes: list[Prize]) -> None:
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n========== Winner List ==========")
        for prize_name, winners in grouped.items():
            print(f"--- {prize_name} ---")
            if not winners:
                print("  (no winners)")
            for index, winner in enumerate(winners, start=1):
                print(f"  {index}. {winner.user.name} ({winner.user.department})")

    def show_results_menu(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not self.result_manager.get_winners():
            print("No results yet.")
            return
        self._print_summary(prizes)
        if _ask("Export results to txt/CSV file? (y/n): ").lower() == "y":
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)


def main() -> None:
    """Start the interactive lottery system."""
    app = LotterySystemApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
