"""Command-line interface controlling the whole lottery process."""

from lottery_system.models import CHENG_RU_GROUP, DRAWERS, LI_BIN, MA_JIAQI
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

SEPARATOR = "=" * 64


def ordinal(number):
    """Return an English ordinal string such as 1st, 2nd, 11th."""
    if 11 <= number % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def describe_rules(prize):
    """Build a human readable description of the rules applying to a prize."""
    rules = []
    drawer = prize.associated_drawer
    if drawer:
        rules.append(f"Lottery person: {drawer}")
    rules.append("previous winners are excluded")
    if drawer == LI_BIN:
        rules.append("special rule: avoidance groups are NOT applied")
    elif prize.avoid_groups:
        rules.append(
            "avoidance groups (" + ", ".join(prize.avoid_groups)
            + ") are drawn only after other members"
        )
    if drawer == MA_JIAQI:
        rules.append(
            "Cheng Ru group protection applies if the last two Chen Qixian/Jin Duo "
            "rounds had no Cheng Ru group winners"
        )
    return "; ".join(rules)


class LotteryCLI:
    """Interactive command-line controller."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users = []
        self.lottery = None

    # ----- helpers -------------------------------------------------------

    def ask(self, prompt):
        return input(prompt).strip()

    @staticmethod
    def _show_errors(errors):
        for error in errors:
            print("  - " + error)

    def _available_groups(self):
        return sorted({user.department for user in self.users})

    # ----- main flow -----------------------------------------------------

    def run(self):
        print(SEPARATOR)
        print("Company Team Building - Smart Lottery System")
        print(SEPARATOR)

        if not self.setup_list():
            print("Goodbye.")
            return
        self.show_groups()

        if not self.setup_prizes():
            print("Goodbye.")
            return

        self.run_lottery()

        prizes = self.prize_manager.get_prizes()
        self.show_summary(prizes)

        choice = self.ask("Export the winner list to a txt file? (y/n): ").lower()
        if choice in ("y", "yes"):
            success, message = self.result_manager.export_to_csv(prizes)
            print(message if success else message)

    # ----- list setup ----------------------------------------------------

    def setup_list(self):
        while True:
            print("\n[Step 1] Participant list")
            print("  1. Load built-in default team building list")
            print("  2. Upload custom txt list")
            print("  0. Exit")
            choice = self.ask("Select an option: ")
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
                self._show_errors(errors)
                self.users = users
                print(f"Loaded {len(users)} default participants.")
                return True
            if choice == "2":
                if self._load_custom_list():
                    return True
            elif choice == "0":
                return False
            else:
                print("Invalid option, please try again.")

    def _load_custom_list(self):
        path = self.ask("Enter txt file path (each line: Name,Department Group): ")
        path = path.strip("\"' ")
        users, errors = self.list_manager.load_custom_list(path)
        valid, duplicates = self.list_manager.validate_users(users)

        issues = list(errors)
        issues.extend(
            f"Duplicate entry: '{user.name}' ({user.department}) appears more than once"
            for user in duplicates
        )

        if issues:
            print("Validation found the following problems:")
            self._show_errors(issues)
            print("Type 'remove' to remove the invalid data and continue, "
                  "or 'abort' to terminate the upload.")
            while True:
                command = self.ask("Your choice (remove/abort): ").lower()
                if command == "remove":
                    break
                if command == "abort":
                    print("Upload terminated.")
                    return False
                print("Please type 'remove' or 'abort'.")

        if not valid:
            print("No valid participants found.")
            return False

        self.users = valid
        print(f"Loaded {len(valid)} participants.")
        return True

    def show_groups(self):
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for department, count in info.items():
            print(f"  {department}: {count} people")
        print(f"Total participants: {len(self.users)}")

    # ----- prize setup ---------------------------------------------------

    def setup_prizes(self):
        while True:
            print("\n[Step 2] Prize configuration")
            print("  1. Load preset prize library")
            print("  2. Add custom prize")
            print("  3. Set avoidance groups for a prize")
            print("  4. View prizes")
            print("  5. Reorder lottery sequence")
            print("  6. Start lottery")
            print("  0. Exit")
            choice = self.ask("Select an option: ")

            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                self._show_errors(errors)
                print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._configure_avoid_groups()
            elif choice == "4":
                self._show_prizes()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "6":
                if not self.prize_manager.get_prizes():
                    print("Please add at least one prize first.")
                    continue
                return True
            elif choice == "0":
                return False
            else:
                print("Invalid option, please try again.")

    def _add_custom_prize(self):
        name = self.ask("Prize name: ")
        quantity_text = self.ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be a whole number.")
            return

        groups_available = self._available_groups()
        if groups_available:
            print("Available department groups: " + ", ".join(groups_available))
        groups_text = self.ask("Avoidance groups (comma-separated, blank for none): ")
        groups = [group.strip() for group in groups_text.split(",") if group.strip()]

        print("Associated lottery person:")
        print("  0. None")
        for index, drawer in enumerate(DRAWERS, start=1):
            print(f"  {index}. {drawer}")
        drawer_text = self.ask("Select (0-%d): " % len(DRAWERS))
        try:
            drawer_index = int(drawer_text)
        except ValueError:
            print("Invalid lottery person selection.")
            return
        if drawer_index == 0:
            drawer = None
        elif 1 <= drawer_index <= len(DRAWERS):
            drawer = DRAWERS[drawer_index - 1]
        else:
            print("Invalid lottery person selection.")
            return

        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _show_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nCurrent lottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) or "None"
            drawer = prize.associated_drawer or "None"
            print(f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                  f"Lottery person: {drawer} | Avoidance groups: {groups}")

    def _configure_avoid_groups(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        index_text = self.ask("Select prize serial number: ")
        try:
            index = int(index_text)
        except ValueError:
            print("Invalid serial number.")
            return
        if not 1 <= index <= len(prizes):
            print("Invalid serial number.")
            return
        groups_available = self._available_groups()
        if groups_available:
            print("Available department groups: " + ", ".join(groups_available))
        groups_text = self.ask("Avoidance groups (comma-separated, blank to clear): ")
        groups = [group.strip() for group in groups_text.split(",") if group.strip()]
        prize = prizes[index - 1]
        if self.prize_manager.set_avoid_groups(prize.name, groups):
            print(f"Avoidance groups for '{prize.name}' updated.")
        else:
            print("Prize not found.")

    def _reorder_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = self.ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in text.split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
            self._show_prizes()
        else:
            print("Invalid order. Each serial number must appear exactly once.")

    # ----- lottery -------------------------------------------------------

    def run_lottery(self):
        prizes = self.prize_manager.get_prizes()
        self.lottery = LotteryManager(self.users)
        print("\n" + SEPARATOR)
        print("Lottery started!")
        print(SEPARATOR)
        for index, prize in enumerate(prizes, start=1):
            self.run_round(index, prize)
        print("\nAll lottery rounds completed.")

    def run_round(self, round_no, prize):
        print("\n" + SEPARATOR)
        print(f"Round {round_no}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {describe_rules(prize)}")
        print(SEPARATOR)

        self.lottery.start_round(prize)
        drawn = 0
        paused = False

        while drawn < prize.quantity:
            if paused:
                command = self.ask(
                    "[PAUSED] Type 'continue' to resume or 'terminate' to end this round: "
                ).lower()
                if command == "continue":
                    paused = False
                    print("Lottery resumed.")
                elif command == "terminate":
                    print("Round terminated by operator.")
                    break
                else:
                    print("Lottery is paused.")
                continue

            position = drawn + 1
            command = self.ask(
                f"Currently drawing the {ordinal(position)} winner. "
                "Press Enter to draw, or type 'pause' / 'terminate': "
            ).lower()
            if command == "pause":
                paused = True
                print("Lottery paused.")
                continue
            if command == "terminate":
                print("Round terminated by operator.")
                break
            if command not in ("", "continue"):
                print("Unknown command.")
                continue

            print(f"Currently drawing the {ordinal(position)} winner...")
            winner = self.lottery.draw_one(prize)
            if winner is None:
                print("No eligible participants left for this prize.")
                break
            self.result_manager.add_winner(winner, prize)
            drawn += 1
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")

        round_winners = self.lottery.end_round(prize)
        print(f"\nRound {round_no} results (winning order):")
        if not round_winners:
            print("  No winners in this round.")
        for position, user in enumerate(round_winners, start=1):
            print(f"  {position}. {user.name} ({user.department})")

    # ----- summary -------------------------------------------------------

    def show_summary(self, prizes):
        print("\n" + SEPARATOR)
        print("Final Winner List (by prize level, high to low)")
        print(SEPARATOR)
        winners_by_prize = self.result_manager.get_winners_by_prize(prizes)
        if not any(winners_by_prize.values()):
            print("No winners recorded.")
            return
        for prize_name, winners in winners_by_prize.items():
            if not winners:
                continue
            print(f"\n{prize_name}:")
            for position, winner in enumerate(winners, start=1):
                print(f"  {position}. {winner.user.name} ({winner.user.department}) - "
                      f"{winner.win_time.strftime('%Y-%m-%d %H:%M:%S')}")


def main():
    """Entry point for the lottery command-line program."""
    try:
        LotteryCLI().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExited.")


if __name__ == "__main__":
    main()
