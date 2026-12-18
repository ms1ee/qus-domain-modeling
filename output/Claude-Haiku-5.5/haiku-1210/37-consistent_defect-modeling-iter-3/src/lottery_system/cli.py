"""Command-line interface for the team building lottery system."""

from __future__ import annotations

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import (
    LotteryManager,
    LotteryProcessControl,
    describe_rules,
)
from lottery_system.services.prize_manager import PrizeManager


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def _ask(prompt: str = "") -> str:
    try:
        return input(prompt)
    except EOFError:
        print()
        raise SystemExit("Input closed. Exiting.")


def _split_csv_values(text: str) -> list[str]:
    return [part.strip() for part in text.split(",") if part.strip()]


class LotteryCLI:
    """Interactive menu-driven controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ menus
    def run(self) -> None:
        print("=== Company Team Building Smart Lottery System ===")
        while True:
            self._print_main_menu()
            choice = _ask("Select an option: ").strip()
            if choice == "1":
                self.load_participants()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.prize_menu()
            elif choice == "4":
                self.start_lottery()
            elif choice == "5":
                self.show_results()
            elif choice == "6":
                self.export_results()
            elif choice == "0":
                print("Goodbye!")
                break
            else:
                print("Invalid option, please try again.")

    @staticmethod
    def _print_main_menu() -> None:
        print(
            "\n[Main Menu]\n"
            "  1. Load participant list\n"
            "  2. View department groups\n"
            "  3. Configure prizes\n"
            "  4. Start lottery\n"
            "  5. Show winner list\n"
            "  6. Export winner list\n"
            "  0. Exit"
        )

    # ------------------------------------------------------ list management
    def load_participants(self) -> None:
        print(
            "\n[Load participant list]\n"
            "  1. Built-in default team building list\n"
            "  2. Upload custom txt list (each line: Name,Department)\n"
            "  0. Cancel"
        )
        choice = _ask("Select: ").strip()
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = _ask("Enter txt file path: ").strip().strip('"')
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        if not users:
            for error in errors:
                print(error)
            print("No valid participants loaded.")
            return

        if errors:
            print(f"{len(errors)} format error(s) found:")
            for error in errors:
                print("  " + error)
            if not self._confirm_proceed("Invalid lines will be removed."):
                print("Upload terminated.")
                return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"{len(duplicates)} duplicate name(s) found:")
            for user in duplicates:
                print(f"  Duplicate: {user.name} ({user.department})")
            if not self._confirm_proceed("Duplicate entries will be removed (first occurrence kept)."):
                print("Upload terminated.")
                return

        self.users = valid
        print(f"Loaded {len(valid)} participant(s) from: {self.list_manager.source}")
        self.show_groups()

    @staticmethod
    def _confirm_proceed(note: str) -> bool:
        print(note)
        while True:
            choice = _ask("Enter 'r' to remove invalid data and continue, 't' to terminate upload: ").strip().lower()
            if choice == "r":
                return True
            if choice == "t":
                return False
            print("Please enter 'r' or 't'.")

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print(f"\nValid department groups: {len(info)}")
        for department, count in info.items():
            print(f"  {department}: {count} member(s)")

    # ------------------------------------------------------------ prizes
    def prize_menu(self) -> None:
        while True:
            print(
                "\n[Prize Configuration]\n"
                "  1. View prizes\n"
                "  2. Add custom prize\n"
                "  3. Load preset prize library\n"
                "  4. Set avoidance groups for a prize\n"
                "  5. Set lottery person for a prize\n"
                "  6. Reorder prize sequence\n"
                "  0. Back"
            )
            choice = _ask("Select: ").strip()
            if choice == "1":
                self.show_prizes()
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.load_preset_prizes()
            elif choice == "4":
                self.configure_avoid_groups()
            elif choice == "5":
                self.configure_drawer()
            elif choice == "6":
                self.reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nLottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            print(f"  {index}. {prize.name} | quantity: {prize.quantity}")
            print(f"       rules: {describe_rules(prize)}")

    def add_custom_prize(self) -> None:
        name = _ask("Prize name: ").strip()
        try:
            quantity = int(_ask("Quantity: ").strip())
        except ValueError:
            print("Quantity must be an integer.")
            return
        if self.users:
            print("Available groups: " + ", ".join(self.list_manager.get_group_info(self.users).keys()))
        groups = _split_csv_values(_ask("Avoidance groups (comma-separated, empty for none): "))
        drawer = _ask("Lottery person (empty for none): ").strip()
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer or None)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize added: {prize.name}")

    def load_preset_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        if errors:
            for error in errors:
                print(f"Error: {error}")
        else:
            print("Preset prize library loaded.")

    def _select_prize_index(self):
        self.show_prizes()
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            return None
        text = _ask("Select prize serial number: ").strip()
        try:
            position = int(text)
        except ValueError:
            print("Invalid serial number.")
            return None
        if not 1 <= position <= len(prizes):
            print("Serial number out of range.")
            return None
        return position - 1

    def configure_avoid_groups(self) -> None:
        index = self._select_prize_index()
        if index is None:
            return
        if self.users:
            print("Available groups: " + ", ".join(self.list_manager.get_group_info(self.users).keys()))
        groups = _split_csv_values(_ask("Avoidance groups (comma-separated, empty to clear): "))
        if self.prize_manager.set_avoid_groups(index, groups):
            print("Avoidance groups updated.")

    def configure_drawer(self) -> None:
        index = self._select_prize_index()
        if index is None:
            return
        drawer = _ask("Lottery person (empty to clear): ").strip()
        if self.prize_manager.set_associated_drawer(index, drawer):
            print("Lottery person updated.")

    def reorder_prizes(self) -> None:
        if not self.prize_manager.get_prizes():
            print("No prizes configured.")
            return
        self.show_prizes()
        text = _ask("Enter new order as serial numbers separated by spaces (e.g. 3 1 2): ").strip()
        try:
            order = [int(value) for value in text.split()]
        except ValueError:
            print("Order must contain only integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # ------------------------------------------------------------ lottery
    def start_lottery(self) -> None:
        if not self.users:
            print("Load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Configure prizes first.")
            return
        if self.lottery is not None and self.lottery.result_manager.get_winners():
            if _ask("Previous results will be discarded. Continue? (y/n): ").strip().lower() != "y":
                return

        self.lottery = LotteryManager(self.users)
        print("\n=== Lottery start ===")
        print("Lottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            print(f"  {index}. {prize.name} (x{prize.quantity})")

        for round_no, prize in enumerate(prizes, start=1):
            round_winners = self._run_round(round_no, prize)
            print(f"\nRound {round_no} results ({prize.name}):")
            if not round_winners:
                print("  (no winners)")
            for user in round_winners:
                print(f"  {user.name} ({user.department})")

        print("\n=== Lottery finished ===")
        self._print_summary(prizes)

    def _run_round(self, round_no: int, prize: Prize) -> list[User]:
        assert self.lottery is not None
        control = LotteryProcessControl()
        round_winners: list[User] = []

        print(f"\n----- Round {round_no}: {prize.name} -----")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {describe_rules(prize)}")
        print("Commands: [Enter] draw next | 'pause' | 'terminate'")

        while control.current_draw_index < prize.quantity:
            command = _ask("> ").strip().lower()

            if command == "terminate":
                control.state = LotteryProcessControl.TERMINATED
                print("Round terminated. Remaining draws are skipped.")
                break

            if command == "pause":
                control.state = LotteryProcessControl.PAUSED
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                if not self._wait_while_paused(control):
                    break
            elif command not in ("", "continue"):
                print("Unknown command. Press Enter to draw, or use 'pause' / 'terminate'.")
                continue

            next_index = control.current_draw_index + 1
            print(f"Currently drawing the {ordinal(next_index)} winner...")
            winner = self.lottery.draw_one(prize)
            if winner is None:
                print("No eligible participants remain for this prize. Round ended.")
                break

            control.current_draw_index = next_index
            round_winners.append(winner)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")

        if control.state == LotteryProcessControl.RUNNING:
            control.state = LotteryProcessControl.FINISHED
        return round_winners

    @staticmethod
    def _wait_while_paused(control: LotteryProcessControl) -> bool:
        """Block until 'continue' (returns True) or 'terminate' (returns False)."""
        while True:
            command = _ask("(paused) > ").strip().lower()
            if command == "continue":
                control.state = LotteryProcessControl.RUNNING
                print("Lottery resumed.")
                return True
            if command == "terminate":
                control.state = LotteryProcessControl.TERMINATED
                print("Round terminated. Remaining draws are skipped.")
                return False
            print("Only 'continue' or 'terminate' is accepted while paused.")

    # ------------------------------------------------------------ results
    def show_results(self) -> None:
        if self.lottery is None:
            print("No lottery has been run yet.")
            return
        self._print_summary(self.prize_manager.get_prizes())

    def _print_summary(self, prizes: list[Prize]) -> None:
        assert self.lottery is not None
        grouped = self.lottery.result_manager.get_winners_by_prize(prizes)
        print("\n=== Winner list (by prize level, high to low) ===")
        for prize_name, winners in grouped.items():
            print(f"[{prize_name}]")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  {winner.winning_order}. {winner.name} ({winner.department}) "
                    f"- {winner.winning_time:%H:%M:%S}"
                )

    def export_results(self) -> None:
        if self.lottery is None:
            print("No lottery has been run yet.")
            return
        success, message = self.lottery.result_manager.export_to_csv(
            self.prize_manager.get_prizes()
        )
        print(message if success else f"Error: {message}")


def main() -> None:
    LotteryCLI().run()
