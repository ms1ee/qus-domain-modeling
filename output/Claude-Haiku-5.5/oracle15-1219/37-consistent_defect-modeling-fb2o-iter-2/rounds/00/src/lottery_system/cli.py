"""Command line interface controlling the lottery process."""

from __future__ import annotations

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, sort_prizes_by_level

MENU = """
==================== Team Building Smart Lottery ====================
 1. Load default participant list
 2. Upload custom participant list (txt)
 3. View department groups and member counts
 4. Load preset prize library
 5. Add custom prize
 6. Configure prize rules (avoidance groups / associated person)
 7. Reorder lottery rounds
 8. View prize list
 9. Start lottery
10. Show winner summary
11. Export winner list (txt, CSV format)
 0. Exit
=====================================================================
"""


def ordinal(number: int) -> str:
    """Return an English ordinal such as 1st, 2nd, 11th."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def parse_list(text: str) -> list[str]:
    """Split a comma-separated input into trimmed, non-empty items."""
    return [item.strip() for item in text.split(",") if item.strip()]


class LotteryApp:
    """Interactive application wiring the services together."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.participants: list[User] = []

    # ------------------------------------------------------------------ helpers
    def _ask(self, prompt: str) -> str:
        return input(prompt)

    def _report_errors(self, errors: list[str], duplicates: list[User]) -> None:
        for error in errors:
            print(f"  [Invalid] {error}")
        for dup in duplicates:
            print(f"  [Duplicate] {dup.name} ({dup.department}) appears more than once")

    # --------------------------------------------------------------- main loop
    def run(self) -> None:
        handlers = {
            "1": self._load_default_participants,
            "2": self._upload_custom_participants,
            "3": self._view_groups,
            "4": self._load_preset_prizes,
            "5": self._add_custom_prize,
            "6": self._configure_prize_rules,
            "7": self._reorder_prizes,
            "8": self._view_prizes,
            "9": self._start_lottery,
            "10": self._show_summary,
            "11": self._export_results,
        }
        while True:
            print(MENU)
            choice = self._ask("Select an option: ").strip()
            if choice == "0":
                print("Goodbye!")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    # ------------------------------------------------------ participant lists
    def _load_default_participants(self) -> None:
        users, errors = self.list_manager.load_default_list()
        valid, duplicates = self.list_manager.validate_users(users)
        self._report_errors(errors, duplicates)
        self.participants = valid
        print(f"Loaded {len(valid)} participants from the default list.")

    def _upload_custom_participants(self) -> None:
        path = self._ask("Enter the path of the txt file (one 'Name,Department' per line): ")
        path = path.strip().strip('"').strip()
        if not path:
            print("No file path given.")
            return

        users, errors = self.list_manager.load_custom_list(path)
        if not users:
            for error in errors:
                print(f"  [Invalid] {error}")
            print("No usable participant data was read. Upload aborted.")
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self.participants = valid
            print(f"Loaded {len(valid)} participants from '{path}'.")
            return

        self._report_errors(errors, duplicates)
        print(
            "Problems were detected. Type 'remove' to delete the invalid and duplicate "
            "records and continue, or 'terminate' to abort the upload."
        )
        while True:
            command = self._ask("upload> ").strip().lower()
            if command == "remove":
                if not valid:
                    print("No valid participants remain. Upload aborted.")
                    return
                self.participants = valid
                print(f"Loaded {len(valid)} valid participants (invalid data removed).")
                return
            if command == "terminate":
                print("Upload terminated; the participant list was not changed.")
                return
            print("Please type 'remove' or 'terminate'.")

    def _view_groups(self) -> None:
        if not self.participants:
            print("No participant list loaded yet.")
            return
        info = self.list_manager.get_group_info(self.participants)
        print("\nDepartment groups:")
        for department, count in info.items():
            print(f"  - {department}: {count} member(s)")
        print(f"Total participants: {len(self.participants)}")

    # ------------------------------------------------------------------ prizes
    def _load_preset_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        print("Preset prize library loaded.")
        for error in errors:
            print(f"  [Warning] {error}")

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ").strip()
        quantity_text = self._ask("Quantity: ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        if self.participants:
            info = self.list_manager.get_group_info(self.participants)
            print("Available groups: " + ", ".join(info.keys()))
        groups = parse_list(self._ask("Avoidance groups (comma-separated, blank for none): "))
        drawer = self._ask("Associated lottery person (blank for none): ").strip() or None
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize added: {prize.name} (quantity {prize.quantity}).")

    def _configure_prize_rules(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured yet.")
            return
        self._print_prize_list(prizes)
        index_text = self._ask("Select prize number to configure: ").strip()
        try:
            index = int(index_text)
        except ValueError:
            print("Invalid number.")
            return
        if not 1 <= index <= len(prizes):
            print("Prize number out of range.")
            return
        groups = parse_list(
            self._ask("Avoidance groups (comma-separated, blank for none): ")
        )
        drawer = self._ask("Associated lottery person (blank for none): ").strip() or None
        if self.prize_manager.update_prize_rules(index - 1, groups, drawer):
            print("Prize rules updated.")
        else:
            print("Failed to update prize rules.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured yet.")
            return
        self._print_prize_list(prizes)
        text = self._ask(
            "Enter the new round order as serial numbers separated by spaces (e.g. 2 1 3): "
        )
        try:
            order = [int(token) for token in text.split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery round order updated.")
            self._print_prize_list(self.prize_manager.get_prizes())
        else:
            print("Invalid order: each serial number from 1 to N must be used exactly once.")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured yet.")
            return
        self._print_prize_list(prizes)

    def _print_prize_list(self, prizes: list[Prize]) -> None:
        print("\nPrize list (lottery order):")
        for number, prize in enumerate(prizes, start=1):
            print(f"  {number}. {prize.name} | quantity: {prize.quantity}")
            print(f"     Rule: {prize.rule_description()}")

    # ---------------------------------------------------------------- lottery
    def _start_lottery(self) -> None:
        if not self.participants:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return
        if self.result_manager.get_winners():
            answer = self._ask(
                "A previous lottery exists. Starting a new one clears its results. Continue? (y/n): "
            )
            if answer.strip().lower() != "y":
                return
            self.result_manager = ResultManager()

        lottery = LotteryManager(self.participants)
        print("\n########## Lottery started ##########")
        for round_no, prize in enumerate(prizes, start=1):
            print(f"\n--- Round {round_no}: {prize.name} | Quantity: {prize.quantity}")
            print(f"Rule: {prize.rule_description()}")
            round_winners = self._run_round(lottery, prize)
            print(f"Round {round_no} results ({len(round_winners)} of {prize.quantity} drawn):")
            for order, user in enumerate(round_winners, start=1):
                print(f"  {order}. {user.name} ({user.department})")
        print("\n########## Lottery finished ##########")
        self._show_summary()

    def _run_round(self, lottery: LotteryManager, prize: Prize) -> list[User]:
        winners: list[User] = []
        while len(winners) < prize.quantity:
            print(f"Currently drawing the {ordinal(len(winners) + 1)} winner...")
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            self.result_manager.add_winner(user, prize)
            winners.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")
            if len(winners) >= prize.quantity:
                break
            if self._control_prompt() == "terminate":
                print(
                    f"Round terminated early: {len(winners)} of {prize.quantity} winner(s) drawn."
                )
                break
        return winners

    def _control_prompt(self) -> str:
        """Ask for the next control command. Returns 'next' or 'terminate'."""
        while True:
            command = self._ask("[Enter] next draw | pause | terminate > ").strip().lower()
            if command in ("", "continue", "next"):
                return "next"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = self._ask("paused> ").strip().lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        return "next"
                    if resume == "terminate":
                        return "terminate"
                    print("Please type 'continue' or 'terminate'.")
            print("Unknown command. Use Enter, 'pause' or 'terminate'.")

    def _show_summary(self) -> None:
        if not self.result_manager.get_winners():
            print("No winners recorded yet.")
            return
        prizes = sort_prizes_by_level(self.prize_manager.get_prizes())
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n==================== Winner List ====================")
        number = 1
        for prize in prizes:
            for winner in grouped.get(prize.name, []):
                print(
                    f"{number}. {winner.user.name} ({winner.user.department}) "
                    f"- {prize.name}"
                )
                number += 1
        print("=====================================================")

    def _export_results(self) -> None:
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> None:
    try:
        LotteryApp().run()
    except (EOFError, KeyboardInterrupt):
        print("\nInput closed. Exiting.")
