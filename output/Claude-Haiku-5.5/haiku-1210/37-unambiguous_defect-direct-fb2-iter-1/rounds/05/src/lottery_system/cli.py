from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def _ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemCLI:
    """Interactive command-line interface for the lottery system."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.session_prizes: list[Prize] = []

    # ------------------------------------------------------------------ main
    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building Smart Lottery System")
        print("=" * 60)
        while True:
            self._print_main_menu()
            choice = input("Select an option: ").strip()
            if choice == "1":
                self.load_participants()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.configure_prizes()
            elif choice == "4":
                self.start_lottery()
            elif choice == "5":
                self.export_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    def _print_main_menu(self) -> None:
        print("\n--- Main Menu ---")
        print("1. Load participant list")
        print("2. View department groups")
        print("3. Configure prizes")
        print("4. Start lottery")
        print("5. Export winner list (txt/CSV)")
        print("0. Exit")

    # ---------------------------------------------------------- participants
    def load_participants(self) -> None:
        print("\n1. Built-in default team building list")
        print("2. Custom txt list (format per line: Name,Department)")
        print("0. Back")
        choice = input("Select a loading mode: ").strip()
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = input("Enter the txt file path: ").strip().strip('"')
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return
        self._review_and_apply_list(users, errors)

    def _review_and_apply_list(self, users: list[User], errors: list[str]) -> None:
        if errors:
            print(f"\nFound {len(errors)} format error(s):")
            for error in errors:
                print(f"  - {error}")

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"\nFound {len(duplicates)} duplicate name(s):")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")

        if errors or duplicates:
            print(
                "\nOptions:\n"
                "  remove    - delete all invalid/duplicate entries and keep valid ones\n"
                "  terminate - cancel this upload and keep the previous list"
            )
            while True:
                choice = input("Your choice: ").strip().lower()
                if choice == "remove":
                    break
                if choice == "terminate":
                    print("Upload terminated. Previous list kept.")
                    return
                print("Please enter 'remove' or 'terminate'.")

        if not valid:
            print("No valid participants available. List not loaded.")
            return

        self.users = valid
        print(f"\nLoaded {len(valid)} participant(s).")
        self.show_groups()

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for index, (group, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {group}: {count} people")
        print(f"Total: {len(self.users)} people in {len(info)} group(s)")

    # ---------------------------------------------------------------- prizes
    def configure_prizes(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            print("1. View prizes")
            print("2. Load default prize library")
            print("3. Add custom prize")
            print("4. Set avoidance groups for a prize")
            print("5. Reorder prizes (lottery sequence)")
            print("6. Remove a prize")
            print("0. Back")
            choice = input("Select an option: ").strip()
            if choice == "1":
                self._print_prizes(self.prize_manager.get_prizes())
            elif choice == "2":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(f"  - {error}")
                else:
                    print("Default prize library loaded.")
            elif choice == "3":
                self._add_custom_prize()
            elif choice == "4":
                self._set_avoid_groups()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "6":
                self._remove_prize()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _print_prizes(self, prizes: list[Prize]) -> None:
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize list (lottery sequence):")
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "-"
            groups = ", ".join(prize.avoid_groups) or "none"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {groups}"
            )

    def _select_groups(self, prompt: str) -> list[str] | None:
        """Ask for group selection by number or name. Returns None on invalid input."""
        groups = list(self.list_manager.get_group_info(self.users).keys()) if self.users else []
        if not groups:
            print("No groups available (load the participant list first).")
            return []
        print("Available groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        text = input(prompt).strip()
        selected: list[str] = []
        for token in text.split(","):
            token = token.strip()
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(groups):
                matched = groups[int(token) - 1]
            else:
                matches = [g for g in groups if g.casefold() == token.casefold()]
                if not matches:
                    print(f"Unknown group: '{token}'")
                    return None
                matched = matches[0]
            if matched not in selected:
                selected.append(matched)
        return selected

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            text = input(prompt).strip()
            if text.isdigit() and int(text) > 0:
                return int(text)
            print("Please enter a positive integer.")

    def _add_custom_prize(self) -> None:
        name = input("Prize name: ").strip()
        if not name:
            print("Prize name cannot be empty.")
            return
        quantity = self._ask_positive_int("Prize quantity: ")
        drawer = input("Associated lottery person (leave blank for none): ").strip() or None
        groups = self._select_groups(
            "Avoidance group numbers/names, comma separated (blank for none): "
        )
        if groups is None:
            print("Prize not added.")
            return
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _choose_prize_position(self, prompt: str) -> int | None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return None
        self._print_prizes(prizes)
        text = input(prompt).strip()
        if not text.isdigit() or not 1 <= int(text) <= len(prizes):
            print("Invalid serial number.")
            return None
        return int(text)

    def _set_avoid_groups(self) -> None:
        position = self._choose_prize_position("Select prize serial number: ")
        if position is None:
            return
        groups = self._select_groups(
            "Avoidance group numbers/names, comma separated (blank for none): "
        )
        if groups is None:
            print("Avoidance groups not changed.")
            return
        if self.prize_manager.set_avoid_groups(position, groups):
            print("Avoidance groups updated.")
        else:
            print("Failed to update avoidance groups.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are needed to reorder.")
            return
        self._print_prizes(prizes)
        text = input("Enter new order as serial numbers, comma separated (e.g. 2,1,3): ")
        try:
            order = [int(token) for token in text.replace(" ", "").split(",") if token]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._print_prizes(self.prize_manager.get_prizes())
        else:
            print("Invalid order: each serial number must appear exactly once.")

    def _remove_prize(self) -> None:
        position = self._choose_prize_position("Select prize serial number to remove: ")
        if position is None:
            return
        if self.prize_manager.remove_prize(position):
            print("Prize removed.")
        else:
            print("Failed to remove prize.")

    # --------------------------------------------------------------- lottery
    def start_lottery(self) -> None:
        if not self.users:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Please configure prizes first.")
            return
        if self.result_manager.get_all_winners():
            answer = input(
                "Existing results will be cleared to start a new session. Continue? (y/n): "
            ).strip().lower()
            if answer != "y":
                return
            self.result_manager = ResultManager()

        lottery = LotteryManager(self.users)
        self.session_prizes = prizes
        print("\n" + "=" * 60)
        print("  Lottery started")
        print("=" * 60)
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, len(prizes), prize, lottery)

        self._print_summary(prizes)
        answer = input("\nExport the winner list now? (y/n): ").strip().lower()
        if answer == "y":
            self.export_results()

    def _run_round(self, index: int, total: int, prize: Prize, lottery: LotteryManager) -> None:
        print("\n" + "-" * 60)
        print(f"Round {index}/{total}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {lottery.describe_rules(prize)}")

        round_winners = []
        for number in range(1, prize.quantity + 1):
            action = self._await_draw_command(number)
            if action == "terminate":
                print("Round terminated. Skipping to the next round.")
                break
            print(f"Currently drawing the {_ordinal(number)} winner...")
            winner = lottery.draw_one(prize)
            if winner is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            self.result_manager.add_winner(winner, prize)
            round_winners.append(winner)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")

        print(f"\nRound results for {prize.name}:")
        if round_winners:
            for position, winner in enumerate(round_winners, start=1):
                print(f"  {position}. {winner.name} ({winner.department})")
        else:
            print("  No winners in this round.")

    def _await_draw_command(self, next_number: int) -> str:
        """Wait for the operator. Returns 'draw' or 'terminate'."""
        paused = False
        while True:
            if paused:
                text = input("[PAUSED] Type 'continue' to resume or 'terminate' to end this round: ")
            else:
                text = input(
                    f"Press Enter to draw winner #{next_number} (or type 'pause' / 'terminate'): "
                )
            command = text.strip().lower()
            if command == "terminate":
                return "terminate"
            if command == "pause":
                if paused:
                    print("Lottery is already paused.")
                else:
                    paused = True
                    print("Lottery paused.")
                continue
            if command == "continue":
                if paused:
                    print("Lottery resumed.")
                return "draw"
            if command == "":
                if paused:
                    print("Lottery is paused. Type 'continue' to resume.")
                    continue
                return "draw"
            print("Unknown command. Use Enter, 'pause', 'continue' or 'terminate'.")

    def _print_summary(self, prizes: list[Prize]) -> None:
        print("\n" + "=" * 60)
        print("  Final winner list (by prize level, high to low)")
        print("=" * 60)
        winners_map = self.result_manager.get_winners_by_prize(prizes)
        if not any(winners_map.values()):
            print("No winners were drawn.")
            return
        for prize_name, winners in winners_map.items():
            if not winners:
                continue
            print(f"\n{prize_name}:")
            for winner in winners:
                print(
                    f"  #{winner.sequence} | Name: {winner.user.name} | "
                    f"Department: {winner.user.department} | Prize: {prize_name}"
                )

    def export_results(self) -> None:
        if not self.session_prizes:
            print("No lottery session has been run yet. Nothing to export.")
            return
        _, message = self.result_manager.export_to_csv(self.session_prizes)
        print(message)


def main() -> None:
    try:
        LotterySystemCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the lottery system.")
