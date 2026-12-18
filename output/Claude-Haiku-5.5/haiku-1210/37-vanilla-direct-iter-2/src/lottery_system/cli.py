"""Command-line interface for the team building lottery."""

from __future__ import annotations

from lottery_system.models import CHENG_RU_GROUP, DRAWERS, LI_BIN, MA_JIAQI, Prize, User, names_equal
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive menu-driven lottery application."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.users_loaded = False
        self.lottery: LotteryManager | None = None
        self.drawn_prizes: set[str] = set()

    # ------------------------------------------------------------------ main
    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building Smart Lottery System")
        print("=" * 60)
        while True:
            self._print_menu()
            try:
                choice = input("Select an option: ").strip()
                if choice == "1":
                    self._load_default_list()
                elif choice == "2":
                    self._upload_custom_list()
                elif choice == "3":
                    self._show_groups()
                elif choice == "4":
                    self._prize_menu()
                elif choice == "5":
                    self._start_lottery()
                elif choice == "6":
                    self._show_winners()
                elif choice == "7":
                    self._export_results()
                elif choice == "0":
                    print("Goodbye!")
                    return
                else:
                    print("Invalid option, please try again.")
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                return

    def _print_menu(self) -> None:
        print("\n----------------- Main Menu -----------------")
        print("1. Load built-in default team building list")
        print("2. Upload custom txt list (Name,Department Group)")
        print("3. View department groups")
        print("4. Prize configuration")
        print("5. Start lottery")
        print("6. View winners summary")
        print("7. Export winners to file")
        print("0. Exit")

    # ------------------------------------------------------------ list menu
    def _ensure_list_changeable(self) -> bool:
        if self.lottery is not None:
            print("The lottery has already started; the list can no longer be changed.")
            return False
        return True

    def _load_default_list(self) -> None:
        if not self._ensure_list_changeable():
            return
        users, errors = self.list_manager.load_default_list()
        for error in errors:
            print(error)
        valid, duplicates = self.list_manager.validate_users(users)
        for dup in duplicates:
            print(f"Duplicate name ignored: {dup.name} ({dup.department})")
        self._set_users(valid)

    def _upload_custom_list(self) -> None:
        if not self._ensure_list_changeable():
            return
        path = input("Enter the path of the txt file: ").strip().strip('"')
        users, errors = self.list_manager.load_custom_list(path)
        for error in errors:
            print(error)
        valid, duplicates = self.list_manager.validate_users(users)
        for dup in duplicates:
            print(f"Duplicate name detected: {dup.name} ({dup.department})")

        if errors or duplicates:
            print("\nInvalid or duplicate data found. Choose an action:")
            print("  1. Import valid entries (drop invalid and duplicate entries)")
            print("  2. Manually remove names, then import")
            print("  3. Terminate upload")
            choice = input("Select: ").strip()
            if choice == "2":
                raw = input("Enter names to remove, separated by commas: ")
                remove = {n.strip().casefold() for n in raw.split(",") if n.strip()}
                valid = [u for u in valid if u.name.strip().casefold() not in remove]
            elif choice != "1":
                print("Upload terminated.")
                return

        if not valid:
            print("No valid entries to import.")
            return
        self._set_users(valid)

    def _set_users(self, users: list[User]) -> None:
        self.users = users
        self.users_loaded = True
        print(f"Loaded {len(users)} participant(s).")
        self._show_groups()

    def _show_groups(self) -> None:
        if not self.users_loaded or not self.users:
            print("No list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for dept, count in info.items():
            print(f"  - {dept}: {count} person(s)")
        print(f"Total: {len(self.users)} person(s)")

    # ---------------------------------------------------------- prize menu
    def _prize_menu(self) -> None:
        while True:
            print("\n--------------- Prize Configuration ---------------")
            print("1. View prizes")
            print("2. Add custom prize")
            print("3. Load preset prize library")
            print("4. Set avoidance groups / lottery person for a prize")
            print("5. Reorder prizes")
            print("0. Back")
            choice = input("Select: ").strip()
            if choice == "1":
                self._show_prizes()
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                for error in self.prize_manager.load_default_prizes():
                    print(error)
                print("Preset prizes loaded.")
                self._show_prizes()
            elif choice == "4":
                self._configure_rules()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize list (lottery order):")
        for idx, prize in enumerate(prizes, 1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "not specified"
            print(f"  {idx}. {prize.name} | qty: {prize.quantity} | "
                  f"lottery person: {drawer} | avoid groups: {avoid}")

    def _available_groups(self) -> list[str]:
        if not self.users:
            return []
        return list(self.list_manager.get_group_info(self.users).keys())

    def _choose_drawer(self, current: str | None = None) -> str | None:
        print("Lottery person options:")
        print("  0. None")
        for idx, drawer in enumerate(DRAWERS, 1):
            print(f"  {idx}. {drawer}")
        raw = input("Select lottery person (blank = keep current): ").strip()
        if raw == "":
            return current
        if raw == "0":
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(DRAWERS):
            return DRAWERS[int(raw) - 1]
        raise ValueError("Invalid lottery person selection.")

    def _add_custom_prize(self) -> None:
        name = input("Prize name: ").strip()
        raw_qty = input("Prize quantity: ").strip()
        try:
            quantity = int(raw_qty)
        except ValueError:
            print("Quantity must be an integer.")
            return
        groups_hint = self._available_groups()
        if groups_hint:
            print("Available groups: " + ", ".join(groups_hint))
        raw_groups = input("Avoidance groups (comma-separated, blank for none): ")
        groups = [g.strip() for g in raw_groups.split(",") if g.strip()]
        try:
            drawer = self._choose_drawer(None)
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize added: {prize.name}")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _configure_rules(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = input("Enter prize number to configure: ").strip()
        if not raw.isdigit() or not (1 <= int(raw) <= len(prizes)):
            print("Invalid prize number.")
            return
        prize = prizes[int(raw) - 1]
        current = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
        print(f"Current avoidance groups: {current}")
        groups_hint = self._available_groups()
        if groups_hint:
            print("Available groups: " + ", ".join(groups_hint))
        raw_groups = input("New avoidance groups (comma-separated, blank = keep, 'none' = clear): ").strip()
        if raw_groups == "":
            groups = list(prize.avoid_groups)
        elif raw_groups.lower() == "none":
            groups = []
        else:
            groups = [g.strip() for g in raw_groups.split(",") if g.strip()]
        try:
            drawer = self._choose_drawer(prize.associated_drawer)
            self.prize_manager.update_rules(prize.name, groups, drawer)
            print("Prize rules updated.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = input("Enter new order as serial numbers separated by spaces (e.g. 2 1 3), blank to cancel: ").strip()
        if not raw:
            return
        try:
            order = [int(x) for x in raw.replace(",", " ").split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._show_prizes()
        else:
            print("Invalid order: it must contain every serial number exactly once.")

    # ------------------------------------------------------------- lottery
    def _describe_rules(self, prize: Prize) -> list[str]:
        assert self.lottery is not None
        lines: list[str] = []
        drawer = prize.associated_drawer
        lines.append(f"Lottery person: {drawer or 'not specified'}")
        lines.append("Previous winners are always excluded")
        if names_equal(drawer, LI_BIN):
            lines.append("Li Bin rule: avoidance groups are NOT applied")
        else:
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            lines.append(f"Avoidance groups: {avoid}")
        if names_equal(drawer, MA_JIAQI) and self.lottery.is_cheng_ru_fallback_active():
            lines.append(f"Fallback active: only {CHENG_RU_GROUP} members are eligible")
        lines.append(f"Eligible candidates now: {self.lottery.eligible_count(prize)}")
        return lines

    def _start_lottery(self) -> None:
        if not self.users_loaded or not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        pending = [p for p in prizes if p.name not in self.drawn_prizes]
        if not pending:
            print("All configured prizes have already been drawn.")
            return
        if self.lottery is None:
            self.lottery = LotteryManager(self.users)

        total = len(pending)
        for round_no, prize in enumerate(pending, 1):
            self._run_round(prize, round_no, total)
            self.drawn_prizes.add(prize.name)
            self.lottery.finish_round(prize)
            round_winners = self.lottery.result_manager.get_winners_by_prize([prize]).get(prize.name, [])
            print(f"\n--- Results for {prize.name} ---")
            if not round_winners:
                print("  (no winners)")
            for winner in round_winners:
                print(f"  {winner.sequence}. {winner.user.name} ({winner.user.department})")
        print("\nLottery finished.")

    def _run_round(self, prize: Prize, round_no: int, total: int) -> None:
        assert self.lottery is not None
        print(f"\n=== Round {round_no}/{total}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print("Rules:")
        for line in self._describe_rules(prize):
            print(f"  - {line}")
        print("Commands: [Enter] draw next | pause | terminate")

        drawn = 0
        paused = False
        while drawn < prize.quantity:
            if paused:
                cmd = input("[paused] type 'continue' or 'terminate': ").strip().lower()
            else:
                cmd = input(
                    f"[{ordinal(drawn + 1)} winner] Press Enter to draw, or type pause/terminate: "
                ).strip().lower()

            if cmd == "terminate":
                print(f"Round '{prize.name}' terminated and skipped.")
                break
            if paused:
                if cmd == "continue":
                    paused = False
                    print("Lottery resumed.")
                else:
                    print("Lottery is paused. Type 'continue' to resume or 'terminate' to skip.")
                continue
            if cmd == "pause":
                paused = True
                print("Lottery paused.")
                continue
            if cmd == "continue":
                print("Lottery is not paused.")
                continue
            if cmd != "":
                print("Unknown command.")
                continue

            user = self.lottery.draw_one(prize)
            if user is None:
                print("No eligible candidates remain for this prize; round ends.")
                break
            drawn += 1
            print(f"Currently drawing the {ordinal(drawn)} winner...")
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

    # ------------------------------------------------------------- results
    def _show_winners(self) -> None:
        if self.lottery is None:
            print("No winners yet.")
            return
        prizes = self.prize_manager.get_prizes()
        winners = self.lottery.result_manager.get_sorted_winners(prizes)
        if not winners:
            print("No winners yet.")
            return
        print("\n========== Winners Summary ==========")
        for winner in winners:
            print(f"{winner.user.name} | {winner.user.department} | "
                  f"{winner.prize_name} | {winner.timestamp}")

    def _export_results(self) -> None:
        result_manager = self.lottery.result_manager if self.lottery else ResultManager()
        prizes = self.prize_manager.get_prizes()
        _, message = result_manager.export_to_csv(prizes)
        print(message)
