"""Command-line interaction for the team building smart lottery system."""

import re

from lottery_system.constants import LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner

MENU_TEXT = """
==================== Team Building Smart Lottery ====================
 1. Load built-in default list
 2. Upload custom txt list
 3. View department groups
 4. Load preset prize library
 5. Add custom prize
 6. View prize list
 7. Reorder prizes
 8. Start lottery
 9. View winner summary
10. Export winner list (txt, CSV format)
 0. Exit
"""


def ordinal(number: int) -> str:
    """Return the English ordinal form of a positive integer."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def parse_serial_numbers(text: str) -> list[int]:
    """Parse serial numbers separated by spaces or commas. Raises ValueError on bad input."""
    tokens = [token for token in re.split(r"[\s,]+", text.strip()) if token]
    return [int(token) for token in tokens]


class LotterySystemCLI:
    """Interactive menu-driven controller."""

    def __init__(self, input_func=input, output_func=print) -> None:
        self._input = input_func
        self._output = output_func
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.result_manager: ResultManager | None = None
        self._finished_prizes: list[Prize] = []
        self._handlers = {
            "1": self._load_default_list,
            "2": self._upload_custom_list,
            "3": self._view_groups,
            "4": self._load_preset_prizes,
            "5": self._add_custom_prize,
            "6": self._view_prizes,
            "7": self._reorder_prizes,
            "8": self._start_lottery,
            "9": self._view_summary,
            "10": self._export_results,
        }

    # ------------------------------------------------------------------ helpers
    def _print(self, message: str = "") -> None:
        self._output(message)

    def _ask(self, prompt: str) -> str:
        return self._input(prompt).strip()

    # --------------------------------------------------------------- main loop
    def run(self) -> None:
        self._print("Welcome to the Team Building Smart Lottery System.")
        while True:
            self._print(MENU_TEXT)
            choice = self._ask("Select an option: ")
            if choice == "0":
                self._print("Goodbye!")
                return
            handler = self._handlers.get(choice)
            if handler is None:
                self._print("Invalid option, please try again.")
                continue
            handler()

    # ------------------------------------------------------------ list section
    def _load_default_list(self) -> None:
        users, _errors = self.list_manager.load_default_list()
        valid, _duplicates = self.list_manager.validate_users(users)
        self.users = valid
        self._print(f"Loaded {len(valid)} participants from the built-in list.")

    def _upload_custom_list(self) -> None:
        path = self._ask("Enter the path of the txt file (Name,Department Group per line): ")
        users, errors = self.list_manager.load_custom_list(path)

        if errors:
            self._print(f"Found {len(errors)} invalid line(s):")
            for error in errors:
                self._print(f"  {error}")
            choice = self._ask(
                "Enter 'r' to remove invalid data and continue, or 't' to terminate upload: "
            ).lower()
            if choice != "r":
                self._print("Upload terminated. Participant list unchanged.")
                return

        if not users:
            self._print("No valid participant data found. Upload cancelled.")
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            self._print(f"Found {len(duplicates)} duplicate name(s):")
            for user in duplicates:
                self._print(f"  {user.name} ({user.department})")
            choice = self._ask(
                "Enter 'r' to remove duplicates and continue, or 't' to terminate upload: "
            ).lower()
            if choice != "r":
                self._print("Upload terminated. Participant list unchanged.")
                return

        self.users = valid
        self._print(f"Loaded {len(valid)} participants from '{path}'.")

    def _view_groups(self) -> None:
        if not self.users:
            self._print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._print("Department groups:")
        for department, count in sorted(info.items()):
            self._print(f"  {department}: {count} people")
        self._print(f"Total: {len(self.users)} participants in {len(info)} groups.")

    # ----------------------------------------------------------- prize section
    def _load_preset_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        if errors:
            for error in errors:
                self._print(error)
        else:
            self._print("Preset prize library loaded.")

    def _choose_groups(self) -> list[str]:
        groups = sorted(self.list_manager.get_group_info(self.users).keys()) if self.users else []
        if groups:
            self._print("Available department groups:")
            for index, group in enumerate(groups, start=1):
                self._print(f"  {index}. {group}")
        text = self._ask("Avoidance groups (comma-separated numbers or names, blank for none): ")
        selected: list[str] = []
        for token in [item.strip() for item in text.split(",") if item.strip()]:
            if token.isdigit() and groups and 1 <= int(token) <= len(groups):
                selected.append(groups[int(token) - 1])
            else:
                selected.append(token)
        return selected

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            self._print("Quantity must be an integer.")
            return
        groups = self._choose_groups()
        drawer = self._ask("Associated lottery person (blank for none): ") or None
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            self._print(f"Failed to add prize: {exc}")
            return
        self._print(f"Prize added: {prize.name} (quantity {prize.quantity}).")

    def _print_prize_list(self, prizes: list[Prize]) -> None:
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            self._print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {drawer} | avoid groups: {groups}"
            )

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        self._print("Prize list (lottery order):")
        self._print_prize_list(prizes)

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        self._print("Current order:")
        self._print_prize_list(prizes)
        text = self._ask("Enter the new order as serial numbers (e.g. 2 1 3): ")
        try:
            order = parse_serial_numbers(text)
        except ValueError:
            self._print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._print("Prize order updated.")
            self._print_prize_list(self.prize_manager.get_prizes())
        else:
            self._print(f"Invalid order: must contain each of 1..{len(prizes)} exactly once.")

    # --------------------------------------------------------- lottery section
    def _describe_rule(self, prize: Prize, lottery: LotteryManager) -> str:
        parts = ["previous winners are excluded"]
        drawer = prize.associated_drawer
        if drawer == LI_BIN:
            parts.append("special rule for Li Bin: avoidance groups not applied")
        elif drawer == MA_JIAQI and lottery.is_fallback_active():
            parts.append(
                "Cheng Ru Group protection active: only Cheng Ru Group members are eligible"
            )
        elif prize.avoid_groups:
            parts.append(f"avoid groups: {', '.join(prize.avoid_groups)}")
        if drawer:
            parts.append(f"lottery person: {drawer}")
        return "; ".join(parts)

    def _await_command(self) -> str:
        """Wait for the operator's command before each draw. Returns 'draw' or 'terminate'."""
        while True:
            command = self._ask("[Enter]=draw next | pause | terminate: ").lower()
            if command in ("", "continue"):
                return "draw"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                self._print("Lottery paused.")
                while True:
                    resume = self._ask(
                        "Type 'continue' to resume or 'terminate' to end this round: "
                    ).lower()
                    if resume == "continue":
                        self._print("Lottery resumed.")
                        return "draw"
                    if resume == "terminate":
                        return "terminate"
                    self._print("Unknown command.")
            self._print("Unknown command.")

    def _run_round(
        self,
        index: int,
        prize: Prize,
        lottery: LotteryManager,
        results: ResultManager,
    ) -> None:
        self._print("")
        self._print(f"---- Round {index}: {prize.name} ----")
        self._print(f"Quantity: {prize.quantity}")
        self._print(f"Rules: {self._describe_rule(prize, lottery)}")

        drawn = 0
        while drawn < prize.quantity:
            self._print(f"Currently drawing the {ordinal(drawn + 1)} winner...")
            if self._await_command() == "terminate":
                self._print("Round terminated manually; skipping to the next round.")
                break
            winner = lottery.draw_one(prize)
            if winner is None:
                self._print("No eligible participants remain for this prize; round ends.")
                break
            results.add_winner(winner, prize)
            drawn += 1
            self._print(
                f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!"
            )

        round_winners = results.get_winners_by_prize([prize])[prize.name]
        self._print(f"Round {index} results ({len(round_winners)}/{prize.quantity} drawn):")
        for winner_record in round_winners:
            self._print_winner_line(winner_record)

    def _print_winner_line(self, record: Winner) -> None:
        self._print(
            f"  #{record.winning_order} {record.user.name} "
            f"({record.user.department}) - {record.prize_name}"
        )

    def _start_lottery(self) -> None:
        if not self.users:
            self._print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("Please configure prizes first.")
            return

        lottery = LotteryManager(self.users)
        results = ResultManager()
        self._print(f"Starting lottery with {len(prizes)} round(s).")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, prize, lottery, results)

        self.result_manager = results
        self._finished_prizes = prizes
        self._print("")
        self._print("All rounds completed. Final winner list:")
        self._print_summary(prizes, results)

    def _print_summary(self, prizes: list[Prize], results: ResultManager) -> None:
        grouped = results.get_winners_by_prize(prizes)
        for prize in prizes:
            winners = grouped.get(prize.name, [])
            self._print(f"{prize.name} ({len(winners)}/{prize.quantity}):")
            if not winners:
                self._print("  (no winners)")
            for record in winners:
                self._print_winner_line(record)

    def _view_summary(self) -> None:
        if self.result_manager is None:
            self._print("No lottery results yet.")
            return
        self._print_summary(self._finished_prizes, self.result_manager)

    def _export_results(self) -> None:
        if self.result_manager is None:
            self._print("No lottery results to export. Run the lottery first.")
            return
        _success, message = self.result_manager.export_to_csv(self._finished_prizes)
        self._print(message)


def main() -> int:
    """Program entry point."""
    cli = LotterySystemCLI()
    try:
        cli.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting the lottery system.")
    return 0
