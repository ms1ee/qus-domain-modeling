"""Command-line interaction for the lottery system."""

from __future__ import annotations

from lottery_system.models import DRAWER_OPTIONS, LI_BIN, MA_JIAQI, Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

BANNER = """
==============================================
   Team Building Smart Lottery System
==============================================
"""

MAIN_MENU = """
---------------- Main Menu ----------------
 1. Load participant list
 2. View department groups
 3. Prize configuration
 4. Reorder prizes
 5. Start lottery
 6. View / export results
 0. Exit
-------------------------------------------"""


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _describe_rules(prize: Prize) -> list[str]:
    rules = ["Previous winners are excluded."]
    drawer = prize.associated_drawer
    if drawer:
        rules.append(f"Lottery person: {drawer}.")
    if drawer == LI_BIN:
        rules.append("Special rule: avoidance groups are NOT applied.")
    elif prize.avoid_groups:
        rules.append("Avoided groups: " + ", ".join(prize.avoid_groups) + ".")
    if drawer == MA_JIAQI:
        rules.append(
            "Cheng Ru group protection: if the last two draws by Chen Qixian and Jin Duo "
            "had no Cheng Ru Group winners, only Cheng Ru Group members are eligible."
        )
    return rules


class LotteryCLI:
    """Interactive controller for the whole lottery process."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self.lottery_done = False

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _ask(prompt: str, options: tuple[str, ...]) -> str:
        while True:
            answer = input(prompt).strip().lower()
            if answer in options:
                return answer
            print(f"Please enter one of: {', '.join(options)}")

    # --------------------------------------------------------------- main loop
    def run(self) -> None:
        print(BANNER)
        while True:
            print(MAIN_MENU)
            choice = input("Select an option: ").strip()
            if choice == "1":
                self._load_list()
            elif choice == "2":
                self._show_groups()
            elif choice == "3":
                self._prize_menu()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                self._start_lottery()
            elif choice == "6":
                self._show_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------ list module
    def _load_list(self) -> None:
        print("1. Built-in default list")
        print("2. Custom txt list (each line: Name,Department Group)")
        choice = input("Choose list source: ").strip()
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = input("Enter txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Invalid choice.")
            return
        self._verify_and_store(users, errors)

    def _verify_and_store(self, users: list[User], errors: list[str]) -> bool:
        if errors:
            print("Invalid data found:")
            for error in errors:
                print(f"  {error}")
            if not users:
                print("Upload terminated: no usable data.")
                return False
            answer = self._ask(
                "Enter 'r' to remove invalid data and continue, 't' to terminate upload: ",
                ("r", "t"),
            )
            if answer == "t":
                print("Upload terminated.")
                return False

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names found (later entries):")
            for dup in duplicates:
                print(f"  {dup.name} ({dup.department})")
            answer = self._ask(
                "Enter 'r' to remove duplicates and continue, 't' to terminate upload: ",
                ("r", "t"),
            )
            if answer == "t":
                print("Upload terminated.")
                return False

        if not valid:
            print("No valid participants found.")
            return False

        self.users = valid
        self.lottery = None
        self.lottery_done = False
        self.result_manager = ResultManager()
        print(f"Loaded {len(valid)} participants.")
        self._show_groups()
        return True

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for index, (group, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {group}: {count} people")
        print(f"Total: {len(self.users)} people in {len(info)} groups")

    # ---------------------------------------------------------- prize module
    def _prize_menu(self) -> None:
        while True:
            print(
                "\n---------- Prize Configuration ----------\n"
                " 1. Load preset prize library\n"
                " 2. Add custom prize\n"
                " 3. View prizes\n"
                " 0. Back"
            )
            choice = input("Select: ").strip()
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
                self._show_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _add_custom_prize(self) -> None:
        name = input("Prize name: ").strip()
        if not name:
            print("Prize name must not be empty.")
            return
        try:
            quantity = int(input("Quantity: ").strip())
        except ValueError:
            print("Quantity must be an integer.")
            return
        groups = self._choose_groups()
        drawer = self._choose_drawer()
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")

    def _choose_groups(self) -> list[str]:
        if not self.users:
            print("No participant list loaded; no avoidance groups can be selected.")
            return []
        groups = list(self.list_manager.get_group_info(self.users).keys())
        print("Available groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        text = input("Avoid groups (numbers or names, comma-separated; blank for none): ").strip()
        selected: list[str] = []
        if not text:
            return selected
        for token in text.split(","):
            token = token.strip()
            if not token:
                continue
            match = None
            if token.isdigit() and 1 <= int(token) <= len(groups):
                match = groups[int(token) - 1]
            else:
                for group in groups:
                    if group.casefold() == token.casefold():
                        match = group
                        break
            if match is None:
                print(f"  Unknown group '{token}' ignored.")
            elif match not in selected:
                selected.append(match)
        return selected

    def _choose_drawer(self) -> str | None:
        print("Associated lottery person:")
        print("  0. None")
        for index, drawer in enumerate(DRAWER_OPTIONS, start=1):
            print(f"  {index}. {drawer}")
        while True:
            text = input("Select: ").strip()
            if text.isdigit() and 0 <= int(text) <= len(DRAWER_OPTIONS):
                value = int(text)
                return None if value == 0 else DRAWER_OPTIONS[value - 1]
            print("Invalid selection.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Prizes (lottery order):")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(f"  {index}. {prize.name} | qty {prize.quantity} | avoid: {avoid} | drawer: {drawer}")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = input("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in text.split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._show_prizes()
        else:
            print("Invalid order: each prize serial number must appear exactly once.")

    # ------------------------------------------------------- lottery process
    def _start_lottery(self) -> None:
        if not self.users:
            print("Load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Configure prizes first.")
            return
        if self.lottery_done:
            print("The lottery has already been conducted. Load a new list to start over.")
            return

        self.lottery = LotteryManager(self.users)
        print("\nLottery starts!")
        total = len(prizes)
        for position, prize in enumerate(prizes, start=1):
            self._run_round(position, total, prize)
        self.lottery_done = True
        print("\nAll rounds completed.")
        self._show_results()

    def _run_round(self, position: int, total: int, prize: Prize) -> None:
        assert self.lottery is not None
        print(f"\n=== Round {position}/{total}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print("Rules:")
        for rule in _describe_rules(prize):
            print(f"  - {rule}")

        winners: list[User] = []
        for index in range(1, prize.quantity + 1):
            command = self._await_command(index)
            if command == "terminate":
                print("Round terminated; remaining prizes of this round are skipped.")
                break
            print(f"Currently drawing the {_ordinal(index)} winner...")
            winner = self.lottery.draw_next(prize)
            if winner is None:
                print("No eligible candidates remain for this prize.")
                break
            winners.append(winner)
            self.result_manager.add_winner(winner, prize)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}")

        self.lottery.finish_round(prize, winners)
        print(f"Round result: {len(winners)} of {prize.quantity} awarded.")

    def _await_command(self, index: int) -> str:
        """Prompt before each draw; supports pause / continue / terminate."""
        while True:
            command = input(
                f"[Enter] draw winner #{index} | pause | terminate > "
            ).strip().lower()
            if command in ("", "continue"):
                return "draw"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = input("paused > ").strip().lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        return "draw"
                    if resume == "terminate":
                        return "terminate"
                    if resume == "pause":
                        print("Already paused.")
                    else:
                        print("Unknown command. Use 'continue' or 'terminate'.")
            else:
                print("Unknown command. Use Enter, 'pause' or 'terminate'.")

    # --------------------------------------------------------------- results
    def _show_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            print("No winners yet.")
            return
        print("\n=== Winner List ===")
        for prize_name, winners in grouped.items():
            print(f"[{prize_name}]")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  {winner.user.name} - {winner.user.department}")
        answer = self._ask("Export winner list to file? (y/n): ", ("y", "n"))
        if answer == "y":
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)


def main() -> None:
    try:
        LotteryCLI().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting lottery system.")
