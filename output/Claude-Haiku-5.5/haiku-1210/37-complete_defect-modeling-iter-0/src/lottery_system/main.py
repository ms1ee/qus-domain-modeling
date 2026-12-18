"""Entry point and command-line interface for the team building lottery."""
from __future__ import annotations

from lottery_system.models import User, Prize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.result_manager import ResultManager, Winner
from lottery_system.common import PRESET_PRIZES

MENU = """
==================== Team Building Smart Lottery ====================
 1. Load built-in default participant list
 2. Upload custom participant list (.txt, format: Name,Department)
 3. View department groups and member counts
 4. Load preset prizes
 5. Add custom prize
 6. Set avoidance groups for a prize
 7. View prize list and rules
 8. Reorder prizes
 9. Start lottery
10. Export winner list (CSV in current directory)
 0. Exit
"""


def ordinal(number: int) -> str:
    """Return an English ordinal string such as 1st, 2nd, 11th."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def _ask(prompt: str = "") -> str:
    """Read a stripped line from standard input."""
    return input(prompt).strip()


def _split_items(text: str) -> list[str]:
    """Split a comma-separated text into non-empty stripped items."""
    return [item.strip() for item in text.split(",") if item.strip()]


class LotterySystemCLI:
    """Interactive command-line controller for the lottery workflow."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.result_manager = ResultManager()

    # ------------------------------------------------------------------ menu
    def run(self) -> None:
        handlers = {
            "1": self.load_default_list,
            "2": self.upload_custom_list,
            "3": self.show_groups,
            "4": self.load_preset_prizes,
            "5": self.add_prize,
            "6": self.set_avoid_groups,
            "7": self.show_prizes,
            "8": self.reorder_prizes,
            "9": self.start_lottery,
            "10": self.export_results,
        }
        while True:
            print(MENU)
            choice = _ask("Select an option: ")
            if choice == "0":
                print("Goodbye!")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    # ------------------------------------------------------- participant list
    def load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._apply_loaded_list(users, errors)

    def upload_custom_list(self) -> None:
        path = _ask("Enter the path of the custom .txt list: ")
        users, errors = self.list_manager.load_custom_list(path)
        self._apply_loaded_list(users, errors)

    def _apply_loaded_list(self, users: list[User], errors: list[str]) -> None:
        if errors:
            print(f"Found {len(errors)} problem(s) in the list:")
            for error in errors:
                print(f"  {error}")

        valid_users, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names detected (only the first occurrence is kept):")
            for user in duplicates:
                print(f"  Duplicate Name: {user.name} ({user.department})")

        if errors or duplicates:
            choice = _ask(
                "Type 'remove' to discard invalid/duplicate entries and continue, "
                "or 'terminate' to cancel the upload: "
            ).lower()
            if choice != "remove":
                print("Upload terminated. The previous participant list is kept.")
                return

        if not valid_users:
            print("No valid participants found. The list was not changed.")
            return

        self.users = valid_users
        print(f"Participant list loaded: {len(valid_users)} valid participants.")

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Current department groups:")
        for department, count in info.items():
            print(f"  {department}: {count} people")

    # ------------------------------------------------------------------ prizes
    def load_preset_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        if errors:
            for error in errors:
                print(f"  {error}")
        else:
            print("Preset prizes loaded.")

    def add_prize(self) -> None:
        name = _ask("Prize name: ")
        quantity_text = _ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        print("Suggested lottery persons: Chen Qixian, Jin Duo, Ma Jiaqi, Li Bin")
        drawer = _ask("Associated lottery person (leave blank for none): ")
        groups = _split_items(
            _ask("Avoidance groups, comma-separated (leave blank for none): ")
        )
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer or None)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize added: {prize.name} (quantity {prize.quantity}).")

    def set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prize_table(prizes)
        index_text = _ask("Enter the prize number to configure: ")
        try:
            index = int(index_text)
        except ValueError:
            print("Invalid prize number.")
            return
        if not 1 <= index <= len(prizes):
            print("Prize number out of range.")
            return
        prize = prizes[index - 1]
        if self.users:
            info = self.list_manager.get_group_info(self.users)
            print("Available groups: " + ", ".join(info.keys()))
        groups = _split_items(
            _ask("Groups to avoid, comma-separated (blank to clear): ")
        )
        if self.prize_manager.update_avoid_groups(prize.name, groups):
            print(f"Avoidance groups for '{prize.name}' updated: {groups or 'none'}")
        else:
            print("Failed to update avoidance groups.")

    def show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prize_table(prizes)
        print("Rules:")
        for index, prize in enumerate(prizes, start=1):
            print(f"  {index}. {self._describe_static_rules(prize)}")

    def _print_prize_table(self, prizes: list[Prize]) -> None:
        print("Prize sequence:")
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "none"
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {drawer} | avoid groups: {groups}"
            )

    @staticmethod
    def _describe_static_rules(prize: Prize) -> str:
        drawer = (prize.associated_drawer or "").strip().lower()
        if drawer == "li bin":
            return f"{prize.name}: only previous winners are excluded (special rule)."
        text = f"{prize.name}: previous winners are excluded"
        if prize.avoid_groups:
            text += "; avoided groups: " + ", ".join(prize.avoid_groups)
        if drawer == "ma jiaqi":
            text += "; Cheng Ru Group protection may apply"
        return text + "."

    def reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prize_table(prizes)
        text = _ask("Enter the new order as 1-based positions, e.g. '2 1 3': ")
        try:
            order = [int(item) for item in text.replace(",", " ").split()]
        except ValueError:
            print("Order must contain integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
            self._print_prize_table(self.prize_manager.get_prizes())
        else:
            print("Invalid order: every position must appear exactly once.")

    # ---------------------------------------------------------------- lottery
    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return
        if self.result_manager.get_all_winners():
            confirm = _ask("Previous results will be cleared. Continue? (y/n): ").lower()
            if confirm != "y":
                return

        self.result_manager = ResultManager()
        lottery = LotteryManager(self.users)
        print(f"\nLottery starts with {len(prizes)} round(s).")

        for round_no, prize in enumerate(prizes, start=1):
            winners = self._run_round(round_no, prize, lottery)
            lottery.finish_round(prize, [winner.user for winner in winners])
            self._print_round_results(round_no, prize, winners)

        self._print_final_summary(prizes)

    def _run_round(
        self, round_no: int, prize: Prize, lottery: LotteryManager
    ) -> list[Winner]:
        print(f"\n===== Round {round_no}: {prize.name} =====")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {lottery.describe_rules(prize)}")
        print("Commands: [Enter] draw next | pause | terminate")

        winners: list[Winner] = []
        while len(winners) < prize.quantity:
            command = _ask("> ").lower()

            if command == "pause":
                if self._pause_and_wait() == "terminate":
                    print(f"Round {round_no} terminated early by operator.")
                    break
                print("Lottery resumed. Press Enter to draw the next winner.")
                continue

            if command == "terminate":
                print(f"Round {round_no} terminated early by operator.")
                break

            if command == "continue":
                print("Lottery is not paused.")
                continue

            if command not in ("", "draw"):
                print("Unknown command. Use Enter, pause or terminate.")
                continue

            position = len(winners) + 1
            print(f"Currently drawing the {ordinal(position)} winner...")
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize. Round ends.")
                break

            winner = self.result_manager.add_winner(user, prize)
            winners.append(winner)
            print(
                f"Congratulations {user.name} ({user.department}) "
                f"for winning {prize.name}"
            )
        return winners

    @staticmethod
    def _pause_and_wait() -> str:
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = _ask("paused> ").lower()
            if command in ("continue", "terminate"):
                return command
            print("While paused, only 'continue' or 'terminate' is accepted.")

    @staticmethod
    def _print_round_results(round_no: int, prize: Prize, winners: list[Winner]) -> None:
        print(f"\n--- Round {round_no} results: {prize.name} ---")
        if not winners:
            print("  No winners in this round.")
        for index, winner in enumerate(winners, start=1):
            print(f"  {index}. {winner.user.name} ({winner.user.department})")
        shortfall = prize.quantity - len(winners)
        if shortfall > 0:
            print(f"  Note: {shortfall} winner(s) could not be drawn.")

    def _print_final_summary(self, prizes: list[Prize]) -> None:
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n===================== Final Winner List =====================")
        print(f"{'Name':<18}{'Department':<30}Prize")
        print("-" * 80)
        for prize in prizes:
            for winner in grouped.get(prize.name, []):
                print(
                    f"{winner.user.name:<18}{winner.user.department:<30}"
                    f"{winner.prize.name}"
                )
        print("=" * 80)

    # ----------------------------------------------------------------- export
    def export_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not self.result_manager.get_all_winners():
            print("No winners to export yet.")
            return
        _, message = self.result_manager.export_to_csv(prizes)
        print(message)


def main() -> int:
    """Run the interactive lottery program."""
    cli = LotterySystemCLI()
    try:
        cli.run()
    except (EOFError, KeyboardInterrupt):
        print("\nProgram exited.")
    return 0
