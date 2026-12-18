"""Command-line interaction for the lottery system."""

from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_controller import LotteryController
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryCLI:
    """Interactive command-line application."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.controller = LotteryController()
        self.users = []
        self.lottery_manager: LotteryManager | None = None
        self.lottery_done = False

    # ----- main loop -----------------------------------------------------

    def run(self) -> None:
        print("=" * 60)
        print("Company Team Building Smart Lottery System")
        print("=" * 60)
        while True:
            print("\n=== Main Menu ===")
            print("1. Load participant list")
            print("2. View department groups")
            print("3. Configure prizes")
            print("4. Start lottery")
            print("5. View results and export")
            print("0. Exit")
            choice = input("Select an option: ").strip()
            if choice == "1":
                self.load_participants()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.configure_prizes()
            elif choice == "4":
                self.run_lottery()
            elif choice == "5":
                self.show_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ----- participants --------------------------------------------------

    def load_participants(self) -> None:
        print("\n-- Load participant list --")
        print("1. Built-in default team building list")
        print("2. Upload custom txt list (each line: Name,Department Group)")
        print("0. Cancel")
        choice = input("Select: ").strip()
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = input("Enter txt file path: ").strip().strip('"')
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if errors or duplicates:
            print("\nValidation issues found:")
            for error in errors:
                print(f"  - {error}")
            for dup in duplicates:
                print(f"  - Duplicate Name: {dup.name} ({dup.department})")
            while True:
                action = input(
                    "Enter 'r' to remove invalid entries and continue, "
                    "or 't' to terminate upload: "
                ).strip().lower()
                if action == "r":
                    break
                if action == "t":
                    print("Upload terminated. Previous list kept.")
                    return
                print("Please enter 'r' or 't'.")

        if not valid:
            print("No valid participants loaded.")
            return
        self.users = valid
        print(f"Loaded {len(valid)} participants.")
        self.show_groups()

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for group, count in info.items():
            print(f"  {group}: {count} people")
        print(f"Total: {len(self.users)} people")

    # ----- prizes --------------------------------------------------------

    def configure_prizes(self) -> None:
        while True:
            print("\n-- Prize configuration --")
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. Set avoidance groups for a prize")
            print("4. Reorder lottery sequence")
            print("5. View prizes")
            print("0. Back")
            choice = input("Select: ").strip()
            if choice == "1":
                self._load_default_prizes()
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._set_avoid_groups()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                self._show_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _load_default_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        if errors:
            for error in errors:
                print(f"  - {error}")
        else:
            print("Preset prize library loaded.")

    def _available_groups_text(self) -> str:
        if not self.users:
            return "(load participant list to see groups)"
        return ", ".join(self.list_manager.get_group_info(self.users).keys())

    def _ask_groups(self, prompt: str) -> list[str]:
        print(f"Available groups: {self._available_groups_text()}")
        raw = input(prompt).strip()
        return [group.strip() for group in raw.split(",") if group.strip()]

    def _add_custom_prize(self) -> None:
        name = input("Prize name: ").strip()
        try:
            quantity = int(input("Quantity: ").strip())
        except ValueError:
            print("Quantity must be an integer.")
            return
        drawer = input("Associated lottery person (leave blank for none): ").strip() or None
        groups = self._ask_groups("Avoidance groups (comma-separated, blank for none): ")
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print(f"Prize added: {prize.name} (quantity {prize.quantity}).")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nLottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) or "-"
            drawer = prize.associated_drawer or "-"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {groups}"
            )

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        try:
            position = int(input("Prize serial number: ").strip())
        except ValueError:
            print("Please enter a valid serial number.")
            return
        groups = self._ask_groups("Avoidance groups (comma-separated, blank to clear): ")
        if self.prize_manager.set_avoid_groups(position - 1, groups):
            print("Avoidance groups updated.")
        else:
            print("Invalid prize serial number.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = input(
            "Enter new sequence as serial numbers separated by spaces (e.g. 2 1 3): "
        ).strip()
        try:
            order = [int(item) for item in raw.split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
            self._show_prizes()
        else:
            print("Invalid sequence. Use each serial number exactly once.")

    # ----- lottery -------------------------------------------------------

    def run_lottery(self) -> None:
        if not self.users:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.lottery_done:
            print("A lottery has already been completed in this session.")
            return

        self.lottery_manager = LotteryManager(self.users)
        self.result_manager = ResultManager()
        self.controller = LotteryController()

        print("\n##### Lottery started #####")
        print("Commands: [Enter] draw next winner | 'pause' | 'terminate' (skip this round)")
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, prize)
        self.lottery_done = True
        print("\nAll rounds completed.")
        self.show_results()

    def _run_round(self, round_no: int, prize) -> None:
        manager = self.lottery_manager
        print(f"\n=== Round {round_no}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {manager.describe_rule(prize)}")
        print(f"Eligible participants: {manager.count_eligible(prize)}")

        self.controller.start_round(prize.name)
        round_winners = []
        while self.controller.current_draw_index < prize.quantity:
            command = self._await_command()
            if command == "terminate":
                print("Round terminated; remaining winners for this prize are skipped.")
                break
            draw_no = self.controller.next_draw()
            print(f"Currently drawing the {ordinal(draw_no)} winner...")
            user = manager.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize; round ends early.")
                break
            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner.user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        manager.finish_round(prize, round_winners)
        self.controller.finish_round()

        print(f"\nRound {round_no} results ({prize.name}):")
        if not round_winners:
            print("  (no winners)")
        for index, user in enumerate(round_winners, start=1):
            print(f"  {index}. {user.name} ({user.department})")

    def _await_command(self) -> str:
        """Wait for operator command before the next draw. Returns 'draw' or 'terminate'."""
        while True:
            raw = input("Press Enter to draw, or type pause / terminate: ").strip().lower()
            if raw == "":
                return "draw"
            if raw == "terminate":
                self.controller.terminate_round()
                return "terminate"
            if raw == "pause":
                self.controller.pause()
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    command = input("> ").strip().lower()
                    if command == "continue":
                        self.controller.resume()
                        print("Lottery resumed.")
                        break
                    if command == "terminate":
                        self.controller.terminate_round()
                        return "terminate"
                    print("Unknown command. Type 'continue' or 'terminate'.")
                continue
            print("Unknown command. Press Enter to draw, or type pause / terminate.")

    # ----- results -------------------------------------------------------

    def show_results(self) -> None:
        if not self.lottery_done:
            print("No lottery results yet.")
            return
        prizes = self.prize_manager.get_prizes()
        by_prize = self.result_manager.get_winners_by_prize(prizes)
        print("\n=== Final Winner List ===")
        for prize in prizes:
            print(f"[{prize.name}]")
            winners = by_prize.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  {winner.draw_order}. {winner.user.name} | "
                    f"{winner.user.department} | {prize.name}"
                )
        answer = input("Export winner list to CSV? (y/n): ").strip().lower()
        if answer == "y":
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)


def main() -> int:
    cli = LotteryCLI()
    try:
        cli.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting...")
    return 0
