"""Command-line interaction for the lottery system."""

from lottery_system.models import CHEN_QIXIAN, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


DRAWER_OPTIONS = [None, CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN]

MAIN_MENU = """
========== Team Building Smart Lottery ==========
1. Load built-in default list
2. Upload custom txt list
3. View department groups
4. Configure prizes
5. Start lottery
6. Export results
0. Exit
=================================================
"""

PRIZE_MENU = """
---------- Prize Configuration ----------
1. View prize list
2. Load preset prizes
3. Add custom prize
4. Change lottery round order
0. Back to main menu
-----------------------------------------
"""


def ordinal(number: int) -> str:
    """Return the English ordinal form of a positive integer, e.g. 1st, 2nd, 11th."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryCLI:
    """Interactive command-line application."""

    def __init__(self, input_func=input, output_func=print) -> None:
        self._input = input_func
        self._output = output_func
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.lottery_manager = None
        self.users = []
        self.list_loaded = False
        self.list_source = None
        self.lottery_done = False

    # ------------------------------------------------------------------ helpers
    def _print(self, message: str = "") -> None:
        self._output(message)

    def _prompt(self, text: str) -> str:
        return self._input(text).strip()

    def _read_int(self, text: str, minimum=None, maximum=None) -> int:
        while True:
            raw = self._prompt(text)
            try:
                value = int(raw)
            except ValueError:
                self._print("Please enter a valid integer.")
                continue
            if minimum is not None and value < minimum:
                self._print(f"Value must be at least {minimum}.")
                continue
            if maximum is not None and value > maximum:
                self._print(f"Value must be at most {maximum}.")
                continue
            return value

    def _set_users(self, users, source: str) -> None:
        self.users = list(users)
        self.list_loaded = True
        self.list_source = source
        self.lottery_manager = None
        self.lottery_done = False
        self._print(f"Participant list loaded: {len(self.users)} participants ({source}).")

    # --------------------------------------------------------------- main loop
    def run(self) -> None:
        self._print("Welcome to the Team Building Smart Lottery System.")
        while True:
            self._print(MAIN_MENU)
            choice = self._prompt("Select an option: ")
            if choice == "1":
                self._load_default_list()
            elif choice == "2":
                self._upload_custom_list()
            elif choice == "3":
                self._show_groups()
            elif choice == "4":
                self._configure_prizes()
            elif choice == "5":
                self._start_lottery()
            elif choice == "6":
                self._export_results()
            elif choice == "0":
                self._print("Goodbye!")
                return
            else:
                self._print("Invalid option, please try again.")

    # ------------------------------------------------------------ list module
    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        for error in errors:
            self._print(error)
        valid, duplicates = self.list_manager.validate_users(users)
        for duplicate in duplicates:
            self._print(f"Duplicate name ignored: {duplicate.name} ({duplicate.department})")
        self._set_users(valid, "BUILT_IN")

    def _upload_custom_list(self) -> None:
        path = self._prompt("Enter the path of the txt file (format: Name,Department Group): ")
        path = path.strip("\"'")
        if not path:
            self._print("No path entered. Upload cancelled.")
            return

        users, errors = self.list_manager.load_custom_list(path)
        valid, duplicates = self.list_manager.validate_users(users)

        if not errors and not duplicates:
            self._set_users(valid, "CUSTOM_TXT")
            return

        self._print("Validation found problems in the uploaded list:")
        for error in errors:
            self._print(f"  - {error}")
        for duplicate in duplicates:
            self._print(f"  - Duplicate Name: {duplicate.name} ({duplicate.department})")

        if not valid:
            self._print("No valid entries remain. Upload cancelled.")
            return

        action = self._prompt(
            "Enter 'r' to remove invalid data and keep valid entries, "
            "or 't' to terminate the upload: "
        ).lower()
        if action == "r":
            self._set_users(valid, "CUSTOM_TXT")
            self._print(f"Removed {len(errors) + len(duplicates)} invalid entries.")
        else:
            self._print("Upload terminated. The previous list is unchanged.")

    def _show_groups(self) -> None:
        if not self.list_loaded or not self.users:
            self._print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._print("Department groups:")
        for department, count in info.items():
            self._print(f"  {department}: {count} people")
        self._print(f"Total: {len(info)} groups, {len(self.users)} people.")

    # ----------------------------------------------------------- prize module
    def _configure_prizes(self) -> None:
        while True:
            self._print(PRIZE_MENU)
            choice = self._prompt("Select an option: ")
            if choice == "1":
                self._view_prizes()
            elif choice == "2":
                self._load_preset_prizes()
            elif choice == "3":
                self._add_custom_prize()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                self._print("Invalid option, please try again.")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        self._print("Prize list (lottery round order):")
        for index, prize in enumerate(prizes, 1):
            drawer = prize.associated_drawer or "None"
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            self._print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoidance groups: {groups}"
            )

    def _load_preset_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        for error in errors:
            self._print(error)
        self._print("Preset prizes loaded.")
        self._view_prizes()

    def _add_custom_prize(self) -> None:
        name = self._prompt("Prize name: ")
        if not name:
            self._print("Prize name must not be empty.")
            return
        if any(prize.name == name for prize in self.prize_manager.get_prizes()):
            self._print(f"Prize '{name}' already exists.")
            return

        quantity = self._read_int("Quantity: ", minimum=1)

        self._print("Associated lottery person:")
        for index, option in enumerate(DRAWER_OPTIONS):
            self._print(f"  {index}. {option if option else 'None'}")
        drawer_index = self._read_int("Select lottery person number: ", 0, len(DRAWER_OPTIONS) - 1)
        drawer = DRAWER_OPTIONS[drawer_index]

        if self.list_loaded and self.users:
            known_groups = list(self.list_manager.get_group_info(self.users).keys())
            self._print("Available department groups: " + ", ".join(known_groups))
        avoid_text = self._prompt("Avoidance groups (comma separated, blank for none): ")
        groups = [group.strip() for group in avoid_text.split(",") if group.strip()]
        if self.list_loaded and self.users:
            known = set(self.list_manager.get_group_info(self.users).keys())
            for group in groups:
                if group not in known:
                    self._print(f"Warning: group '{group}' does not exist in the current list.")

        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            self._print(f"Could not add prize: {exc}")
            return
        self._print(f"Prize '{name}' added.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes to reorder.")
            return
        self._view_prizes()
        raw = self._prompt(
            "Enter the new order as serial numbers separated by spaces (e.g. 3 1 2): "
        )
        try:
            order = [int(item) for item in raw.split()]
        except ValueError:
            self._print("Invalid input: serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._print("Lottery round order updated.")
            self._view_prizes()
        else:
            self._print(
                f"Invalid order. Please enter every serial number from 1 to {len(prizes)} exactly once."
            )

    # ------------------------------------------------------- lottery process
    def _start_lottery(self) -> None:
        if not self.list_loaded or not self.users:
            self._print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured. Please configure prizes first.")
            return

        self.result_manager = ResultManager()
        self.lottery_manager = LotteryManager(self.users)
        self.lottery_done = False

        self._print("")
        self._print("The lottery starts now!")
        self._print("Commands during draws: [Enter] draw next | 'pause' | 'terminate' (skip round)")

        for round_number, prize in enumerate(prizes, 1):
            self._print("")
            self._print(f"===== Round {round_number}/{len(prizes)}: {prize.name} =====")
            self._print(f"Quantity: {prize.quantity}")
            for rule in self.lottery_manager.describe_rules(prize):
                self._print(f"  * {rule}")

            round_results, status = self._run_round(prize)

            self._print(f"Round {round_number} {status.lower()}. Winners in this round (winning order):")
            if round_results:
                for record in round_results:
                    self._print(
                        f"  {record.sequence_in_prize}. {record.user.name} ({record.user.department})"
                    )
            else:
                self._print("  (no winners)")

        self.lottery_done = True
        self._print("")
        self._print("All rounds completed.")
        self._print_final_summary(prizes)

    def _run_round(self, prize) -> tuple[list, str]:
        """Run one prize round. Returns (round winner records, status)."""
        round_results = []
        if prize.quantity <= 0:
            self._print("No winners to draw for this prize.")
            return round_results, "COMPLETED"

        drawn = 0
        while drawn < prize.quantity:
            command = self._prompt("[Enter]=draw next | pause | terminate > ").lower()

            if command == "pause":
                if not self._handle_pause():
                    self._print("Round terminated by operator. Skipping remaining draws.")
                    return round_results, "TERMINATED"
                continue

            if command == "terminate":
                self._print("Round terminated by operator. Skipping remaining draws.")
                return round_results, "TERMINATED"

            if command == "continue":
                self._print("The lottery is not paused.")
                continue

            if command:
                self._print("Unknown command. Press Enter to draw, or type 'pause' or 'terminate'.")
                continue

            self._print(f"Currently drawing the {ordinal(drawn + 1)} winner...")
            winner = self.lottery_manager.draw_one(prize)
            if winner is None:
                self._print("No eligible participants remain for this prize. Round ends early.")
                return round_results, "COMPLETED"

            record = self.result_manager.add_winner(winner, prize)
            round_results.append(record)
            drawn += 1
            self._print(
                f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}"
            )

        return round_results, "COMPLETED"

    def _handle_pause(self) -> bool:
        """Block until 'continue' (returns True) or 'terminate' (returns False)."""
        self._print("Lottery PAUSED. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = self._prompt("paused > ").lower()
            if command == "continue":
                self._print("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            self._print("Please type 'continue' or 'terminate'.")

    def _print_final_summary(self, prizes) -> None:
        ordered = sorted(prizes, key=lambda prize: -prize.level)
        winners_by_prize = self.result_manager.get_winners_by_prize(ordered)
        self._print("")
        self._print("================ Winner List ================")
        for prize_name, winners in winners_by_prize.items():
            self._print(f"[{prize_name}] ({len(winners)} winner(s))")
            if not winners:
                self._print("  (no winners)")
            for winner in winners:
                self._print(
                    f"  {winner.sequence_in_prize}. {winner.user.name} ({winner.user.department})"
                )
        self._print("=============================================")

    # ------------------------------------------------------------- export
    def _export_results(self) -> None:
        if self.lottery_manager is None or not self.lottery_done:
            if not self.result_manager.get_all_winners():
                self._print("No lottery results to export yet.")
                return
        prizes = self.prize_manager.get_prizes()
        success, message = self.result_manager.export_to_csv(prizes)
        self._print(message)


def main() -> None:
    """Start the interactive lottery application."""
    app = LotteryCLI()
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting lottery system.")
