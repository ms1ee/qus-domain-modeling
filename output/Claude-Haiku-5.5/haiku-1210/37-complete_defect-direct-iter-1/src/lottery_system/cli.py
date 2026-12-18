"""Command-line interface for the lottery process."""

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def _ordinal(n: int) -> str:
    if 11 <= n % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _parse_csv_list(raw: str) -> list[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


class LotteryCLI:
    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery_manager: LotteryManager | None = None
        self.result_manager: ResultManager | None = None
        self.last_prizes: list[Prize] = []

    # ----- main loop -----

    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 60)
        while True:
            print("\n--- Main Menu ---")
            print("1. Load built-in default team building list")
            print("2. Upload custom txt list")
            print("3. View department groups")
            print("4. Configure prizes")
            print("5. Start lottery")
            print("6. Export last lottery results")
            print("0. Exit")
            choice = input("Select an option: ").strip()
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
                self._review_and_apply(users, errors)
            elif choice == "2":
                self._upload_custom_list()
            elif choice == "3":
                self._view_groups()
            elif choice == "4":
                self._prize_menu()
            elif choice == "5":
                self._start_lottery()
            elif choice == "6":
                self._export_last_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ----- list management -----

    def _upload_custom_list(self) -> None:
        path = input("Path to the txt file (Name,Department Group per line): ").strip().strip('"')
        if not path:
            print("No path given. Upload cancelled.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        self._review_and_apply(users, errors)

    def _review_and_apply(self, users: list[User], errors: list[str]) -> bool:
        if errors:
            print("Invalid entries found:")
            for err in errors:
                print("  " + err)
        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names found (later occurrences):")
            for dup in duplicates:
                print(f"  Duplicate: {dup.name} ({dup.department})")
        if not errors and not duplicates:
            self._set_users(valid)
            return True

        print("Options: 'r' = remove invalid/duplicate entries and keep the rest; "
              "'t' = terminate upload")
        choice = input("Your choice: ").strip().lower()
        if choice != "r":
            print("Upload terminated. Current list unchanged.")
            return False
        self._set_users(valid)
        print(f"Removed invalid/duplicate entries. Kept {len(valid)} valid participants.")
        return True

    def _set_users(self, users: list[User]) -> None:
        self.users = list(users)
        print(f"Participant list loaded: {len(self.users)} people.")

    def _view_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Current department groups:")
        for dept, count in info.items():
            print(f"  {dept}: {count} people")

    def _known_groups(self) -> set[str]:
        return set(self.list_manager.get_group_info(self.users).keys())

    # ----- prize configuration -----

    def _prize_menu(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. Set avoidance groups for a prize")
            print("4. Reorder prizes")
            print("5. View prizes")
            print("0. Back")
            choice = input("Select an option: ").strip()
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for err in errors:
                    print(err)
                print("Preset prizes loaded.")
            elif choice == "2":
                self._add_prize()
            elif choice == "3":
                self._set_avoid_groups()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                self._view_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for i, p in enumerate(prizes, start=1):
            print(f"  {i}. {p.name} | quantity: {p.quantity} | "
                  f"drawer: {p.associated_drawer or '-'} | "
                  f"avoid groups: {', '.join(p.avoid_groups) or '-'}")

    def _add_prize(self) -> None:
        name = input("Prize name: ").strip()
        if not name:
            print("Prize name must not be empty.")
            return
        try:
            quantity = int(input("Quantity: ").strip())
        except ValueError:
            print("Quantity must be an integer.")
            return
        drawer = input("Associated lottery person (blank for none): ").strip() or None
        groups = _parse_csv_list(input("Avoidance groups, comma-separated (blank for none): "))
        known = self._known_groups()
        for g in groups:
            if known and g not in known:
                print(f"Warning: group '{g}' is not in the current participant list.")
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize added: {name}")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._view_prizes()
        raw = input("Prize serial number: ").strip()
        if not raw.isdigit() or not (1 <= int(raw) <= len(prizes)):
            print("Invalid serial number.")
            return
        prize = prizes[int(raw) - 1]
        groups = _parse_csv_list(
            input("Avoidance groups, comma-separated (blank to clear): ")
        )
        known = self._known_groups()
        for g in groups:
            if known and g not in known:
                print(f"Warning: group '{g}' is not in the current participant list.")
        prize.avoid_groups = groups
        print(f"Avoidance groups for '{prize.name}' updated.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._view_prizes()
        raw = input("Enter the new order as serial numbers (e.g. '3 1 2'): ").strip()
        tokens = raw.replace(",", " ").split()
        try:
            order = [int(t) for t in tokens]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._view_prizes()
        else:
            print(f"Invalid order: must contain each serial number 1..{len(prizes)} exactly once.")

    # ----- lottery process -----

    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return

        self.lottery_manager = LotteryManager(self.users)
        self.result_manager = ResultManager()
        self.last_prizes = prizes

        total = len(prizes)
        print("\n" + "=" * 60)
        print("  LOTTERY START")
        print("=" * 60)
        for idx, prize in enumerate(prizes, start=1):
            self._run_round(idx, total, prize)

        self._show_final_results(prizes)
        answer = input("Export the winner list to a txt (CSV) file now? (y/n): ").strip().lower()
        if answer == "y":
            self._export_last_results()

    def _read_action(self) -> str:
        """Read the operator's command, handling 'pause' / 'continue' / 'terminate'."""
        cmd = input("Press Enter to draw next, or type 'pause' / 'terminate': ").strip().lower()
        while cmd == "pause":
            print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
            while True:
                sub = input("[continue / terminate] > ").strip().lower()
                if sub in ("continue", "terminate"):
                    break
                print("Please type 'continue' or 'terminate'.")
            if sub == "terminate":
                return "terminate"
            print("Lottery resumed.")
            cmd = input("Press Enter to draw next, or type 'pause' / 'terminate': ").strip().lower()
        return cmd

    def _run_round(self, idx: int, total: int, prize: Prize) -> None:
        lm = self.lottery_manager
        rm = self.result_manager
        assert lm is not None and rm is not None

        print(f"\n--- Round {idx}/{total}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {lm.describe_rules(prize)}")

        lm.start_round(prize)
        round_results = []
        drawn = 0
        while drawn < prize.quantity:
            action = self._read_action()
            if action == "terminate":
                print("Round terminated by operator.")
                break
            if action not in ("", "draw", "next"):
                print("Unknown command. Press Enter to draw, or type 'pause' / 'terminate'.")
                continue

            position = drawn + 1
            print(f"Currently drawing the {_ordinal(position)} winner...")
            user = lm.draw_winner(prize)
            if user is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            winner = rm.add_winner(user, prize)
            round_results.append(winner)
            drawn += 1
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        lm.finish_round(prize)

        print(f"\nResults of round {idx} ({prize.name}):")
        if not round_results:
            print("  (no winners in this round)")
        for n, w in enumerate(round_results, start=1):
            print(f"  {n}. {w.user.name} ({w.user.department})")

    def _show_final_results(self, prizes: list[Prize]) -> None:
        rm = self.result_manager
        assert rm is not None
        by_prize = rm.get_winners_by_prize(prizes)
        print("\n" + "=" * 60)
        print("  FINAL WINNER LIST")
        print("=" * 60)
        for prize_name, winners in by_prize.items():
            print(f"\n[{prize_name}]")
            if not winners:
                print("  (no winners)")
            for w in winners:
                print(f"  {w.user.name} | {w.user.department}")

    def _export_last_results(self) -> None:
        if self.result_manager is None or not self.last_prizes:
            print("No lottery results available to export.")
            return
        ok, message = self.result_manager.export_to_csv(self.last_prizes)
        print(message)


def main() -> None:
    LotteryCLI().run()
