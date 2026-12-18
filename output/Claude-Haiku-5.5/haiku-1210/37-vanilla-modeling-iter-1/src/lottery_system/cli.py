"""Command-line interaction for the lottery system."""
from __future__ import annotations

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import (
    FALLBACK_DRAWER,
    PROTECTED_GROUP,
    SPECIAL_DRAWER_LI_BIN,
    LotteryManager,
)
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner

MENU = """
==================== MAIN MENU ====================
 1. Load default participant list
 2. Load custom participant list (txt)
 3. View department groups
 4. Load default prize library
 5. Add custom prize
 6. View prizes
 7. Adjust prize order
 8. Start lottery
 9. View winner list
10. Export results (CSV txt file)
 0. Exit
==================================================="""


def ordinal(number: int) -> str:
    """Return the English ordinal form of a positive integer (1st, 2nd, 11th...)."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemCLI:
    """Interactive console application."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery_manager: LotteryManager | None = None
        self.completed_prizes: set[str] = set()

    # ------------------------------------------------------------------ utils
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt)

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = self._ask(prompt).strip()
            try:
                value = int(raw)
            except ValueError:
                print("Please enter a whole number.")
                continue
            if value < 1:
                print("Value must be at least 1.")
                continue
            return value

    def _group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    def _set_users(self, users: list[User]) -> None:
        """Apply a new participant list and start a fresh lottery state."""
        self.users = users
        self.lottery_manager = None
        self.result_manager = ResultManager()
        self.completed_prizes = set()

    def _apply_user_list(self, users: list[User], errors: list[str]) -> bool:
        """Validate a loaded list, handle issues interactively, and apply it."""
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self._set_users(valid)
            print(f"Participant list loaded successfully: {len(valid)} participant(s).")
            return True

        print("\nValidation issues found:")
        for error in errors:
            print(f"  {error}")
        for duplicate in duplicates:
            print(
                f"  Duplicate Error: '{duplicate.name}' ({duplicate.department}) "
                "appears more than once"
            )
        print(f"Valid participants: {len(valid)}")
        choice = self._ask(
            "Enter 'r' to remove invalid/duplicate data and continue, "
            "or 't' to terminate the upload: "
        ).strip().lower()
        if choice == "r":
            self._set_users(valid)
            print(f"Invalid data removed. Participant list loaded: {len(valid)} participant(s).")
            return True
        print("Upload terminated. Participant list unchanged.")
        return False

    # ------------------------------------------------------- list operations
    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._apply_user_list(users, errors)

    def _load_custom_list(self) -> None:
        path = self._ask("Enter the path of the txt file (Name,Department Group per line): ").strip()
        users, errors = self.list_manager.load_custom_list(path)
        self._apply_user_list(users, errors)

    def _view_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for group, count in info.items():
            print(f"  {group}: {count} member(s)")
        print(f"Total: {len(self.users)} participant(s) in {len(info)} group(s).")

    # -------------------------------------------------------- prize operations
    def _load_default_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        for error in errors:
            print(f"  {error}")
        if not errors:
            print("Default prize library loaded.")

    def _add_prize(self) -> None:
        name = self._ask("Prize name: ").strip()
        if not name:
            print("Prize name cannot be empty.")
            return
        quantity = self._ask_positive_int("Quantity: ")

        groups = self._group_names()
        if groups:
            print("Available department groups: " + ", ".join(groups))
        raw_groups = self._ask("Avoidance groups (comma-separated, blank for none): ")
        avoid = [group.strip() for group in raw_groups.split(",") if group.strip()]
        if groups:
            unknown = [group for group in avoid if group not in groups]
            if unknown:
                print("Warning: unknown group(s) will not match any participant: " + ", ".join(unknown))

        drawer = self._ask("Associated lottery person (blank for none): ").strip() or None
        try:
            prize = self.prize_manager.add_prize(name, quantity, avoid, drawer)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print(
            f"Prize added: {prize.name} (quantity {prize.quantity}, "
            f"avoids {prize.avoid_groups or 'nothing'}, "
            f"drawer {prize.associated_drawer or 'none'})"
        )

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize sequence:")
        for index, prize in enumerate(prizes, start=1):
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {prize.associated_drawer or 'none'} | "
                f"avoid groups: {', '.join(prize.avoid_groups) or 'none'}"
            )

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._view_prizes()
        raw = self._ask("Enter new order as serial numbers separated by spaces (blank to cancel): ").strip()
        if not raw:
            print("Order unchanged.")
            return
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._view_prizes()
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # ------------------------------------------------------- lottery process
    def _describe_rules(self, prize) -> str:
        rules = ["previous winners are excluded"]
        if prize.associated_drawer == SPECIAL_DRAWER_LI_BIN:
            rules.append("special rule: avoidance groups are not applied")
        elif prize.avoid_groups:
            rules.append("avoids groups: " + ", ".join(prize.avoid_groups))
        if prize.associated_drawer == FALLBACK_DRAWER:
            rules.append(
                f"fallback: if Chen Qixian and Jin Duo's last two draws had no "
                f"{PROTECTED_GROUP} member, only {PROTECTED_GROUP} members are eligible"
            )
        if self.lottery_manager is not None and self.lottery_manager.is_fallback_active(prize):
            rules.append(f"fallback ACTIVE: only {PROTECTED_GROUP} members are eligible")
        return "; ".join(rules)

    def _paused_loop(self) -> bool:
        """Handle paused state. Returns True to resume, False to terminate the round."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = self._ask("(paused) > ").strip().lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            print("While paused, only 'continue' or 'terminate' is accepted.")

    def _run_round(self, prize, index: int, total: int) -> None:
        lottery = self.lottery_manager
        assert lottery is not None
        print("\n" + "=" * 60)
        print(f"Round {index}/{total}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Lottery person: {prize.associated_drawer or 'Not specified'}")
        print(f"Rule: {self._describe_rules(prize)}")
        print("=" * 60)

        round_winners: list[Winner] = []
        drawn = 0
        terminated = False
        while drawn < prize.quantity:
            command = self._ask(
                "Press Enter to draw the next winner (or type 'pause' / 'terminate'): "
            ).strip().lower()
            if command == "terminate":
                terminated = True
                break
            if command == "pause":
                if not self._paused_loop():
                    terminated = True
                    break
                continue
            if command != "":
                print("Unknown command. Press Enter, or type 'pause' or 'terminate'.")
                continue

            print(f"Currently drawing the {ordinal(drawn + 1)} winner...")
            user = lottery.draw(prize)
            if user is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            drawn += 1
            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        if terminated:
            print(f"Round terminated. {drawn} of {prize.quantity} winner(s) drawn.")
        elif drawn == prize.quantity:
            print("Round completed.")
        else:
            print(f"Round ended with {drawn} of {prize.quantity} winner(s) drawn.")

        print("Round results:")
        if round_winners:
            for winner in round_winners:
                print(f"  {winner.winning_order}. {winner.user.name} ({winner.user.department})")
        else:
            print("  (no winners in this round)")
        self.completed_prizes.add(prize.name)

    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Load the default prize library or add custom prizes first.")
            return
        if self.lottery_manager is None:
            self.lottery_manager = LotteryManager(self.users)

        pending = [(index, prize) for index, prize in enumerate(prizes, start=1)
                   if prize.name not in self.completed_prizes]
        if not pending:
            print("All lottery rounds have already been completed.")
            return

        print(f"\nStarting lottery: {len(pending)} round(s) to run.")
        for index, prize in pending:
            self._run_round(prize, index, len(prizes))

        print("\nLottery process finished.")
        self._show_winners()

    def _show_winners(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        grouped = self.result_manager.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            print("No winners yet.")
            return
        print("\n================ WINNER LIST ================")
        for prize_name, winners in grouped.items():
            print(f"[{prize_name}]")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  {winner.winning_order}. {winner.user.name} ({winner.user.department}) "
                    f"- {winner.winning_time.strftime('%Y-%m-%d %H:%M:%S')}"
                )
        print("=============================================")

    def _export_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        _, message = self.result_manager.export_to_csv(prizes)[0], self.result_manager.export_to_csv(prizes)[1]
        print(message)

    # ---------------------------------------------------------------- main loop
    def run(self) -> None:
        print("Welcome to the Company Team Building Smart Lottery System")
        handlers = {
            "1": self._load_default_list,
            "2": self._load_custom_list,
            "3": self._view_groups,
            "4": self._load_default_prizes,
            "5": self._add_prize,
            "6": self._view_prizes,
            "7": self._reorder_prizes,
            "8": self._start_lottery,
            "9": self._show_winners,
            "10": self._export_results,
        }
        while True:
            print(MENU)
            try:
                choice = self._ask("Select an option: ").strip()
                if choice == "0":
                    print("Goodbye!")
                    break
                handler = handlers.get(choice)
                if handler is None:
                    print("Invalid option. Please try again.")
                    continue
                handler()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting the lottery system.")
                break


def main() -> None:
    """Application entry point."""
    LotterySystemCLI().run()
