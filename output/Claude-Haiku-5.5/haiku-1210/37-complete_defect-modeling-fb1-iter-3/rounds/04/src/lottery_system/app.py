"""Command-line application: menus, lottery process control and result display."""

import time

from lottery_system.console import Console
from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import Winner

DRAW_INTERVAL_SECONDS = 0.5


def ordinal(n: int) -> str:
    """Return the English ordinal form of n, e.g. 1st, 2nd, 11th."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class _RoundControl:
    """Mutable state of the currently running round."""

    def __init__(self) -> None:
        self.paused = False


class LotteryApp:
    """Interactive controller of the whole lottery process."""

    def __init__(self, console: Console | None = None) -> None:
        self.console = console or Console()
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []

    # ------------------------------------------------------------------ main
    def run(self) -> None:
        try:
            self._print_banner()
            while True:
                self._print_main_menu()
                choice = self.console.ask("Select an option: ")
                if choice == "1":
                    self._list_menu()
                elif choice == "2":
                    self._prize_menu()
                elif choice == "3":
                    self._start_lottery()
                elif choice == "0":
                    print("Goodbye!")
                    return
                else:
                    print("Invalid option, please try again.")
        except EOFError:
            print("\nInput closed. Exiting.")
        except KeyboardInterrupt:
            print("\nInterrupted. Exiting.")

    def _print_banner(self) -> None:
        print("=" * 60)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 60)

    def _print_main_menu(self) -> None:
        print()
        print("Main Menu")
        print("  1. Manage participant list")
        print("  2. Configure prizes")
        print("  3. Start lottery")
        print("  0. Exit")

    # ------------------------------------------------------------ list menu
    def _list_menu(self) -> None:
        while True:
            print()
            print("Participant List")
            print("  1. Load built-in default list")
            print("  2. Upload custom txt list (format: Name,Department Group per line)")
            print("  3. View department groups and member counts")
            print("  0. Back")
            choice = self.console.ask("Select an option: ")
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
                self._set_users(users, errors)
            elif choice == "2":
                self._upload_custom_list()
            elif choice == "3":
                self._show_groups()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _set_users(self, users: list[User], errors: list[str]) -> None:
        if errors:
            print("Validation issues:")
            for error in errors:
                print(f"  {error}")
        self.users = list(users)
        print(f"Participant list loaded: {len(self.users)} valid participant(s).")

    def _upload_custom_list(self) -> None:
        path = self.console.ask("Enter the path of the txt file: ").strip('"').strip("'")
        if not path:
            print("No path entered. Upload cancelled.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        if errors:
            print(f"Found {len(errors)} issue(s) in the file:")
            for error in errors:
                print(f"  {error}")
            decision = self.console.ask(
                "Type 'remove' to drop the invalid/duplicate entries and continue, "
                "or 'terminate' to cancel the upload: "
            ).lower()
            if decision != "remove":
                print("Upload cancelled. Current participant list is unchanged.")
                return
        if not users:
            print("No valid participants found. Upload cancelled.")
            return
        self.users = list(users)
        print(f"Custom list loaded: {len(self.users)} valid participant(s).")

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for index, (group, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {group}: {count} member(s)")

    # ----------------------------------------------------------- prize menu
    def _prize_menu(self) -> None:
        while True:
            print()
            print("Prize Configuration")
            print("  1. Load preset prize library")
            print("  2. Add custom prize")
            print("  3. View prizes (current lottery order)")
            print("  4. Reorder prizes")
            print("  0. Back")
            choice = self.console.ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"  {error}")
                print("Preset prize library loaded.")
            elif choice == "2":
                self._add_prize()
            elif choice == "3":
                self._show_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) or "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"avoid groups: {groups} | lottery person: {drawer}"
            )

    def _ask_groups(self) -> list[str]:
        groups = list(self.list_manager.get_group_info(self.users).keys())
        if groups:
            print("Available department groups:")
            for index, group in enumerate(groups, start=1):
                print(f"  {index}. {group}")
        else:
            print("No participant list loaded; group names will be accepted as typed.")
        while True:
            raw = self.console.ask("Avoidance groups (numbers or names, comma-separated, blank for none): ")
            if not raw:
                return []
            selected: list[str] = []
            valid = True
            for token in (part.strip() for part in raw.split(",")):
                if not token:
                    continue
                name: str | None = None
                if token.isdigit() and 1 <= int(token) <= len(groups):
                    name = groups[int(token) - 1]
                else:
                    name = next((g for g in groups if g.casefold() == token.casefold()), None)
                    if name is None and not groups:
                        name = token
                if name is None:
                    print(f"Unknown group '{token}', please try again.")
                    valid = False
                    break
                if name not in selected:
                    selected.append(name)
            if valid:
                return selected

    def _add_prize(self) -> None:
        name = self.console.ask("Prize name: ")
        if not name:
            print("Prize name cannot be empty.")
            return
        quantity_raw = self.console.ask("Quantity: ")
        if not quantity_raw.isdigit() or int(quantity_raw) <= 0:
            print("Quantity must be a positive integer.")
            return
        groups = self._ask_groups()
        drawer = self.console.ask("Associated lottery person (blank for none): ") or None
        try:
            self.prize_manager.add_prize(name, int(quantity_raw), groups, drawer)
            print("Prize added.")
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = self.console.ask("Enter the new order as serial numbers separated by commas (e.g. 2,1,3): ")
        try:
            order = [int(token) for token in raw.split(",") if token.strip()]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # -------------------------------------------------------- lottery flow
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return

        lottery = LotteryManager(self.users)
        print()
        print("Lottery starts! Type 'pause', 'continue' or 'terminate' at any time.")
        for round_no, prize in enumerate(prizes, start=1):
            print("=" * 60)
            print(f"Round {round_no}: {prize.name} | quantity: {prize.quantity}")
            print(f"Rules: {lottery.describe_rules(prize)}")
            print("=" * 60)

            winners, terminated = self._run_round(lottery, prize)
            lottery.finish_round(prize, [winner.user for winner in winners])

            if winners:
                print(f"Round {round_no} results:")
                for winner in winners:
                    print(f"  {winner.winning_order}. {winner.user.name} ({winner.user.department})")
            else:
                print(f"Round {round_no} produced no winners.")
            if terminated:
                print(f"Round {round_no} was terminated and skipped.")

        print()
        print("=" * 60)
        print("All rounds completed. Winner list:")
        print("=" * 60)
        winners_by_prize = lottery.result_manager.get_winners_by_prize(prizes)
        for prize_name, winners in winners_by_prize.items():
            print(f"{prize_name}:")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  {winner.user.name} ({winner.user.department})")

        answer = self.console.ask("Export the winner list to a CSV txt file? (y/n): ").lower()
        if answer in ("y", "yes"):
            _, message = lottery.result_manager.export_to_csv(prizes)
            print(message)

    def _run_round(self, lottery: LotteryManager, prize) -> tuple[list[Winner], bool]:
        """Run one round. Returns (winners drawn in this round, terminated flag)."""
        winners: list[Winner] = []
        control = _RoundControl()
        while len(winners) < prize.quantity:
            if not self._process_commands(control):
                return winners, True

            print(f"Currently drawing the {ordinal(len(winners) + 1)} winner...")
            time.sleep(DRAW_INTERVAL_SECONDS)
            if not self._process_commands(control):
                return winners, True

            winner = lottery.draw_winner(prize)
            if winner is None:
                print("No eligible candidates remain for this prize; the round ends early.")
                break
            winners.append(winner)
            print(
                f"Congratulations {winner.user.name} ({winner.user.department}) "
                f"for winning {prize.name}"
            )
        return winners, False

    def _process_commands(self, control: _RoundControl) -> bool:
        """Handle pending control commands.

        Blocks while paused. Returns False when the current round must be terminated.
        """
        while True:
            line = self.console.read_command(block=control.paused)
            if line is None:
                return True
            command = line.strip().lower()
            if not command:
                continue
            if command == "pause":
                if not control.paused:
                    control.paused = True
                    print("Lottery paused. Type 'continue' to resume or 'terminate' to skip this round.")
            elif command == "continue":
                if control.paused:
                    control.paused = False
                    print("Lottery resumed.")
                else:
                    print("Lottery is not paused.")
            elif command == "terminate":
                print("Terminating the current round...")
                return False
            else:
                print(f"Unknown command '{line.strip()}'. Available commands: pause, continue, terminate.")


def main() -> None:
    LotteryApp().run()
