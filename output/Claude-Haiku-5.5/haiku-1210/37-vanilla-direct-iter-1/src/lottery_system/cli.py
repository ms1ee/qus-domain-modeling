"""Command-line interaction for the lottery process, list and prize management."""

from typing import Callable, List, Optional

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager, describe_rule
from lottery_system.services.prize_manager import PrizeManager

MAIN_MENU = """
========= Team Building Smart Lottery =========
1. Load participant list
2. View department groups
3. Prize configuration
4. Start lottery
5. View winner list
6. Export winner list (txt/CSV)
0. Exit
==============================================="""

PRIZE_MENU = """
--- Prize Configuration ---
1. Load default prize library
2. Add custom prize
3. View prizes
4. Adjust lottery order
0. Back"""

DRAW_HELP = "[Enter] draw next winner | 'pause' interrupt | 'terminate' end this round"


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemCLI:
    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[[str], None] = print,
    ) -> None:
        self._input = input_func
        self._print = output_func
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: List[User] = []
        self.lottery: Optional[LotteryManager] = None
        self.lottery_done = False

    # ------------------------------------------------------------------ helpers
    def _ask(self, prompt: str) -> str:
        return self._input(prompt).strip()

    def _say(self, text: str = "") -> None:
        self._print(text)

    # --------------------------------------------------------------- main loop
    def run(self) -> None:
        self._say("Welcome to the Company Team Building Smart Lottery System")
        handlers = {
            "1": self.load_list_menu,
            "2": self.show_groups,
            "3": self.prize_menu,
            "4": self.start_lottery,
            "5": self.show_results,
            "6": self.export_results,
        }
        try:
            while True:
                self._say(MAIN_MENU)
                choice = self._ask("Select an option: ")
                if choice == "0":
                    self._say("Goodbye!")
                    return
                handler = handlers.get(choice)
                if handler is None:
                    self._say("Invalid option, please try again.")
                else:
                    handler()
        except (EOFError, KeyboardInterrupt):
            self._say("\nExiting the lottery system.")

    # ------------------------------------------------------------ list loading
    def load_list_menu(self) -> None:
        self._say("\n1. Load built-in default list\n2. Upload custom txt list\n0. Back")
        choice = self._ask("Select: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter txt file path (lines: Name,Department Group): ").strip('"')
            users, errors = self.list_manager.load_custom_list(path)
        elif choice == "0":
            return
        else:
            self._say("Invalid option.")
            return

        final_users = self._resolve_list_issues(users, errors)
        if final_users is None:
            return
        if not final_users:
            self._say("No valid participants loaded.")
            return

        self.users = final_users
        self.lottery = None
        self.lottery_done = False
        self._say(f"Loaded {len(final_users)} participants.")
        self.show_groups()

    def _resolve_list_issues(self, candidates: List[User], errors: List[str]) -> Optional[List[User]]:
        """Verify the list; let the operator remove issues or terminate the upload."""
        current = list(candidates)
        pending_errors = list(errors)
        while True:
            valid, duplicates = self.list_manager.validate_users(current)
            if not pending_errors and not duplicates:
                return valid

            self._say("List verification found issues:")
            for error in pending_errors:
                self._say(f"  - {error}")
            for dup in duplicates:
                self._say(f"  - Duplicate name: {dup.name} ({dup.department})")
            self._say(
                "Options: [r] remove invalid/duplicate data and continue  "
                "[m] manually remove entries  [t] terminate upload"
            )
            choice = self._ask("Select: ").lower()
            if choice == "r":
                return valid
            if choice == "t":
                self._say("Upload terminated.")
                return None
            if choice == "m":
                for index, user in enumerate(current, start=1):
                    tag = " (duplicate)" if user in duplicates else ""
                    self._say(f"  {index}. {user.name} - {user.department}{tag}")
                raw = self._ask("Enter numbers to remove (comma separated), blank to cancel: ")
                if not raw:
                    continue
                remove: set = set()
                for token in raw.replace(" ", "").split(","):
                    if token.isdigit() and 1 <= int(token) <= len(current):
                        remove.add(int(token))
                    elif token:
                        self._say(f"Ignored invalid entry: '{token}'")
                current = [u for i, u in enumerate(current, start=1) if i not in remove]
            else:
                self._say("Invalid option.")

    def show_groups(self) -> None:
        if not self.users:
            self._say("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._say("Current department groups:")
        for department, count in info.items():
            self._say(f"  {department}: {count} people")
        self._say(f"Total: {len(self.users)} people")

    # ----------------------------------------------------------- prize config
    def prize_menu(self) -> None:
        while True:
            self._say(PRIZE_MENU)
            choice = self._ask("Select: ")
            if choice == "0":
                return
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        self._say(error)
                else:
                    self._say("Default prize library loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._show_prizes()
            elif choice == "4":
                self._adjust_order()
            else:
                self._say("Invalid option.")

    def _select_avoid_groups(self) -> List[str]:
        if not self.users:
            self._say("No participant list loaded; avoidance groups cannot be selected.")
            return []
        groups = list(self.list_manager.get_group_info(self.users).keys())
        for index, group in enumerate(groups, start=1):
            self._say(f"  {index}. {group}")
        raw = self._ask("Select avoidance group numbers (comma separated, blank for none): ")
        selected: List[str] = []
        for token in raw.replace(" ", "").split(","):
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(groups):
                group = groups[int(token) - 1]
                if group not in selected:
                    selected.append(group)
            else:
                self._say(f"Ignored invalid group selection: '{token}'")
        return selected

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        raw_quantity = self._ask("Quantity: ")
        try:
            quantity = int(raw_quantity)
        except ValueError:
            self._say("Quantity must be an integer.")
            return
        avoid_groups = self._select_avoid_groups()
        drawer = self._ask("Associated lottery person (blank for none): ") or None
        try:
            prize = self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
        except ValueError as exc:
            self._say(f"Failed to add prize: {exc}")
            return
        self._say(f"Prize added: {prize.name} (quantity {prize.quantity}).")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes configured.")
            return
        self._say("Current lottery order:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) or "None"
            drawer = prize.associated_drawer or "None"
            self._say(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {avoid}"
            )

    def _adjust_order(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes configured.")
            return
        self._show_prizes()
        raw = self._ask("Enter new order as serial numbers, e.g. '2 1 3' (blank to cancel): ")
        if not raw:
            return
        tokens = raw.replace(",", " ").split()
        try:
            order = [int(token) for token in tokens]
        except ValueError:
            self._say("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._say("Lottery order updated.")
            self._show_prizes()
        else:
            self._say("Invalid order: each serial number must appear exactly once.")

    # ---------------------------------------------------------------- lottery
    def start_lottery(self) -> None:
        if not self.users:
            self._say("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("Please configure prizes first.")
            return
        if self.lottery_done:
            self._say("The lottery has already been completed for this list. "
                      "Reload the list to start a new lottery.")
            return

        lottery = LotteryManager(self.users)
        self.lottery = lottery
        self._say("\nThe lottery begins!")
        self._say("Commands while drawing: " + DRAW_HELP)

        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, prize, lottery)

        self.lottery_done = True
        self._say("\nAll lottery rounds are completed.")
        self._print_results(prizes)

    def _run_round(self, round_no: int, prize, lottery: LotteryManager) -> None:
        drawer = prize.associated_drawer or "N/A"
        self._say("\n" + "=" * 60)
        self._say(f"Round {round_no}: {prize.name} | Quantity: {prize.quantity} | Lottery person: {drawer}")
        self._say(f"Rule: {describe_rule(prize)}")
        self._say("=" * 60)

        lottery.begin_round(prize)
        round_winners: List[User] = []

        while len(round_winners) < prize.quantity:
            if lottery.eligible_count(prize) == 0:
                self._say("No eligible candidates remain for this prize. Round ends early.")
                break

            command = self._ask(f"[{len(round_winners)}/{prize.quantity} drawn] {DRAW_HELP}: ").lower()
            if command == "terminate":
                self._say("Round terminated by operator.")
                break
            if command == "pause":
                if not self._handle_pause():
                    break
                continue
            if command != "":
                self._say("Unknown command.")
                continue

            position = len(round_winners) + 1
            self._say(f"Currently drawing the {ordinal(position)} winner...")
            user = lottery.draw_one(prize)
            if user is None:
                self._say("No eligible candidates remain for this prize. Round ends early.")
                break
            round_winners.append(user)
            self._say(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        lottery.end_round(prize)

        self._say(f"\nRound {round_no} results ({len(round_winners)}/{prize.quantity}):")
        if not round_winners:
            self._say("  (no winners in this round)")
        for position, user in enumerate(round_winners, start=1):
            self._say(f"  {position}. {user.name} ({user.department})")

    def _handle_pause(self) -> bool:
        """Pause drawing. Returns True to resume, False to terminate the round."""
        self._say("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = self._ask("> ").lower()
            if command == "continue":
                self._say("Lottery resumed.")
                return True
            if command == "terminate":
                self._say("Round terminated by operator.")
                return False
            self._say("Please type 'continue' or 'terminate'.")

    def _print_results(self, prizes) -> None:
        if self.lottery is None:
            self._say("No lottery results yet.")
            return
        grouped = self.lottery.result_manager.get_winners_by_prize(prizes)
        self._say("\n========== Winner List (by prize level) ==========")
        for prize_name, winners in grouped.items():
            self._say(f"\n{prize_name}")
            if not winners:
                self._say("  (no winners)")
            for winner in winners:
                self._say(
                    f"  {winner.order}. {winner.user.name} ({winner.user.department}) "
                    f"- {prize_name} [{winner.won_at}]"
                )

    def show_results(self) -> None:
        if self.lottery is None or not self.lottery.result_manager.get_all_winners():
            self._say("No lottery results yet.")
            return
        self._print_results(self.prize_manager.get_prizes())

    def export_results(self) -> None:
        if self.lottery is None:
            self._say("No lottery has been run yet; nothing to export.")
            return
        _, message = self.lottery.result_manager.export_to_csv(self.prize_manager.get_prizes())
        self._say(message)


def main() -> None:
    LotterySystemCLI().run()
