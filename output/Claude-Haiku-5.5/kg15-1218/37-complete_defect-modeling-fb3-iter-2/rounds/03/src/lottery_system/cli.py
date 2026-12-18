"""Command-line interface for the lottery process."""

from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


MAIN_MENU = """
==== Team Building Smart Lottery ====
1. Load participant list
2. View department groups
3. Manage prizes
4. Start lottery
5. View winners
6. Export winner list
0. Exit
"""

PRIZE_MENU = """
-- Prize Management --
1. View prizes
2. Load preset prize library
3. Add custom prize
4. Edit avoidance groups of a prize
5. Reorder prizes
0. Back
"""


class LotteryApp:
    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users = []
        self.list_loaded = False
        self.lottery_manager: LotteryManager | None = None
        self.completed_prizes: set[str] = set()

    # ----- main loop -----

    def run(self) -> None:
        print("Welcome to the Team Building Smart Lottery System.")
        while True:
            print(MAIN_MENU)
            choice = input("Select option: ").strip()
            if choice == "1":
                self.load_participants()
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
                print("Goodbye.")
                break
            else:
                print("Invalid option, please try again.")

    # ----- list management -----

    def load_participants(self) -> None:
        print("1. Built-in default list")
        print("2. Custom txt list (format per line: Name,Department Group)")
        mode = input("Select loading mode: ").strip()
        if mode == "1":
            users, errors = self.list_manager.load_default_list()
        elif mode == "2":
            path = input("Enter txt file path: ").strip().strip('"')
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Invalid loading mode.")
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self._accept_list(valid)
            return

        print("The list contains problems:")
        for error in errors:
            print(f"  {error}")
        for dup in duplicates:
            print(f"  Duplicate Entry: {dup.name} ({dup.department}) - name already exists")
        print(f"Valid participants available: {len(valid)}")
        choice = input(
            "Enter 'r' to remove invalid/duplicate entries and continue, "
            "or 't' to terminate upload: "
        ).strip().lower()
        if choice == "r":
            self._accept_list(valid)
        else:
            print("Upload terminated. Previous list is retained.")

    def _accept_list(self, valid) -> None:
        if not valid:
            print("No valid participants found. List not loaded.")
            return
        self.users = valid
        self.list_loaded = True
        self.lottery_manager = None
        self.completed_prizes = set()
        print(f"Loaded {len(valid)} participants.")

    def show_groups(self) -> None:
        if not self.list_loaded:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for group, count in info.items():
            print(f"  {group}: {count} people")
        print(f"Total: {len(self.users)} people in {len(info)} groups")

    # ----- prize management -----

    def prize_menu(self) -> None:
        while True:
            print(PRIZE_MENU)
            choice = input("Select option: ").strip()
            if choice == "1":
                self._show_prizes()
            elif choice == "2":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(error)
                else:
                    print("Preset prize library loaded.")
            elif choice == "3":
                self._add_custom_prize()
            elif choice == "4":
                self._edit_avoid_groups()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "0":
                break
            else:
                print("Invalid option, please try again.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for i, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {i}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {drawer} | avoid groups: {groups}"
            )

    def _add_custom_prize(self) -> None:
        name = input("Prize name: ").strip()
        qty_raw = input("Quantity: ").strip()
        if not qty_raw.isdigit() or int(qty_raw) <= 0:
            print("Quantity must be a positive integer. Prize not added.")
            return
        drawer = input("Associated lottery person (blank for none): ").strip() or None
        groups = self._select_groups()
        if groups is None:
            print("Prize not added.")
            return
        try:
            self.prize_manager.add_prize(name, int(qty_raw), groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _edit_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = input("Select prize number: ").strip()
        if not raw.isdigit() or not 1 <= int(raw) <= len(prizes):
            print("Invalid prize number.")
            return
        prize = prizes[int(raw) - 1]
        groups = self._select_groups()
        if groups is None:
            print("Avoidance groups not changed.")
            return
        self.prize_manager.update_avoid_groups(prize.name, groups)
        print(f"Avoidance groups for '{prize.name}' updated.")

    def _select_groups(self):
        """Return selected group names, [] for none, or None on invalid input."""
        if not self.list_loaded:
            print("Load a participant list first to choose department groups.")
            return []
        groups = sorted(self.list_manager.get_group_info(self.users))
        for i, group in enumerate(groups, start=1):
            print(f"  {i}. {group}")
        raw = input("Enter group numbers separated by commas (blank for none): ").strip()
        if not raw:
            return []
        selected: list[str] = []
        for token in raw.replace(" ", ",").split(","):
            token = token.strip()
            if not token:
                continue
            if not token.isdigit() or not 1 <= int(token) <= len(groups):
                print(f"Invalid group number: {token}")
                return None
            group = groups[int(token) - 1]
            if group not in selected:
                selected.append(group)
        return selected

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = input(
            "Enter new order as serial numbers separated by spaces (e.g. 2 1 3): "
        ).strip()
        tokens = raw.replace(",", " ").split()
        if not tokens or not all(t.isdigit() for t in tokens):
            print("Invalid input. Order not changed.")
            return
        order = [int(t) for t in tokens]
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
        else:
            print("Order must contain every current serial number exactly once.")

    # ----- lottery process -----

    def start_lottery(self) -> None:
        if not self.list_loaded:
            print("Load a participant list before starting the lottery.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Add prizes before starting the lottery.")
            return
        if self.lottery_manager is None:
            self.lottery_manager = LotteryManager(self.users)

        pending = [p for p in prizes if p.name not in self.completed_prizes]
        if not pending:
            print("All prize rounds have already been drawn.")
            return

        print(f"Lottery starts with {len(pending)} round(s).")
        total = len(prizes)
        for round_no, prize in enumerate(prizes, start=1):
            if prize.name in self.completed_prizes:
                continue
            self._run_round(round_no, total, prize)
        print("\nAll lottery rounds in this session are finished.")
        self.show_results()

    def _run_round(self, round_no: int, total: int, prize) -> None:
        lm = self.lottery_manager
        print("=" * 60)
        print(f"Round {round_no}/{total}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {lm.describe_rules(prize)}")
        print("=" * 60)

        round_winners = []
        for k in range(1, prize.quantity + 1):
            if self._ask_control() == "terminate":
                print("Round terminated. Remaining quantity skipped.")
                break
            print(f"Currently drawing the {ordinal(k)} winner...")
            winner = lm.draw_one(prize)
            if winner is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            round_winners.append(winner)
            print(
                f"Congratulations {winner.name} ({winner.department}) "
                f"for winning {prize.name}"
            )

        lm.record_round_result(prize, round_winners)
        self.completed_prizes.add(prize.name)

        print(f"\nRound results for {prize.name}:")
        if not round_winners:
            print("  (no winners)")
        for i, user in enumerate(round_winners, start=1):
            print(f"  {i}. {user.name} ({user.department})")

    def _ask_control(self) -> str:
        """Return 'draw' or 'terminate' after handling pause/continue commands."""
        while True:
            cmd = input("Press Enter to draw next, or type pause / terminate: ").strip().lower()
            if cmd in ("", "continue"):
                return "draw"
            if cmd == "terminate":
                return "terminate"
            if cmd == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    paused_cmd = input("(paused) > ").strip().lower()
                    if paused_cmd == "continue":
                        print("Lottery resumed.")
                        return "draw"
                    if paused_cmd == "terminate":
                        return "terminate"
                    print("Only 'continue' or 'terminate' is accepted while paused.")
            print("Unknown command. Use Enter, 'pause' or 'terminate'.")

    # ----- results -----

    def show_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if self.lottery_manager is None:
            print("No winners yet.")
            return
        grouped = self.lottery_manager.result_manager.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            print("No winners yet.")
            return
        print("\n==== Winner List ====")
        for prize_name, winners in grouped.items():
            if not winners:
                continue
            print(f"{prize_name}:")
            for w in winners:
                print(f"  #{w.draw_order} {w.user.name} ({w.user.department})")

    def export_results(self) -> None:
        if self.lottery_manager is None:
            print("No lottery results to export.")
            return
        prizes = self.prize_manager.get_prizes()
        _, message = self.lottery_manager.result_manager.export_to_csv(prizes)
        print(message)


def main() -> int:
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
    return 0
