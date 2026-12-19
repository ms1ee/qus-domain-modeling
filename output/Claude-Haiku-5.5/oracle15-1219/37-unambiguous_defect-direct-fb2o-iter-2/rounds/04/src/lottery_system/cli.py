"""Command-line interface for the team building smart lottery system."""

from lottery_system.models import MA_JIAQI
from lottery_system.services.list_manager import ListManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.result_manager import ResultManager


def ordinal(n: int) -> str:
    """Return the English ordinal form of a positive integer (1st, 2nd, ...)."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotterySystemCLI:
    """Interactive command-line controller for the whole lottery process."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users = []

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    # ------------------------------------------------------------------
    # Main menu
    # ------------------------------------------------------------------
    def run(self):
        print("=" * 60)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 60)
        while True:
            print("\nMain Menu")
            print("  1. Participant list management")
            print("  2. View department groups")
            print("  3. Prize configuration")
            print("  4. Start lottery")
            print("  0. Exit")
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._list_menu()
            elif choice == "2":
                self._show_groups()
            elif choice == "3":
                self._prize_menu()
            elif choice == "4":
                self._start_lottery()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------------
    # 2.1 List management
    # ------------------------------------------------------------------
    def _list_menu(self):
        print("\nParticipant List")
        print("  1. Load built-in default team building list")
        print("  2. Upload custom txt list (format: one 'Name,Department' per line)")
        print("  0. Back")
        choice = self._ask("Select an option: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter txt file path: ").strip('"')
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        final_users = self._review_list(users, errors)
        if final_users is None:
            print("Upload terminated. Previous list kept.")
            return
        if not final_users:
            print("No valid participants remain. Previous list kept.")
            return
        self.users = final_users
        print(f"Loaded {len(self.users)} valid participants.")
        self._show_groups()

    def _review_list(self, users, errors):
        """Show verification issues and let the user resolve them.

        Returns the final list of users, or None if the upload is terminated.
        """
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            return valid

        print("\nList verification found issues:")
        for error in errors:
            print(f"  {error}")
        for dup in duplicates:
            print(f"  Duplicate Entry: {dup.name} ({dup.department}) - name already exists, first occurrence kept")

        print("Options:")
        print("  1. Remove invalid/duplicate data and continue")
        print("  2. Manually remove entries by name")
        print("  3. Terminate upload")
        while True:
            choice = self._ask("Select an option: ")
            if choice == "1":
                return valid
            if choice == "2":
                raw = self._ask("Enter names to remove (comma-separated): ")
                to_remove = {n.strip() for n in raw.split(",") if n.strip()}
                result = [u for u in valid if u.name not in to_remove]
                print(f"Removed {len(valid) - len(result)} entr(ies).")
                return result
            if choice == "3":
                return None
            print("Invalid option, please try again.")

    def _show_groups(self):
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print(f"\nValid department groups ({len(info)}):")
        for dept, count in info.items():
            print(f"  - {dept}: {count} people")

    # ------------------------------------------------------------------
    # 2.2 Prize configuration
    # ------------------------------------------------------------------
    def _prize_menu(self):
        while True:
            print("\nPrize Configuration")
            print("  1. Load default prize library")
            print("  2. Add custom prize")
            print("  3. View prizes and lottery order")
            print("  4. Set lottery order (serial numbers)")
            print("  0. Back")
            choice = self._ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(f"  {error}")
                else:
                    print("Default prize library loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._view_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _view_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nLottery order:")
        for i, prize in enumerate(prizes, 1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "None"
            print(f"  {i}. {prize.name} | Quantity: {prize.quantity} | "
                  f"Avoid groups: {avoid} | Lottery person: {drawer}")

    def _choose_groups(self) -> list[str]:
        groups = list(self.list_manager.get_group_info(self.users).keys()) if self.users else []
        if groups:
            print("Available groups:")
            for i, group in enumerate(groups, 1):
                print(f"  {i}. {group}")
        raw = self._ask("Avoid groups (numbers or names, comma-separated; blank for none): ")
        selected: list[str] = []
        for token in [t.strip() for t in raw.split(",") if t.strip()]:
            if token.isdigit() and groups and 1 <= int(token) <= len(groups):
                value = groups[int(token) - 1]
            else:
                value = token
            if value not in selected:
                selected.append(value)
        return selected

    def _add_custom_prize(self):
        name = self._ask("Prize name: ")
        while True:
            raw = self._ask("Quantity: ")
            if raw.isdigit() and int(raw) > 0:
                quantity = int(raw)
                break
            print("Quantity must be a positive integer.")
        avoid_groups = self._choose_groups()
        drawer = self._ask("Associated lottery person (blank for none): ")
        try:
            self.prize_manager.add_prize(name, quantity, avoid_groups, drawer or None)
            print("Prize added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _reorder_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._view_prizes()
        raw = self._ask("Enter new order as serial numbers (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            print("Invalid input: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery order updated.")
            self._view_prizes()
        else:
            print(f"Invalid order: must be a permutation of 1..{len(prizes)}.")

    # ------------------------------------------------------------------
    # 2.3 / 2.4 / 2.5 Lottery process
    # ------------------------------------------------------------------
    def _start_lottery(self):
        if not self.users:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        lottery = LotteryManager(self.users)
        self.result_manager = ResultManager()

        print("\n=== Lottery started ===")
        print("Press Enter to draw the next winner. Commands: 'pause', 'continue', 'terminate'.")
        for round_no, prize in enumerate(prizes, 1):
            self._run_round(round_no, prize, lottery)
            lottery.finish_round(prize)

        self._show_summary(prizes)

    def _run_round(self, round_no, prize, lottery):
        drawer = prize.associated_drawer or "None"
        print(f"\n--- Round {round_no}: {prize.name} ---")
        print(f"Quantity: {prize.quantity} | Lottery person: {drawer}")
        print(f"Rule: {lottery.describe_rules(prize)}")

        round_winners = []
        drawn = 0
        while drawn < prize.quantity:
            cmd = self._ask(
                f"[Enter] draw the {ordinal(drawn + 1)} winner / pause / terminate: "
            ).lower()
            if cmd == "terminate":
                print("Round terminated manually.")
                break
            if cmd == "pause":
                if not self._wait_while_paused():
                    break
                continue
            if cmd == "continue":
                print("Lottery is not paused.")
                continue
            if cmd:
                print("Unknown command.")
                continue

            print(f"Currently drawing the {ordinal(drawn + 1)} winner...")
            winner = lottery.draw_one(prize)
            if winner is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            self.result_manager.add_winner(winner, prize)
            round_winners.append(winner)
            drawn += 1
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")

        print(f"\nRound {round_no} results ({prize.name}):")
        if not round_winners:
            print("  (no winners in this round)")
        for i, winner in enumerate(round_winners, 1):
            print(f"  {i}. {winner.name} ({winner.department})")

    def _wait_while_paused(self) -> bool:
        """Block while paused. Returns False if the round was terminated."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            cmd = self._ask("(paused) > ").lower()
            if cmd == "continue":
                print("Lottery resumed.")
                return True
            if cmd == "terminate":
                print("Round terminated manually.")
                return False
            print("Please type 'continue' or 'terminate'.")

    def _show_summary(self, prizes):
        ordered = self.result_manager.sort_prizes_by_level(prizes)
        grouped = self.result_manager.get_winners_by_prize(ordered)
        print("\n=== Final Winner List ===")
        for prize in ordered:
            winners = grouped[prize.name]
            print(f"\n{prize.name} ({len(winners)}/{prize.quantity} drawn)")
            if not winners:
                print("  (no winners)")
            for i, winner in enumerate(winners, 1):
                print(f"  {i}. {winner.user.name} ({winner.user.department})")

        choice = self._ask("\nExport the winner list to a txt/CSV file? (y/n): ").lower()
        if choice in ("y", "yes"):
            _, message = self.result_manager.export_to_csv(ordered)
            print(message)


def main():
    try:
        LotterySystemCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExited.")
