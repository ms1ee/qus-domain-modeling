"""Command-line interface for the lottery process."""

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager, _same_person
from lottery_system.services.prize_manager import PrizeManager

MENU_TEXT = """
==== Main Menu ====
1. Load built-in default participant list
2. Upload custom txt participant list
3. View department groups and member counts
4. Prize configuration
5. Start lottery
6. View results
7. Export results to txt/CSV file
0. Exit
"""


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    def _ask(self, prompt: str) -> str:
        return self._input(prompt).strip()

    # ----- main loop ---------------------------------------------------
    def run(self) -> int:
        self._print("=== Company Team Building Smart Lottery System ===")
        try:
            while True:
                self._print(MENU_TEXT)
                choice = self._ask("Select an option: ")
                if choice == "1":
                    self.load_default_list()
                elif choice == "2":
                    self.upload_custom_list()
                elif choice == "3":
                    self.show_groups()
                elif choice == "4":
                    self.prize_menu()
                elif choice == "5":
                    self.start_lottery()
                elif choice == "6":
                    self.show_results()
                elif choice == "7":
                    self.export_results()
                elif choice == "0":
                    self._print("Goodbye!")
                    break
                else:
                    self._print("Invalid option, please try again.")
        except (EOFError, KeyboardInterrupt):
            self._print("\nExiting.")
        return 0

    # ----- list management ---------------------------------------------
    def load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        if self._finalize_list(users, errors):
            self._print(f"Built-in list loaded: {len(self.users)} participants.")

    def upload_custom_list(self) -> None:
        path = self._ask("Enter the path of the txt file: ")
        if not path:
            self._print("No path entered; upload cancelled.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        if self._finalize_list(users, errors):
            self._print(f"Custom list loaded: {len(self.users)} participants.")

    def _finalize_list(self, users, errors) -> bool:
        if errors:
            self._print("Format errors detected (these lines were skipped):")
            for error in errors:
                self._print(f"  {error}")
        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            self._print("Duplicate names detected (later occurrences):")
            for dup in duplicates:
                self._print(f"  {dup.name} ({dup.department})")
        if not errors and not duplicates:
            self.users = valid
            return True

        while True:
            choice = self._ask(
                "Choose: [remove] drop invalid/duplicate entries and continue | "
                "[manual] remove names you specify | [terminate] cancel upload: "
            ).lower()
            if choice == "remove":
                candidates = valid
                break
            if choice == "manual":
                raw = self._ask("Enter names to remove (comma separated): ")
                removed = {part.strip().lower() for part in raw.split(",") if part.strip()}
                candidates = [user for user in valid if user.name.strip().lower() not in removed]
                break
            if choice == "terminate":
                self._print("Upload terminated; participant list unchanged.")
                return False
            self._print("Invalid choice, please try again.")

        if not candidates:
            self._print("No valid participants remain; upload cancelled.")
            return False
        self.users = candidates
        return True

    def show_groups(self) -> None:
        if not self.users:
            self._print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._print("Department groups:")
        for index, (dept, count) in enumerate(info.items(), start=1):
            self._print(f"  {index}. {dept}: {count} people")

    # ----- prize configuration -----------------------------------------
    def prize_menu(self) -> None:
        while True:
            self._show_prizes()
            self._print(
                "Prize options: 1. Load preset prizes  2. Add custom prize  "
                "3. Reorder prizes  0. Back"
            )
            choice = self._ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    self._print(f"  {error}")
                if not errors:
                    self._print("Preset prizes loaded.")
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.reorder_prizes()
            elif choice == "0":
                return
            else:
                self._print("Invalid option, please try again.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured yet.")
            return
        self._print("Current lottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) or "None"
            self._print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {prize.associated_drawer or '-'} | Avoid groups: {avoid}"
            )

    def _select_groups(self) -> list[str]:
        if not self.users:
            self._print("No participant list loaded; no avoidance groups can be selected.")
            return []
        groups = list(self.list_manager.get_group_info(self.users).keys())
        for index, group in enumerate(groups, start=1):
            self._print(f"  {index}. {group}")
        raw = self._ask("Enter avoidance group numbers (comma separated, blank for none): ")
        selected: list[str] = []
        for token in raw.replace(",", " ").split():
            if token.isdigit() and 1 <= int(token) <= len(groups):
                group = groups[int(token) - 1]
                if group not in selected:
                    selected.append(group)
            else:
                self._print(f"  Ignored invalid group number: {token}")
        return selected

    def add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            self._print("Prize name is required; cancelled.")
            return
        quantity_text = self._ask("Quantity: ")
        if not quantity_text.isdigit() or int(quantity_text) < 1:
            self._print("Quantity must be a positive integer; cancelled.")
            return
        drawer = self._ask("Associated lottery person (blank for none): ") or None
        if drawer and self.users and not any(_same_person(drawer, u.name) for u in self.users):
            self._print("Warning: this person is not in the loaded participant list.")
        groups = self._select_groups()
        try:
            prize = self.prize_manager.add_prize(name, int(quantity_text), groups, drawer)
            self._print(f"Prize added: {prize.name} (quantity {prize.quantity}).")
        except ValueError as exc:
            self._print(f"Error: {exc}")

    def reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            self._print("At least two prizes are needed to reorder.")
            return
        raw = self._ask("Enter the new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            self._print("Invalid input; order not changed.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._print("Prize sequence updated.")
            self._show_prizes()
        else:
            self._print("Invalid order; please include every serial number exactly once.")

    # ----- lottery process ---------------------------------------------
    def start_lottery(self) -> None:
        if not self.users:
            self._print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("Please configure prizes first.")
            return
        self.lottery = LotteryManager(self.users)
        self._print("Lottery started!")
        self._print("Commands during a draw: Enter = draw next | pause | terminate")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, len(prizes), prize)
        self._print("\nAll rounds completed.")
        self.show_results()
        if self.lottery.result_manager.all_winners():
            if self._ask("Export results now? [y/N]: ").lower() in ("y", "yes"):
                self.export_results()

    def _run_round(self, index: int, total: int, prize) -> None:
        lottery = self.lottery
        self._print("\n" + "=" * 60)
        self._print(f"Round {index}/{total}: {prize.name}")
        self._print(f"Quantity: {prize.quantity}")
        self._print(f"Lottery person: {prize.associated_drawer or 'Not specified'}")
        self._print(f"Rule: {lottery.describe_rule(prize)}")
        self._print("=" * 60)

        lottery.start_round(prize)
        paused = False
        terminated = False
        while len(lottery.current_round_winners) < prize.quantity:
            drawn = len(lottery.current_round_winners)
            if paused:
                cmd = self._ask("[PAUSED] Type 'continue' to resume or 'terminate' to end this round: ").lower()
                if cmd == "continue":
                    paused = False
                    self._print("Lottery resumed.")
                elif cmd == "terminate":
                    terminated = True
                    break
                else:
                    self._print("Unknown command. The lottery is paused.")
                continue

            cmd = self._ask(
                f"Currently drawing the {_ordinal(drawn + 1)} winner. "
                "Press Enter to draw, or type 'pause' / 'terminate': "
            ).lower()
            if cmd == "":
                user = lottery.draw_one(prize)
                if user is None:
                    self._print("No eligible participants remain for this prize.")
                    break
                self._print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")
            elif cmd == "pause":
                paused = True
                self._print("Lottery paused.")
            elif cmd == "terminate":
                terminated = True
                break
            else:
                self._print("Unknown command.")

        lottery.finish_round(prize)
        if terminated:
            self._print("Round terminated manually; remaining winners skipped.")
        self._print(f"Round results for {prize.name}:")
        if not lottery.current_round_winners:
            self._print("  (no winners)")
        for position, winner in enumerate(lottery.current_round_winners, start=1):
            self._print(f"  {position}. {winner.user.name} ({winner.user.department})")

    def show_results(self) -> None:
        if self.lottery is None:
            self._print("No lottery has been run yet.")
            return
        prizes = sorted(self.prize_manager.get_prizes(), key=lambda prize: prize.level)
        grouped = self.lottery.result_manager.get_winners_by_prize(prizes)
        self._print("\n========== Winner List ==========")
        for prize in prizes:
            self._print(f"{prize.name}:")
            winners = grouped.get(prize.name, [])
            if not winners:
                self._print("  (no winners)")
            for position, winner in enumerate(winners, start=1):
                self._print(
                    f"  {position}. {winner.user.name} | {winner.user.department} | {prize.name}"
                )

    def export_results(self) -> None:
        if self.lottery is None:
            self._print("No lottery has been run yet.")
            return
        prizes = self.prize_manager.get_prizes()
        _, message = self.lottery.result_manager.export_to_csv(prizes)
        self._print(message)


def main() -> int:
    return LotteryCLI().run()
