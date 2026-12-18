"""Command-line interface: list setup, prize configuration, lottery control and results."""

from __future__ import annotations

from lottery_system.config import CHENG_RU_GROUP, LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


class ExitRequested(Exception):
    """Raised when the user quits or the input stream is closed."""


def ask(prompt: str) -> str:
    """Read a stripped line of input; raises ExitRequested on EOF."""
    try:
        return input(prompt).strip()
    except EOFError as exc:
        raise ExitRequested() from exc


def ordinal(n: int) -> str:
    """Return the English ordinal form of n (1st, 2nd, 3rd, 11th...)."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def describe_rules(prize: Prize) -> str:
    """Human-readable description of the rules applied to a prize round."""
    rules: list[str] = ["excludes previous winners"]
    drawer = prize.associated_drawer
    if drawer == LI_BIN:
        rules.append("group avoidance not applied (Li Bin)")
    elif prize.avoid_groups:
        rules.append("avoids groups: " + ", ".join(prize.avoid_groups))
    if drawer == MA_JIAQI:
        rules.append(f"{CHENG_RU_GROUP} protection applies if triggered")
    if drawer:
        rules.insert(0, f"lottery person: {drawer}")
    return "; ".join(rules)


class LotteryCLI:
    """Interactive controller for the whole lottery process."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery_manager: LotteryManager | None = None

    # ------------------------------------------------------------------ flow
    def run(self) -> None:
        print("=" * 60)
        print("Company Team Building Smart Lottery System")
        print("=" * 60)
        self.setup_list()
        self.setup_prizes()
        self.run_lottery()
        self.show_results()
        self.export_results()
        print("Thank you for using the lottery system.")

    # ------------------------------------------------------- list management
    def setup_list(self) -> None:
        while True:
            print("\n--- Name List Setup ---")
            print("1. Load built-in default team building list")
            print("2. Upload custom txt list (format per line: Name,Department Group)")
            print("q. Quit")
            choice = ask("Select an option: ").lower()
            if choice == "q":
                raise ExitRequested()
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = ask("Enter the path of the txt file: ")
                users, errors = self.list_manager.load_custom_list(path)
            else:
                print("Invalid option.")
                continue

            valid, duplicates = self.list_manager.validate_users(users)
            if errors or duplicates:
                self._print_issues(errors, duplicates)
                resolved = self._resolve_issues(valid)
                if resolved is None:
                    print("Upload terminated. Returning to list setup.")
                    continue
                valid = resolved

            if not valid:
                print("No valid entries available. Please try again.")
                continue

            self.users = valid
            print(f"\nLoaded {len(self.users)} valid entries.")
            self._show_groups()
            return

    def _print_issues(self, errors: list[str], duplicates: list[User]) -> None:
        print("\n--- Validation Issues ---")
        for error in errors:
            print(error)
        for user in duplicates:
            print(f"Duplicate Name: '{user.name}' ({user.department}) was ignored.")

    def _resolve_issues(self, valid: list[User]) -> list[User] | None:
        """Let the operator decide how to handle invalid data. None means terminate."""
        while True:
            print("[r] Remove invalid data and continue with valid entries")
            print("[m] Manually enter names to remove, then continue")
            print("[t] Terminate upload")
            choice = ask("Select an option: ").lower()
            if choice == "r":
                return valid
            if choice == "m":
                raw = ask("Enter names to remove (comma separated): ")
                remove = {name.strip().casefold() for name in raw.split(",") if name.strip()}
                return [user for user in valid if user.name.casefold() not in remove]
            if choice == "t":
                return None
            print("Invalid option.")

    def _show_groups(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        print("\n--- Department Groups ---")
        if not info:
            print("(no groups)")
        for department, count in info.items():
            print(f"{department}: {count} people")

    # ----------------------------------------------------- prize management
    def setup_prizes(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. Reorder lottery rounds")
            print("4. Show prizes")
            print("5. View department groups")
            print("6. Finish configuration and start lottery")
            choice = ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(error)
                else:
                    print("Preset prize library loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "4":
                self._show_prizes()
            elif choice == "5":
                self._show_groups()
            elif choice == "6":
                if not self.prize_manager.get_prizes():
                    print("Please add at least one prize before starting.")
                    continue
                self._show_prizes()
                return
            else:
                print("Invalid option.")

    def _add_custom_prize(self) -> None:
        name = ask("Prize name: ")
        while True:
            raw = ask("Quantity: ")
            try:
                quantity = int(raw)
                break
            except ValueError:
                print("Please enter a valid integer.")
        known_groups = list(self.list_manager.get_group_info(self.users).keys())
        print("Available groups: " + (", ".join(known_groups) if known_groups else "(none)"))
        raw_groups = ask("Avoidance groups (comma separated, empty for none): ")
        avoid_groups = [group.strip() for group in raw_groups.split(",") if group.strip()]
        for group in avoid_groups:
            if group not in known_groups:
                print(f"Warning: group '{group}' does not exist in the current list.")
        drawer = ask("Associated lottery person (empty for none): ") or None
        try:
            self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
            print("Prize added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _reorder_prizes(self) -> None:
        self._show_prizes()
        raw = ask("Enter new order as serial numbers (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
        else:
            print("Invalid order: must contain each current serial number exactly once.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        print("\n--- Lottery Sequence ---")
        if not prizes:
            print("(no prizes configured)")
        for index, prize in enumerate(prizes, start=1):
            print(f"{index}. {prize.name} | Quantity: {prize.quantity} | {describe_rules(prize)}")

    # ------------------------------------------------------ lottery process
    def run_lottery(self) -> None:
        self.lottery_manager = LotteryManager(self.users)
        prizes = self.prize_manager.get_prizes()
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            self._run_round(prize, index, total)

    def _run_round(self, prize: Prize, index: int, total: int) -> None:
        lottery = self.lottery_manager
        assert lottery is not None
        round_winners: list[User] = []

        print(f"\n=== Round {index}/{total} ===")
        print(f"Prize: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {describe_rules(prize)}")
        print(f"Eligible candidates now: {len(lottery.get_eligible_pool(prize))}")
        ask("Press Enter to start this round...")

        position = 1
        while position <= prize.quantity:
            print(f"Currently drawing the {ordinal(position)} winner...")
            command = ask("[Enter] draw | pause | terminate: ").lower()
            if command == "pause":
                if not self._wait_while_paused():
                    break
            elif command == "terminate":
                print("Round terminated by operator. Skipping remaining draws.")
                break
            elif command != "":
                print("Unknown command.")
                continue

            winner = lottery.draw_one(prize)
            if winner is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            round_winners.append(winner)
            self.result_manager.add_winner(winner, prize)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}")
            position += 1

        lottery.finish_round(prize, round_winners)
        print(f"\n--- Round {index} Results: {prize.name} ({len(round_winners)}/{prize.quantity}) ---")
        if round_winners:
            for number, user in enumerate(round_winners, start=1):
                print(f"  {number}. {user.name} ({user.department})")
        else:
            print("  No winners in this round.")

    def _wait_while_paused(self) -> bool:
        """Block until 'continue' (returns True) or 'terminate' (returns False)."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = ask("paused> ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                print("Round terminated by operator. Skipping remaining draws.")
                return False
            print("Please type 'continue' or 'terminate'.")

    # ---------------------------------------------------------------- results
    def show_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n=== Final Winner List ===")
        print(f"{'Name':<20} | {'Department':<30} | Prize")
        for prize in prizes:
            winners = grouped.get(prize.name, [])
            if not winners:
                print(f"{'(no winners)':<20} | {'-':<30} | {prize.name}")
                continue
            for winner in winners:
                print(f"{winner.user.name:<20} | {winner.user.department:<30} | {prize.name}")

    def export_results(self) -> None:
        choice = ask("Export the winner list to file now? (y/n): ").lower()
        if choice == "y":
            _, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
            print(message)


def main() -> int:
    """Run the interactive lottery system. Returns a process exit code."""
    cli = LotteryCLI()
    try:
        cli.run()
    except (ExitRequested, KeyboardInterrupt):
        print("\nLottery system exited.")
    return 0
