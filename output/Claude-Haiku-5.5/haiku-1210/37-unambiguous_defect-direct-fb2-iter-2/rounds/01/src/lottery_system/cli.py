"""Command-line interface for the lottery system."""

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotterySystemCLI:
    """Interactive command-line application."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.results = ResultManager()
        self.lottery: LotteryManager | None = None
        self.lottery_done = False

    # ------------------------------------------------------------------ menu
    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building Smart Lottery System")
        print("=" * 60)
        actions = {
            "1": self._load_default_list,
            "2": self._upload_custom_list,
            "3": self._show_groups,
            "4": self._load_preset_prizes,
            "5": self._add_custom_prize,
            "6": self._view_prizes,
            "7": self._reorder_prizes,
            "8": self._start_lottery,
            "9": self._show_results,
            "10": self._export_results,
        }
        while True:
            self._print_menu()
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye!")
                break
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            action()

    @staticmethod
    def _print_menu() -> None:
        print("\n----- Main Menu -----")
        print(" 1. Load built-in default team list")
        print(" 2. Upload custom txt list")
        print(" 3. View department groups and member counts")
        print(" 4. Load preset prize library")
        print(" 5. Add custom prize")
        print(" 6. View prize list")
        print(" 7. Reorder prizes (lottery sequence)")
        print(" 8. Start lottery")
        print(" 9. Show winner list")
        print("10. Export winner list to txt")
        print(" 0. Exit")

    # ------------------------------------------------------------ list module
    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        for error in errors:
            print(error)
        self.users = users
        print(f"Loaded {len(users)} participants from the built-in list.")
        self._show_groups()

    def _upload_custom_list(self) -> None:
        path = input("Enter the path of the txt file: ").strip()
        users, errors = self.list_manager.load_custom_list(path)

        if any(error.startswith("File Error") for error in errors):
            for error in errors:
                print(error)
            return

        for error in errors:
            print(error)

        valid, duplicates = self.list_manager.validate_users(users)
        for dup in duplicates:
            print(f"Duplicate Error: '{dup.name}' ({dup.department}) appears more than once.")

        if errors or duplicates:
            choice = input(
                "Enter 'r' to remove invalid/duplicate entries and continue, "
                "or 't' to terminate the upload: "
            ).strip().casefold()
            if choice != "r":
                print("Upload terminated. The current list is unchanged.")
                return

        if not valid:
            print("No valid entries found. The current list is unchanged.")
            return

        self.users = valid
        print(f"Loaded {len(valid)} valid participants from '{path}'.")
        self._show_groups()

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for index, (department, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {department}: {count} people")

    # ----------------------------------------------------------- prize module
    def _load_preset_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        for error in errors:
            print(f"Error: {error}")
        print("Preset prize library loaded.")
        self._view_prizes()

    def _add_custom_prize(self) -> None:
        name = input("Prize name: ").strip()
        try:
            quantity = int(input("Quantity: ").strip())
        except ValueError:
            print("Error: quantity must be an integer.")
            return

        drawer = input("Associated lottery person (leave blank for none): ").strip() or None

        groups: list[str] = []
        if self.users:
            info = self.list_manager.get_group_info(self.users)
            group_names = list(info.keys())
            print("Available groups:")
            for index, department in enumerate(group_names, start=1):
                print(f"  {index}. {department}")
        else:
            group_names = []
            print("No participant list loaded; group names will be entered directly.")

        raw_groups = input(
            "Avoid groups (comma-separated names or numbers, blank for none): "
        ).strip()
        if raw_groups:
            for token in raw_groups.split(","):
                token = token.strip()
                if not token:
                    continue
                if token.isdigit() and 1 <= int(token) <= len(group_names):
                    groups.append(group_names[int(token) - 1])
                else:
                    groups.append(token)

        try:
            self.prize_manager.add_prize(
                name=name,
                quantity=quantity,
                avoid_groups=groups,
                associated_drawer=drawer,
            )
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print(f"Prize '{name}' added.")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Prize list (lottery sequence):")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Avoid groups: {avoid} | Lottery person: {drawer}"
            )

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._view_prizes()
        raw = input(
            f"Enter the new order as serial numbers (1-{len(prizes)}) separated by spaces: "
        ).strip()
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            print("Error: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._view_prizes()
        else:
            print("Error: invalid order. Each serial number must appear exactly once.")

    # -------------------------------------------------------- lottery control
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return
        if self.lottery_done:
            print("A previous lottery exists; its results will be replaced.")

        self.results = ResultManager()
        self.lottery = LotteryManager(self.users)
        print("\nLottery started. Type 'pause' to interrupt, 'continue' to resume, "
              "'terminate' to skip the current round.")

        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, prize)

        self.lottery_done = True
        print("\nAll rounds completed.")
        self._show_results()

    def _run_round(self, round_no: int, prize: Prize) -> None:
        assert self.lottery is not None
        print(f"\n===== Round {round_no}: {prize.name} | Quantity: {prize.quantity} =====")
        print("Rules: " + self.lottery.rule_description(prize))

        round_winners: list[User] = []
        for index in range(1, prize.quantity + 1):
            if not self._wait_for_draw(index, prize.quantity):
                print("Current round terminated. Moving on to the next round.")
                break

            winner = self.lottery.draw(prize)
            if winner is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break

            self.results.add_winner(winner, prize)
            round_winners.append(winner)
            print(f"Currently drawn: winner {index}/{prize.quantity}")
            print(
                f"Congratulations {winner.name} ({winner.department}) "
                f"for winning {prize.name}!"
            )

        if round_winners:
            print(f"\nRound {round_no} results ({prize.name}):")
            for order, user in enumerate(round_winners, start=1):
                print(f"  {order}. {user.name} ({user.department})")
        else:
            print(f"\nRound {round_no} has no winners.")

    def _wait_for_draw(self, index: int, total: int) -> bool:
        """Handle the pause/continue/terminate controls before a draw.

        Returns True when the draw should proceed, False when the round is terminated.
        """
        while True:
            command = input(
                f"Currently drawing the {_ordinal(index)} winner ({index}/{total}) - "
                "press Enter to draw, or type 'pause' / 'terminate': "
            ).strip().casefold()

            if command == "":
                return True
            if command == "terminate":
                return False
            if command == "pause":
                print("Lottery paused.")
                while True:
                    resume = input("Type 'continue' to resume or 'terminate' to end this round: ")
                    resume = resume.strip().casefold()
                    if resume == "continue":
                        print("Lottery resumed.")
                        break
                    if resume == "terminate":
                        return False
                    print("Unknown command.")
                continue
            print("Unknown command.")

    # ---------------------------------------------------------------- results
    def _show_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        grouped = self.results.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            print("No winners yet.")
            return
        print("\n===== Winner List =====")
        for prize_name, winners in grouped.items():
            if not winners:
                continue
            print(f"\n{prize_name}:")
            for order, winner in enumerate(winners, start=1):
                print(f"  {order}. {winner.user.name} ({winner.user.department})")

    def _export_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        _, message = self.results.export_to_csv(prizes)
        print(message)


def main() -> None:
    try:
        LotterySystemCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting lottery system.")
