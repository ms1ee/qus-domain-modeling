from __future__ import annotations

import time

from lottery_system.models import LOTTERY_PERSONS, ControlCommand, Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import Winner

DRAW_DELAY_SECONDS = 0.3
TERMINATE = "terminate"

MAIN_MENU = """
==== Team Building Smart Lottery System ====
1. Load participant list
2. View department groups
3. Configure prizes
4. Start lottery
5. View winner summary
6. Export results (txt/CSV)
0. Exit
"""

PRIZE_MENU = """
---- Prize Configuration ----
1. View prizes
2. Load preset prize library
3. Add custom prize
4. Reorder lottery rounds
0. Back
"""


def ordinal(number: int) -> str:
    if 11 <= number % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemCLI:
    """Command-line interface controlling the whole lottery process."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self.prizes_snapshot: list[Prize] = []
        self.commands: list[ControlCommand] = []

    # ------------------------------------------------------------------ main
    def run(self) -> None:
        print("Welcome to the Team Building Smart Lottery System")
        while True:
            print(MAIN_MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._load_participants()
            elif choice == "2":
                self._show_groups()
            elif choice == "3":
                self._configure_prizes()
            elif choice == "4":
                self._start_lottery()
            elif choice == "5":
                self._show_summary()
            elif choice == "6":
                self._export_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    # ------------------------------------------------------- list management
    def _load_participants(self) -> None:
        print("1. Built-in default team building list")
        print("2. Custom txt list (one 'Name,Department' per line)")
        choice = self._ask("Select loading mode: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Invalid loading mode.")
            return
        self._verify_list(users, errors)

    def _verify_list(self, users: list[User], errors: list[str]) -> None:
        valid, duplicates = self.list_manager.validate_users(users)
        issues = list(errors)
        issues += [
            f"Duplicate Name - '{user.name}' ({user.department}) appears more than once and is skipped"
            for user in duplicates
        ]
        if not issues:
            self.users = valid
            print(f"Loaded {len(valid)} participants.")
            return

        print(f"Found {len(issues)} issue(s):")
        for issue in issues:
            print(f"  - {issue}")
        print(f"Valid participants: {len(valid)}")
        choice = self._ask(
            "Type 'remove' to discard invalid/duplicate data and continue, "
            "or 'terminate' to cancel the upload: "
        ).lower()
        if choice == "remove":
            if not valid:
                print("No valid participants remain; the list was not applied.")
                return
            self.users = valid
            print(f"Loaded {len(valid)} participants.")
        else:
            print("Upload terminated. The previous list is kept.")

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for department, count in sorted(info.items()):
            print(f"  {department}: {count} member(s)")

    # ------------------------------------------------------- prize management
    def _configure_prizes(self) -> None:
        while True:
            print(PRIZE_MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._print_prizes()
            elif choice == "2":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(error)
                else:
                    print("Preset prizes loaded.")
            elif choice == "3":
                self._add_custom_prize()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _print_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) or "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"{index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {avoid}"
            )

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            print("Prize name is required; cancelled.")
            return
        raw_quantity = self._ask("Quantity: ")
        try:
            quantity = int(raw_quantity)
        except ValueError:
            print("Quantity must be an integer; cancelled.")
            return
        if quantity <= 0:
            print("Quantity must be positive; cancelled.")
            return
        avoid_groups = self._select_avoid_groups()
        drawer = self._select_drawer()
        try:
            self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize added: {name}")

    def _select_avoid_groups(self) -> list[str]:
        groups = sorted(self.list_manager.get_group_info(self.users)) if self.users else []
        if groups:
            print("Available groups:")
            for index, group in enumerate(groups, start=1):
                print(f"  {index}. {group}")
        else:
            print("No participant list loaded; type group names directly.")
        raw = self._ask("Avoidance groups (numbers or names, comma-separated; Enter for none): ")
        selected: list[str] = []
        for token in [part.strip() for part in raw.split(",") if part.strip()]:
            if token.isdigit() and groups and 1 <= int(token) <= len(groups):
                name = groups[int(token) - 1]
            else:
                name = token
            if name not in selected:
                selected.append(name)
        return selected

    def _select_drawer(self) -> str | None:
        print("Associated lottery person:")
        print("  0. None")
        for index, person in enumerate(LOTTERY_PERSONS, start=1):
            print(f"  {index}. {person}")
        raw = self._ask("Select (Enter for none): ")
        if not raw or raw == "0":
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(LOTTERY_PERSONS):
            return LOTTERY_PERSONS[int(raw) - 1]
        print("Invalid selection; no lottery person assigned.")
        return None

    def _reorder_prizes(self) -> None:
        if not self.prize_manager.get_prizes():
            print("No prizes configured.")
            return
        self._print_prizes()
        raw = self._ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated:")
            self._print_prizes()
        else:
            print("Invalid order: each current serial number must appear exactly once.")

    # ------------------------------------------------------ lottery process
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        lottery = LotteryManager(self.users)
        self.lottery = lottery
        self.prizes_snapshot = prizes
        self.commands = []

        print("Lottery starts! Before each draw: Enter = draw, 'pause', or 'terminate'.")
        for index, prize in enumerate(prizes, start=1):
            print("=" * 60)
            print(f"Round {index}/{len(prizes)}: {prize.name}")
            print(f"Quantity: {prize.quantity}")
            print(f"Rule: {lottery.get_rule_description(prize)}")
            print("=" * 60)
            round_winners = self._run_round(lottery, prize)
            self._show_round_results(prize, round_winners)
        print("All lottery rounds completed.")
        self._show_summary()

    def _run_round(self, lottery: LotteryManager, prize: Prize) -> list[Winner]:
        winners: list[Winner] = []
        for position in range(1, prize.quantity + 1):
            command = self._control_prompt()
            if command == TERMINATE:
                print(f"Round terminated early after {len(winners)} winner(s).")
                break
            print(f"Currently drawing the {ordinal(position)} winner...")
            time.sleep(DRAW_DELAY_SECONDS)
            winner = lottery.draw_one(prize)
            if winner is None:
                print("No eligible participants remain for this prize; round ends.")
                break
            winners.append(winner)
            user = winner.user
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")
        return winners

    def _control_prompt(self) -> str | None:
        """Returns None to draw, or TERMINATE to end the current round."""
        while True:
            raw = self._ask("[Enter] draw next | pause | terminate: ").lower()
            if raw in ("", "continue"):
                return None
            if raw == TERMINATE:
                self._log_command(TERMINATE)
                return TERMINATE
            if raw == "pause":
                self._log_command("pause")
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    paused_raw = self._ask("(paused) > ").lower()
                    if paused_raw == "continue":
                        self._log_command("continue")
                        print("Lottery resumed.")
                        return None
                    if paused_raw == TERMINATE:
                        self._log_command(TERMINATE)
                        return TERMINATE
                    print("Unknown command. Type 'continue' or 'terminate'.")
            print("Unknown command. Use Enter, 'pause' or 'terminate'.")

    def _log_command(self, command_type: str) -> None:
        self.commands.append(ControlCommand(command_type=command_type))

    @staticmethod
    def _show_round_results(prize: Prize, winners: list[Winner]) -> None:
        print(f"Round results for {prize.name}:")
        if not winners:
            print("  (no winners)")
        for winner in winners:
            print(f"  #{winner.winning_order} {winner.user.name} ({winner.user.department})")

    # ---------------------------------------------------------- results
    def _show_summary(self) -> None:
        if self.lottery is None:
            print("No lottery has been run yet.")
            return
        by_prize = self.lottery.result_manager.get_winners_by_prize(self.prizes_snapshot)
        print("=" * 60)
        print("Complete winner list (by prize level, then winning order)")
        any_winner = False
        for prize_name, winners in by_prize.items():
            if not winners:
                continue
            any_winner = True
            print(f"\n{prize_name}")
            for winner in winners:
                print(
                    f"  {winner.winning_order}. {winner.user.name} "
                    f"({winner.user.department}) - {winner.winning_time:%H:%M:%S}"
                )
        if not any_winner:
            print("No winners recorded.")
        print("=" * 60)

    def _export_results(self) -> None:
        if self.lottery is None:
            print("No lottery results to export yet.")
            return
        _, message = self.lottery.result_manager.export_to_csv(self.prizes_snapshot)
        print(message)


def main() -> None:
    try:
        LotterySystemCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the lottery system.")
