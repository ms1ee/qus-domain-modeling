"""Command-line interface for the lottery process."""

from lottery_system.constants import KNOWN_DRAWERS, LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager


def ordinal(number):
    """Return the English ordinal for a positive integer, e.g. 1st, 2nd, 11th."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def describe_rule(prize):
    """Return a human readable description of the rules of a prize round."""
    parts = ["exclude previous winners"]
    if prize.associated_drawer == LI_BIN:
        parts.append("special rule: avoidance groups not applied")
    elif prize.avoid_groups:
        parts.append(f"avoid groups: {', '.join(prize.avoid_groups)}")
    if prize.associated_drawer:
        parts.append(f"lottery person: {prize.associated_drawer}")
    if prize.associated_drawer == MA_JIAQI:
        parts.append(
            "fallback: Cheng Ru Group protection if Chen Qixian and Jin Duo rounds "
            "had no Cheng Ru Group winners"
        )
    return "; ".join(parts)


def prompt(text):
    """Read a stripped line from standard input."""
    return input(text).strip()


class LotterySystemCLI:
    """Interactive command-line controller."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ main loop

    def run(self):
        print("=" * 60)
        print("Company Team Building Smart Lottery System")
        print("=" * 60)
        while True:
            self._print_main_menu()
            choice = prompt("Select an option: ")
            if choice == "1":
                self._load_list_menu()
            elif choice == "2":
                self._show_groups()
            elif choice == "3":
                self._prize_menu()
            elif choice == "4":
                self._start_lottery()
            elif choice == "5":
                self._show_current_winners()
            elif choice == "6":
                self._export()
            elif choice == "0":
                print("Goodbye.")
                break
            else:
                print("Invalid option, please try again.")

    def _print_main_menu(self):
        print("\n--- Main Menu ---")
        print("1. Load participant list")
        print("2. View department groups")
        print("3. Prize configuration")
        print("4. Start lottery")
        print("5. View current winners")
        print("6. Export winner list (txt/CSV)")
        print("0. Exit")

    # ------------------------------------------------------------ list management

    def _load_list_menu(self):
        print("\n1. Load built-in default list")
        print("2. Upload custom txt list (each line: Name,Department Group)")
        choice = prompt("Select: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = prompt("Enter txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Cancelled.")
            return
        self._finalize_list(users, errors)

    def _finalize_list(self, users, errors):
        """Verify a loaded list, let the operator decide on problems, and apply it."""
        if errors:
            print("The following problems were found:")
            for error in errors:
                print(f"  {error}")
            choice = prompt("Type 'r' to remove invalid data and continue, or 't' to terminate the upload: ")
            if choice.lower() != "r":
                print("Upload terminated. Previous list kept.")
                return False

        valid_users, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names found (later occurrences):")
            for user in duplicates:
                print(f"  Duplicate Name: {user.name} ({user.department})")
            choice = prompt("Type 'r' to remove duplicates and continue, or 't' to terminate the upload: ")
            if choice.lower() != "r":
                print("Upload terminated. Previous list kept.")
                return False

        if not valid_users:
            print("No valid users to load. Previous list kept.")
            return False

        self.users = valid_users
        self.lottery = None
        print(f"Loaded {len(valid_users)} participants.")
        self._show_groups()
        return True

    def _show_groups(self):
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for department, count in info.items():
            print(f"  {department}: {count} people")

    # ------------------------------------------------------------- prize config

    def _prize_menu(self):
        while True:
            print("\n--- Prize Configuration ---")
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. View prizes")
            print("4. Reorder prizes")
            print("0. Back")
            choice = prompt("Select: ")
            if choice == "1":
                self._load_default_prizes()
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._show_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _load_default_prizes(self):
        errors = self.prize_manager.load_default_prizes()
        for error in errors:
            print(error)
        print("Preset prizes loaded.")
        self._show_prizes()

    def _add_custom_prize(self):
        name = prompt("Prize name: ")
        quantity_text = prompt("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return

        if self.users:
            available = ", ".join(self.list_manager.get_group_info(self.users).keys())
            print(f"Available groups: {available}")
        groups_text = prompt("Avoid groups (comma separated, blank for none): ")
        avoid_groups = [group.strip() for group in groups_text.split(",") if group.strip()]

        print(f"Lottery person options: {', '.join(KNOWN_DRAWERS)}")
        drawer = prompt("Associated lottery person (blank for none): ")

        try:
            prize = self.prize_manager.add_prize(name, quantity, avoid_groups, drawer or None)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize added: {prize.name}")

    def _show_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize sequence:")
        for position, prize in enumerate(prizes, start=1):
            print(f"  {position}. {prize.name} | quantity: {prize.quantity} | "
                  f"lottery person: {prize.associated_drawer or '-'} | "
                  f"avoid groups: {', '.join(prize.avoid_groups) or '-'}")

    def _reorder_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = prompt("Enter the new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(part) for part in text.split()]
        except ValueError:
            print("Invalid input: please enter integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._show_prizes()
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # ---------------------------------------------------------- lottery process

    def _start_lottery(self):
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return

        self.lottery = LotteryManager(self.users)
        print("\nLottery started.")
        print("Commands: Enter = draw next | pause | continue | terminate (end current round)")

        for round_no, prize in enumerate(prizes, start=1):
            print(f"\n=== Round {round_no}: {prize.name} ===")
            print(f"Quantity: {prize.quantity} | Rule: {describe_rule(prize)}")
            winners = self.lottery.run_round(
                prize,
                before_draw=self._make_before_draw(prize),
                on_winner=self._on_winner,
            )
            self._print_round_results(winners)

        print("\n=== Lottery finished ===")
        self._show_summary(prizes)

    def _make_before_draw(self, prize):
        """Build the per-round control callback implementing pause / continue / terminate."""
        state = {"paused": False}

        def before_draw(index, _prize):
            if not self.lottery._get_eligible_pool(prize):
                print("No eligible candidates remain for this prize.")
                return False
            print(f"Currently drawing the {ordinal(index)} winner...")
            while True:
                if state["paused"]:
                    command = prompt("[PAUSED] Type 'continue' to resume or 'terminate' to end this round: ").lower()
                    if command == "continue":
                        state["paused"] = False
                        print("Lottery resumed.")
                        return True
                    if command == "terminate":
                        print("Current round terminated.")
                        return False
                    print("Lottery is paused. Type 'continue' or 'terminate'.")
                else:
                    command = prompt("Press Enter to draw, or type pause / terminate: ").lower()
                    if command == "":
                        return True
                    if command == "pause":
                        state["paused"] = True
                        print("Lottery paused.")
                    elif command == "terminate":
                        print("Current round terminated.")
                        return False
                    elif command == "continue":
                        print("Lottery is not paused.")
                    else:
                        print("Unknown command.")

        return before_draw

    def _on_winner(self, user, _index, prize):
        print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

    def _print_round_results(self, winners):
        if not winners:
            print("No winners in this round.")
            return
        print("Round results (winning order):")
        for position, user in enumerate(winners, start=1):
            print(f"  {position}. {user.name} ({user.department})")

    # ------------------------------------------------------------------ results

    def _show_current_winners(self):
        if self.lottery is None:
            print("No lottery has been run yet.")
            return
        self._show_summary(self.prize_manager.get_prizes())

    def _show_summary(self, prizes):
        if self.lottery is None:
            print("No lottery has been run yet.")
            return
        grouped = self.lottery.result_manager.get_winners_by_prize(prizes)
        total = 0
        print("\n--- Winner List ---")
        for prize in prizes:
            winners = grouped.get(prize.name, [])
            print(f"{prize.name}:")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                total += 1
                print(f"  {winner.user.name} | {winner.user.department} | {winner.prize_name}")
        print(f"Total winners: {total}")

    def _export(self):
        if self.lottery is None:
            print("No lottery results to export. Run the lottery first.")
            return
        _success, message = self.lottery.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main():
    """Start the interactive lottery system."""
    cli = LotterySystemCLI()
    try:
        cli.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting lottery system.")
