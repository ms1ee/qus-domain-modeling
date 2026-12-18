"""Command-line interaction for the team building lottery system."""

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import (
    CHENG_RU_GROUP,
    LI_BIN,
    MA_JIAQI,
    LotteryManager,
)
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotterySystemCLI:
    """Interactive menu-driven front end."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt)

    @staticmethod
    def _print_main_menu() -> None:
        print("\n==== Team Building Smart Lottery System ====")
        print("1. Load participant list")
        print("2. View department groups")
        print("3. Configure prizes")
        print("4. Start lottery")
        print("5. View results / export")
        print("0. Exit")

    # --------------------------------------------------------------- main loop
    def run(self) -> int:
        try:
            while True:
                self._print_main_menu()
                choice = self._ask("Select an option: ").strip()
                if choice == "1":
                    self._menu_load_list()
                elif choice == "2":
                    self._menu_groups()
                elif choice == "3":
                    self._menu_prizes()
                elif choice == "4":
                    self._menu_start_lottery()
                elif choice == "5":
                    self._menu_results()
                elif choice == "0":
                    print("Goodbye!")
                    return 0
                else:
                    print("Invalid option, please try again.")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            return 0

    # ------------------------------------------------------ 1. list management
    def _menu_load_list(self) -> None:
        print("\n-- Load participant list --")
        print("1. Built-in default team building list")
        print("2. Custom txt file (format per line: Name,Department Group)")
        print("0. Back")
        choice = self._ask("Select: ").strip()
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
            valid, _ = self.list_manager.validate_users(users)
            self._show_errors(errors)
            self.users = valid
            print(f"Loaded {len(self.users)} participants from the default list.")
        elif choice == "2":
            path = self._ask("Enter the txt file path (or 'terminate' to cancel): ").strip()
            if path.lower() == "terminate":
                print("Upload cancelled.")
                return
            users, errors = self.list_manager.load_custom_list(path)
            valid, duplicates = self.list_manager.validate_users(users)
            self._show_errors(errors)
            if duplicates:
                print(f"Duplicate names found ({len(duplicates)}):")
                for user in duplicates:
                    print(f"  {user.name} ({user.department})")
            if errors or duplicates:
                action = self._ask(
                    "Type 'remove' to delete invalid/duplicate entries and continue, "
                    "or 'terminate' to cancel the upload: "
                ).strip().lower()
                if action != "remove":
                    print("Upload cancelled.")
                    return
            if not valid:
                print("No valid participants found. Upload cancelled.")
                return
            self.users = valid
            print(f"Loaded {len(self.users)} participants from '{path}'.")
        elif choice == "0":
            return
        else:
            print("Invalid option.")

    @staticmethod
    def _show_errors(errors: list[str]) -> None:
        if errors:
            print(f"Found {len(errors)} invalid entries:")
            for message in errors:
                print(f"  {message}")

    # ---------------------------------------------------------- 2. groups
    def _menu_groups(self) -> None:
        if not self.users:
            print("No participant list loaded yet.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\n-- Department groups --")
        for dept, count in info.items():
            print(f"  {dept}: {count} people")
        print(f"Total: {len(self.users)} people in {len(info)} groups")

    # ------------------------------------------------------ 3. prize config
    def _menu_prizes(self) -> None:
        print("\n-- Prize configuration --")
        print("1. Load preset prize library")
        print("2. Add custom prize")
        print("3. View prizes")
        print("4. Reorder lottery sequence")
        print("0. Back")
        choice = self._ask("Select: ").strip()
        if choice == "1":
            for error in self.prize_manager.load_default_prizes():
                print(error)
            print("Preset prizes loaded.")
        elif choice == "2":
            self._add_custom_prize()
        elif choice == "3":
            self._show_prizes()
        elif choice == "4":
            self._reorder_prizes()
        elif choice == "0":
            return
        else:
            print("Invalid option.")

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ").strip()
        qty_text = self._ask("Quantity: ").strip()
        try:
            quantity = int(qty_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        groups_text = self._ask("Avoidance groups (comma separated, empty for none): ").strip()
        avoid_groups = [g.strip() for g in groups_text.split(",") if g.strip()]
        drawer = self._ask("Associated lottery person (empty for none): ").strip()
        try:
            self.prize_manager.add_prize(
                name=name,
                quantity=quantity,
                avoid_groups=avoid_groups,
                associated_drawer=drawer or None,
            )
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize '{name}' added.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nCurrent lottery sequence:")
        for idx, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) or "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"  {idx}. {prize.name} | Quantity: {prize.quantity} | "
                f"Avoid groups: {groups} | Drawer: {drawer}"
            )

    def _reorder_prizes(self) -> None:
        self._show_prizes()
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            return
        text = self._ask("Enter new order as serial numbers separated by spaces: ").strip()
        try:
            order = [int(x) for x in text.replace(",", " ").split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
            self._show_prizes()
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # ---------------------------------------------------------- 4. lottery
    def _menu_start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.lottery is not None:
            print("The lottery has already been run in this session.")
            return
        self.lottery = LotteryManager(self.users)
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            self._run_round(prize, index, total)
            print(f"Round {index}/{total} finished.")
        print("\nAll lottery rounds completed.")
        self._print_results()

    @staticmethod
    def _describe_rules(prize: Prize) -> str:
        rules = ["previous winners excluded"]
        drawer = (prize.associated_drawer or "").strip()
        if drawer.casefold() == LI_BIN.casefold():
            rules.append("special rule for Li Bin: avoidance groups not applied")
        else:
            if prize.avoid_groups:
                rules.append("avoidance groups drawn last: " + ", ".join(prize.avoid_groups))
            if drawer.casefold() == MA_JIAQI.casefold():
                rules.append(f"{CHENG_RU_GROUP} protection may apply")
        if drawer:
            rules.insert(0, f"drawer: {drawer}")
        return "; ".join(rules)

    def _run_round(self, prize: Prize, index: int, total: int) -> None:
        print(f"\n##### Round {index}/{total}: {prize.name}")
        print(f"Quantity: {prize.quantity} | Rules: {self._describe_rules(prize)}")
        print("Commands: Enter = draw next, 'pause' = pause, 'terminate' = end this round")
        round_winners: list[User] = []
        drawn = 0
        while drawn < prize.quantity:
            cmd = self._ask(
                f"[{drawn}/{prize.quantity} drawn] Command: "
            ).strip().lower()
            if cmd == "terminate":
                print("Round terminated, remaining draws skipped.")
                break
            if cmd == "pause":
                print("Lottery paused.")
                if not self._wait_while_paused():
                    print("Round terminated, remaining draws skipped.")
                    break
            elif cmd not in ("", "draw"):
                print("Unknown command. Use Enter, 'pause' or 'terminate'.")
                continue

            print(f"Currently drawing the {_ordinal(drawn + 1)} winner...")
            user = self.lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            self.result_manager.add_winner(user, prize)
            round_winners.append(user)
            drawn += 1
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        print(f"\nResults of {prize.name}:")
        if not round_winners:
            print("  (no winners in this round)")
        for order, user in enumerate(round_winners, start=1):
            print(f"  {order}. {user.name} ({user.department})")

    def _wait_while_paused(self) -> bool:
        """Block until 'continue' (returns True) or 'terminate' (returns False)."""
        while True:
            cmd = self._ask("Paused. Type 'continue' to resume or 'terminate' to end the round: ")
            cmd = cmd.strip().lower()
            if cmd == "continue":
                print("Lottery resumed.")
                return True
            if cmd == "terminate":
                return False
            print("Unknown command. Type 'continue' or 'terminate'.")

    # --------------------------------------------------- 5. results / export
    def _print_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            print("No winners yet.")
            return
        print("\n==== Winner list (by prize level) ====")
        for prize_name, winners in grouped.items():
            print(f"\n{prize_name}:")
            if not winners:
                print("  (no winners)")
            for w in winners:
                print(
                    f"  {w.user.name} ({w.user.department}) "
                    f"at {w.winning_time:%Y-%m-%d %H:%M:%S}"
                )

    def _menu_results(self) -> None:
        print("\n-- Results --")
        print("1. Show winner list")
        print("2. Export winner list to txt (CSV format)")
        print("0. Back")
        choice = self._ask("Select: ").strip()
        if choice == "1":
            self._print_results()
        elif choice == "2":
            prizes = self.prize_manager.get_prizes()
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)
        elif choice == "0":
            return
        else:
            print("Invalid option.")


def main() -> int:
    """Program entry point."""
    return LotterySystemCLI().run()
