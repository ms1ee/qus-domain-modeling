"""Command-line interface for the team building lottery system."""

from lottery_system.models import LI_BIN, MA_JIAQI, Prize, User, same_name
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


class ExitRequested(Exception):
    """Raised when the user chooses to exit or the input stream ends."""


def _ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        raise ExitRequested()


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _parse_numbers(raw: str) -> list[int] | None:
    tokens = raw.replace(",", " ").split()
    if not tokens:
        return None
    try:
        return [int(t) for t in tokens]
    except ValueError:
        return None


class LotterySystemCLI:
    """Interactive controller for the whole lottery process."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []

    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 60)
        try:
            self._list_menu()
            self._main_menu()
        except ExitRequested:
            print("Goodbye!")

    # ----- List management -------------------------------------------------

    def _list_menu(self) -> None:
        while True:
            print("\n--- List Management ---")
            print("1. Load built-in default team building list")
            print("2. Upload custom txt list (format: Name,Department Group)")
            print("0. Exit")
            choice = _ask("Select an option: ")
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = _ask("Enter the txt file path: ").strip('"').strip("'")
                users, errors = self.list_manager.load_custom_list(path)
            elif choice == "0":
                raise ExitRequested()
            else:
                print("Invalid option.")
                continue

            valid = self._verify_list(users, errors)
            if valid is None:
                continue
            self.users = valid
            self._show_group_info()
            return

    def _verify_list(self, users: list[User], errors: list[str]) -> list[User] | None:
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            print(f"List loaded successfully: {len(valid)} participants.")
            return valid if valid else self._no_valid_participants()

        print("\nIssues detected in the list:")
        for err in errors:
            print(f"  - {err}")
        for dup in duplicates:
            print(f"  - Duplicate Name: '{dup.name}' ({dup.department}) already appears in the list.")
        print(
            f"Summary: {len(errors)} format error(s), {len(duplicates)} duplicate(s). "
            f"Valid participants: {len(valid)}."
        )
        while True:
            choice = _ask("[R] Remove invalid data and continue / [T] Terminate upload: ").lower()
            if choice == "r":
                if not valid:
                    return self._no_valid_participants()
                print(f"Invalid data removed. {len(valid)} participants loaded.")
                return valid
            if choice == "t":
                print("Upload terminated.")
                return None
            print("Invalid choice.")

    @staticmethod
    def _no_valid_participants():
        print("No valid participants remain. Please load another list.")
        return None

    def _group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    def _show_group_info(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        print("\nValid department groups:")
        for i, (group, count) in enumerate(info.items(), start=1):
            print(f"  {i}. {group}: {count} people")
        print(f"Total: {len(self.users)} people")

    # ----- Prize configuration ---------------------------------------------

    def _main_menu(self) -> None:
        while True:
            print("\n--- Prize Configuration & Lottery ---")
            print("1. Load preset prizes")
            print("2. Add custom prize")
            print("3. Set avoidance groups for a prize")
            print("4. View prizes")
            print("5. Reorder prizes")
            print("6. View department groups")
            print("7. Start lottery")
            print("0. Exit")
            choice = _ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for err in errors:
                        print(f"Error: {err}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._set_avoid_groups()
            elif choice == "4":
                self._show_prizes()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "6":
                self._show_group_info()
            elif choice == "7":
                if not self.prize_manager.get_prizes():
                    print("No prizes configured. Please load or add prizes first.")
                    continue
                if self._start_lottery():
                    return
            elif choice == "0":
                raise ExitRequested()
            else:
                print("Invalid option.")

    def _add_custom_prize(self) -> None:
        name = _ask("Prize name: ")
        if not name:
            print("Prize name cannot be empty.")
            return
        quantity = None
        while quantity is None:
            raw = _ask("Prize quantity: ")
            if raw.isdigit() and int(raw) > 0:
                quantity = int(raw)
            else:
                print("Please enter a positive integer.")
        drawer = _ask("Associated lottery person (leave blank for none): ") or None
        groups = self._select_groups()
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _select_groups(self) -> list[str]:
        groups = self._group_names()
        if not groups:
            return []
        print("Department groups:")
        for i, group in enumerate(groups, start=1):
            print(f"  {i}. {group}")
        while True:
            raw = _ask("Enter group numbers to avoid, separated by commas (blank for none): ")
            if not raw:
                return []
            nums = _parse_numbers(raw)
            if nums and all(1 <= n <= len(groups) for n in nums):
                return [groups[n - 1] for n in dict.fromkeys(nums)]
            print("Invalid selection. Please try again.")

    def _ask_index(self, prompt: str, count: int) -> int | None:
        while True:
            raw = _ask(prompt)
            if not raw:
                return None
            if raw.isdigit() and 1 <= int(raw) <= count:
                return int(raw) - 1
            print("Invalid number.")

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        idx = self._ask_index("Select prize number (blank to cancel): ", len(prizes))
        if idx is None:
            return
        groups = self._select_groups()
        prizes[idx].avoid_groups = groups
        shown = ", ".join(groups) if groups else "None"
        print(f"Avoidance groups for '{prizes[idx].name}' set to: {shown}")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured yet.")
            return
        print("Current prize sequence:")
        for i, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "None"
            groups = ", ".join(prize.avoid_groups) or "None"
            print(
                f"  {i}. {prize.name} | Quantity: {prize.quantity} | "
                f"Drawer: {drawer} | Avoid groups: {groups}"
            )

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = _ask("Enter new order as serial numbers separated by spaces (e.g., 2 1 3): ")
        order = _parse_numbers(raw)
        if order is None or not self.prize_manager.reorder_prizes(order):
            print("Invalid order. Each serial number must appear exactly once.")
            return
        print("Prize order updated.")
        self._show_prizes()

    # ----- Lottery process -------------------------------------------------

    def _start_lottery(self) -> bool:
        if _ask("Start the lottery now? (y/n): ").lower() != "y":
            print("Lottery not started.")
            return False
        prizes = self.prize_manager.get_prizes()
        lottery = LotteryManager(self.users)
        print("\n##### LOTTERY START #####")
        for idx, prize in enumerate(prizes, start=1):
            self._run_round(idx, len(prizes), prize, lottery)
        self._show_final_results(prizes)
        self._prompt_export(prizes)
        return True

    def _run_round(self, idx: int, total: int, prize: Prize, lottery: LotteryManager) -> None:
        print(f"\n===== Round {idx}/{total}: {prize.name} =====")
        print(f"Quantity: {prize.quantity}")
        if prize.associated_drawer:
            print(f"Associated lottery person: {prize.associated_drawer}")
        print(f"Rule: {self._describe_rule(prize)}")

        round_winners: list[User] = []
        for i in range(1, prize.quantity + 1):
            if self._await_draw_command() == "terminate":
                print("Current round terminated. Skipping remaining winners.")
                break
            print(f"Currently drawing the {_ordinal(i)} winner...")
            user = lottery.draw(prize)
            if user is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            self.result_manager.add_winner(user, prize)
            round_winners.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        print(f"--- Round {idx} results (winning order) ---")
        if not round_winners:
            print("  No winners in this round.")
        for n, user in enumerate(round_winners, start=1):
            print(f"  {n}. {user.name} ({user.department})")

    def _await_draw_command(self) -> str:
        """Return 'draw' to draw the next winner or 'terminate' to end the round."""
        while True:
            cmd = _ask("Press Enter to draw the next winner (commands: pause / terminate): ").lower()
            if cmd == "":
                return "draw"
            if cmd == "terminate":
                return "terminate"
            if cmd == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    sub = _ask("> ").lower()
                    if sub == "continue":
                        print("Lottery resumed.")
                        break
                    if sub == "terminate":
                        return "terminate"
                    print("Unknown command. Type 'continue' or 'terminate'.")
                continue
            print("Unknown command. Press Enter to draw, or type pause / terminate.")

    def _describe_rule(self, prize: Prize) -> str:
        rules = ["previous winners are excluded"]
        if same_name(prize.associated_drawer, LI_BIN):
            rules.append("special rule for Li Bin: group avoidance does not apply")
        else:
            if prize.avoid_groups:
                rules.append("avoided groups: " + ", ".join(prize.avoid_groups))
            if same_name(prize.associated_drawer, MA_JIAQI):
                rules.append(
                    "Cheng Ru Group protection: if the last two Chen Qixian/Jin Duo draws "
                    "had no Cheng Ru Group winner, only Cheng Ru Group members are eligible"
                )
        return "; ".join(rules)

    def _show_final_results(self, prizes: list[Prize]) -> None:
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n##### FINAL WINNER LIST #####")
        for prize in prizes:
            print(f"[{prize.name}]")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  - {winner.user.name} ({winner.user.department})")

    def _prompt_export(self, prizes: list[Prize]) -> None:
        if _ask("Export the winner list to a txt (CSV format) file? (y/n): ").lower() != "y":
            print("Export skipped.")
            return
        _, message = self.result_manager.export_to_csv(prizes)
        print(message)


def run() -> None:
    """Entry point for the command-line application."""
    try:
        LotterySystemCLI().run()
    except KeyboardInterrupt:
        print("\nExited.")
