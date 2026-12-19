"""Command-line interaction for the lottery process."""

from typing import List, Optional

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


class LotteryCLI:
    """Interactive command-line controller."""

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func
        self._list_manager = ListManager()
        self._prize_manager = PrizeManager()
        self._result_manager = ResultManager()
        self._users: List[User] = []

    # ------------------------------------------------------------------ helpers
    def _ask(self, prompt: str) -> str:
        return self._input(prompt).strip()

    def _say(self, message: str = "") -> None:
        self._print(message)

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = self._ask(prompt)
            try:
                value = int(raw)
            except ValueError:
                self._say("Please enter a valid integer.")
                continue
            if value <= 0:
                self._say("Please enter a positive integer.")
                continue
            return value

    @staticmethod
    def _parse_indices(raw: str, upper: int) -> Optional[List[int]]:
        """Parse comma/space separated 1-based indices. Returns None if invalid."""
        tokens = raw.replace(",", " ").split()
        if not tokens:
            return []
        try:
            numbers = [int(token) for token in tokens]
        except ValueError:
            return None
        if any(n < 1 or n > upper for n in numbers):
            return None
        return numbers

    def _show_groups(self, users: List[User]) -> None:
        counts = self._list_manager.get_group_info(users)
        self._say("Department groups:")
        for group in sorted(counts):
            self._say(f"  - {group}: {counts[group]} people")

    # ------------------------------------------------------------ entry point
    def run(self) -> int:
        try:
            return self._run()
        except (EOFError, KeyboardInterrupt):
            self._say("\nProgram interrupted. Exiting.")
            return 1

    def _run(self) -> int:
        self._say("=== Company Team Building Smart Lottery System ===")
        users = self._setup_participants()
        if users is None:
            self._say("Exiting.")
            return 0
        self._users = users

        if not self._configure_prizes():
            self._say("Exiting.")
            return 0

        self._run_lottery()
        self._show_final_results()
        self._offer_export()
        self._say("Thank you for using the lottery system.")
        return 0

    # --------------------------------------------------------- step 1: list
    def _setup_participants(self) -> Optional[List[User]]:
        while True:
            self._say("\n=== Step 1: Participant List ===")
            self._say("1. Load built-in default team building list")
            self._say("2. Upload custom txt list (format: Name,Department Group per line)")
            self._say("0. Exit")
            choice = self._ask("Select an option: ")

            if choice == "0":
                return None
            if choice == "1":
                users, errors = self._list_manager.load_default_list()
            elif choice == "2":
                path = self._ask("Enter the path of the txt file: ")
                users, errors = self._list_manager.load_custom_list(path)
            else:
                self._say("Invalid option.")
                continue

            result = self._review_list(users, errors)
            if result is None:
                self._say("Upload terminated. Please choose again.")
                continue

            self._show_groups(result)
            return result

    def _review_list(self, users: List[User], errors: List[str]) -> Optional[List[User]]:
        """Validate the list; let the user remove invalid data or terminate."""
        valid, duplicates = self._list_manager.validate_users(users)
        problems = list(errors)
        for dup in duplicates:
            problems.append(f"Duplicate Name: '{dup.name}' ({dup.department}) "
                            f"was already listed and is ignored.")

        if not problems:
            self._say(f"List loaded successfully: {len(valid)} valid participants.")
            return valid

        self._say(f"Problems detected ({len(problems)}):")
        for problem in problems:
            self._say(f"  - {problem}")
        self._say("1. Remove invalid/duplicate data and continue with valid entries")
        self._say("2. Terminate upload")
        choice = self._ask("Select an option: ")
        if choice == "1":
            if not valid:
                self._say("No valid entries remain.")
                return None
            return valid
        return None

    # ------------------------------------------------------- step 2: prizes
    def _configure_prizes(self) -> bool:
        """Returns True when the lottery should start, False to exit."""
        while True:
            self._say("\n=== Step 2: Prize Configuration ===")
            prizes = self._prize_manager.get_prizes()
            if prizes:
                self._say("Current lottery sequence:")
                for index, prize in enumerate(prizes, start=1):
                    drawer = prize.associated_drawer or "-"
                    avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
                    self._say(f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                              f"Lottery person: {drawer} | Avoid groups: {avoid}")
            else:
                self._say("No prizes configured yet.")
            self._say("1. Load preset prizes")
            self._say("2. Add custom prize")
            self._say("3. Reorder prizes (sequence numbers)")
            self._say("4. View department groups")
            self._say("5. Start lottery")
            self._say("0. Exit")
            choice = self._ask("Select an option: ")

            if choice == "0":
                return False
            if choice == "1":
                errors = self._prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        self._say(f"Skipped: {error}")
                else:
                    self._say("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "4":
                self._show_groups(self._users)
            elif choice == "5":
                if not self._prize_manager.get_prizes():
                    self._say("Please configure at least one prize before starting.")
                    continue
                return True
            else:
                self._say("Invalid option.")

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity = self._ask_positive_int("Quantity: ")
        drawer = self._ask("Associated lottery person (Enter to skip): ")

        groups = sorted(self._list_manager.get_group_info(self._users).keys())
        avoid: List[str] = []
        if groups:
            self._say("Available department groups:")
            for index, group in enumerate(groups, start=1):
                self._say(f"  {index}. {group}")
            while True:
                raw = self._ask("Avoidance group numbers, comma-separated (Enter to skip): ")
                numbers = self._parse_indices(raw, len(groups))
                if numbers is not None:
                    avoid = [groups[n - 1] for n in numbers]
                    break
                self._say("Invalid group number(s). Please try again.")

        try:
            self._prize_manager.add_prize(name, quantity, avoid, drawer or None)
            self._say(f"Prize '{name.strip()}' added.")
        except ValueError as exc:
            self._say(f"Error: {exc}")

    def _reorder_prizes(self) -> None:
        prizes = self._prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes to reorder.")
            return
        self._say("Enter the new order as current serial numbers separated by spaces.")
        self._say(f"Example for {len(prizes)} prizes: "
                  f"{' '.join(str(i) for i in range(len(prizes), 0, -1))}")
        raw = self._ask("New order: ")
        numbers = self._parse_indices(raw, len(prizes))
        if not numbers or not self._prize_manager.reorder_prizes(numbers):
            self._say("Invalid order. Each serial number must appear exactly once.")
        else:
            self._say("Prize sequence updated.")

    # ------------------------------------------------------- step 3: lottery
    def _run_lottery(self) -> None:
        prizes = self._prize_manager.get_prizes()
        lottery = LotteryManager(self._users)
        self._say("\n=== Step 3: Lottery Start ===")

        for round_no, prize in enumerate(prizes, start=1):
            self._say(f"\n--- Round {round_no}: {prize.name} | Quantity: {prize.quantity} ---")
            self._say(f"Lottery person: {prize.associated_drawer or '-'}")
            self._say(f"Rule: {lottery.describe_rule(prize)}")

            round_winners = []
            for position in range(1, prize.quantity + 1):
                action = self._await_draw(position, prize.quantity)
                if action == "terminate":
                    self._say("Round terminated. Skipping remaining winners of this prize.")
                    break

                user = lottery.draw_one(prize)
                if user is None:
                    self._say("No eligible participants remain for this prize. Round ends early.")
                    break

                winner = self._result_manager.add_winner(user, prize)
                round_winners.append(winner)
                self._say(f"Congratulations {user.name} ({user.department}) "
                          f"for winning {prize.name}!")

            self._say(f"Round {round_no} results:")
            if round_winners:
                for winner in round_winners:
                    self._say(f"  {winner.winning_order}. {winner.user.name} "
                              f"({winner.user.department})")
            else:
                self._say("  (no winners)")

    def _await_draw(self, position: int, total: int) -> str:
        """Wait for user command before each draw. Returns 'draw' or 'terminate'."""
        while True:
            cmd = self._ask(f"Currently drawing the {position}th winner of {total}. "
                            f"Press Enter to draw, or type 'pause' / 'terminate': ").lower()
            if cmd == "":
                return "draw"
            if cmd == "terminate":
                return "terminate"
            if cmd == "pause":
                self._say("Lottery paused.")
                while True:
                    cmd = self._ask("Type 'continue' to resume or 'terminate' to end this round: ").lower()
                    if cmd == "continue":
                        self._say("Lottery resumed.")
                        return "draw"
                    if cmd == "terminate":
                        return "terminate"
                    self._say("Unknown command.")
            self._say("Unknown command.")

    # ------------------------------------------------------- step 4: results
    def _show_final_results(self) -> None:
        prizes = self._prize_manager.get_prizes()
        winners = self._result_manager.get_all_winners()
        self._say("\n=== Final Winner List ===")
        if not winners:
            self._say("No winners were drawn.")
            return
        for winner in winners:
            self._say(f"{winner.winning_order}. {winner.user.name} ({winner.user.department}) "
                      f"- {winner.prize.name}")

        self._say("\nGrouped by prize:")
        grouped = self._result_manager.get_winners_by_prize(prizes)
        for prize_name, prize_winners in grouped.items():
            self._say(f"{prize_name}:")
            if not prize_winners:
                self._say("  (no winners)")
            for winner in prize_winners:
                self._say(f"  - {winner.user.name} ({winner.user.department})")

    def _offer_export(self) -> None:
        choice = self._ask("Export the winner list to the current directory? (y/n): ").lower()
        if choice in ("y", "yes"):
            _, message = self._result_manager.export_to_csv(self._prize_manager.get_prizes())
            self._say(message)


def main(argv=None) -> int:
    """Application entry point."""
    return LotteryCLI().run()


if __name__ == "__main__":
    raise SystemExit(main())
