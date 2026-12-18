"""Command-line interaction for the lottery system."""

import time

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager, describe_prize_rules
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

DRAW_DELAY_SECONDS = 0.8


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive menu-driven front end."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery_manager: LotteryManager | None = None
        self.lottery_done = False

    # ------------------------------------------------------------------ main loop
    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 60)
        try:
            while True:
                self._print_main_menu()
                choice = input("Select an option: ").strip()
                if choice == "1":
                    self.load_list()
                elif choice == "2":
                    self.show_groups()
                elif choice == "3":
                    self.configure_prizes()
                elif choice == "4":
                    self.start_lottery()
                elif choice == "5":
                    self.show_winners()
                elif choice == "6":
                    self.export_results()
                elif choice == "0":
                    print("Goodbye!")
                    break
                else:
                    print("Invalid option, please try again.")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting lottery system.")

    def _print_main_menu(self) -> None:
        print("\n--- Main Menu ---")
        print("1. Load participant list")
        print("2. View department groups")
        print("3. Configure prizes")
        print("4. Start lottery")
        print("5. View winners")
        print("6. Export winner list")
        print("0. Exit")

    # ------------------------------------------------------------- list management
    def load_list(self) -> None:
        print("\n1. Built-in default team building list")
        print("2. Upload custom txt list (format: Name,Department Group per line)")
        print("0. Cancel")
        choice = input("Select source: ").strip()

        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = input("Enter txt file path: ").strip().strip('"')
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Load cancelled.")
            return

        valid, duplicates = self.list_manager.validate_users(users)

        if errors or duplicates:
            print("\nValidation report:")
            for err in errors:
                print(f"  {err}")
            for dup in duplicates:
                print(f"  Duplicate Name: '{dup.name}' ({dup.department}) - extra entry ignored")
            print("Options:")
            print("  r - remove invalid data and continue with valid participants")
            print("  t - terminate upload")
            while True:
                cmd = input("Your choice (r/t): ").strip().lower()
                if cmd == "r":
                    break
                if cmd == "t":
                    print("Upload terminated. Participant list unchanged.")
                    return
                print("Please enter 'r' or 't'.")

        if not valid:
            print("No valid participants found. Participant list unchanged.")
            return

        self.users = valid
        print(f"Loaded {len(self.users)} valid participants.")
        self.show_groups()

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for dept, count in info.items():
            print(f"  {dept}: {count} people")
        print(f"  Total: {len(self.users)} people")

    # --------------------------------------------------------- prize configuration
    def configure_prizes(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. View prizes")
            print("4. Reorder lottery rounds")
            print("0. Back")
            choice = input("Select option: ").strip()
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for err in errors:
                        print(err)
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._view_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _add_custom_prize(self) -> None:
        name = input("Prize name: ").strip()
        while True:
            raw_qty = input("Prize quantity: ").strip()
            try:
                quantity = int(raw_qty)
                break
            except ValueError:
                print("Quantity must be an integer.")
        groups_raw = input("Avoidance groups (comma separated, blank for none): ").strip()
        groups = [g.strip() for g in groups_raw.split(",") if g.strip()]
        drawer = input("Associated lottery person (blank for none): ").strip() or None
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize added: {prize.name} (x{prize.quantity})")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nLottery rounds (in order):")
        for idx, prize in enumerate(prizes, start=1):
            print(f"{idx}. {prize.name} | quantity: {prize.quantity}")
            print(f"   Lottery person: {prize.associated_drawer or 'None'}")
            print(f"   Avoided groups: {', '.join(prize.avoid_groups) or 'None'}")
            print(f"   Rules: {describe_prize_rules(prize)}")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes to reorder.")
            return
        self._view_prizes()
        raw = input("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ").strip()
        try:
            order = [int(x) for x in raw.split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery order updated.")
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # ------------------------------------------------------------ lottery process
    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.lottery_done:
            print("The lottery has already been completed in this session.")
            return

        self.lottery_manager = LotteryManager(self.users)
        total = len(prizes)
        print(f"\nLottery started with {total} round(s).")
        for seq, prize in enumerate(prizes, start=1):
            self._run_round(seq, total, prize)
        self.lottery_done = True
        print("\nAll lottery rounds completed.")
        self.show_winners()

    def _await_command(self, paused: bool = False) -> str:
        while True:
            if paused:
                cmd = input("Lottery paused > ").strip().lower()
            else:
                cmd = input("Press Enter to draw the next winner, or type 'pause' / 'terminate': ").strip().lower()

            if cmd == "terminate":
                return "terminate"
            if cmd == "pause":
                if not paused:
                    paused = True
                    print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                continue
            if paused:
                if cmd == "continue":
                    print("Lottery resumed.")
                    return "continue"
                print("Please type 'continue' or 'terminate'.")
                continue
            if cmd in ("", "continue"):
                return "continue"
            print("Unknown command. Use Enter, 'pause' or 'terminate'.")

    def _run_round(self, seq: int, total: int, prize: Prize) -> None:
        assert self.lottery_manager is not None
        print(f"\n=== Round {seq}/{total}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {self.lottery_manager.describe_rules(prize)}")

        round_winners: list[tuple[int, User]] = []
        for order in range(1, prize.quantity + 1):
            if self._await_command() == "terminate":
                print("Current round terminated; skipping remaining draws of this prize.")
                break

            print(f"Currently drawing the {ordinal(order)} winner...")
            time.sleep(DRAW_DELAY_SECONDS)
            winner = self.lottery_manager.draw(prize)
            if winner is None:
                print("No eligible participants remain for this prize. Round ends.")
                break

            self.result_manager.add_winner(winner, prize)
            round_winners.append((order, winner))
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")

        print(f"\n--- Round {seq} results ({prize.name}) ---")
        if round_winners:
            for order, user in round_winners:
                print(f"  {ordinal(order)}: {user.name} ({user.department})")
        else:
            print("  No winners in this round.")

    # ---------------------------------------------------------------- results
    def show_winners(self) -> None:
        prizes = self.prize_manager.get_prizes()
        winners = self.result_manager.get_winners()
        if not winners:
            print("No winners yet.")
            return
        by_prize = self.result_manager.get_winners_by_prize(prizes)
        print("\n=== Winner List ===")
        for prize in prizes:
            entries = by_prize.get(prize.name, [])
            print(f"\n{prize.name}:")
            if not entries:
                print("  (no winners)")
            for w in entries:
                print(f"  {w.winning_order}. {w.user.name} ({w.user.department})")

    def export_results(self) -> None:
        if not self.result_manager.get_winners():
            print("No winners to export.")
            return
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)
