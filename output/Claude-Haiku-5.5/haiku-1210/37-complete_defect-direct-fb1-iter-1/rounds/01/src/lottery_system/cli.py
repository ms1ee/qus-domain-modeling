from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemCLI:
    """Command-line interface controlling the whole lottery workflow."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self.results: ResultManager | None = None
        self.lottery_prizes: list[Prize] = []

    # ------------------------------------------------------------------ helpers
    def _ask(self, prompt: str) -> str:
        return input(prompt).strip()

    # --------------------------------------------------------------- main loop
    def run(self) -> None:
        print("=== Company Team Building Smart Lottery System ===")
        try:
            while True:
                self._print_main_menu()
                choice = self._ask("Select an option: ")
                if choice == "1":
                    self._load_list()
                elif choice == "2":
                    self._view_list()
                elif choice == "3":
                    self._prize_menu()
                elif choice == "4":
                    self._start_lottery()
                elif choice == "5":
                    self._view_results()
                elif choice == "6":
                    self._export_results()
                elif choice == "0":
                    print("Goodbye!")
                    break
                else:
                    print("Invalid option, please try again.")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting system.")

    def _print_main_menu(self) -> None:
        print("\n========== Main Menu ==========")
        print("1. Load participant list")
        print("2. View participant list and department groups")
        print("3. Prize configuration")
        print("4. Start lottery")
        print("5. View results")
        print("6. Export results to file")
        print("0. Exit")

    # ------------------------------------------------------------- list module
    def _load_list(self) -> None:
        print("\n1. Load built-in default list")
        print("2. Upload custom txt list (format: Name,Department Group per line)")
        print("0. Back")
        choice = self._ask("Select: ")

        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter the txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        valid, duplicates = self.list_manager.validate_users(users)
        issues = list(errors)
        issues.extend(
            f"Duplicate Name: '{user.name}' ({user.department}) is ignored, name already exists"
            for user in duplicates
        )

        if issues:
            print("Problems found in the list:")
            for issue in issues:
                print(f"  - {issue}")
            print("1. Remove invalid data and continue")
            print("2. Terminate upload")
            if self._ask("Select: ") != "1":
                print("Upload terminated. Current list unchanged.")
                return

        if not valid:
            print("No valid users loaded. Current list unchanged.")
            return

        self.users = valid
        print(f"Loaded {len(valid)} participants.")

    def _view_list(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        print(f"\nParticipants ({len(self.users)}):")
        for index, user in enumerate(self.users, 1):
            print(f"  {index}. {user.name} - {user.department}")
        print("\nDepartment groups:")
        for department, count in self.list_manager.get_group_info(self.users).items():
            print(f"  {department}: {count} people")

    # ------------------------------------------------------------ prize module
    def _prize_menu(self) -> None:
        while True:
            print("\n----- Prize Configuration -----")
            print("1. Load preset prizes")
            print("2. Add custom prize")
            print("3. View prizes")
            print("4. Reorder lottery rounds")
            print("0. Back")
            choice = self._ask("Select: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(error)
                print("Preset prizes loaded.")
            elif choice == "2":
                self._add_prize()
            elif choice == "3":
                self._view_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _format_prize(self, index: int, prize: Prize) -> str:
        drawer = prize.associated_drawer or "none"
        avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
        return (
            f"{index}. {prize.name} | Quantity: {prize.quantity} | "
            f"Lottery person: {drawer} | Avoid groups: {avoid}"
        )

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Prize sequence:")
        for index, prize in enumerate(prizes, 1):
            print("  " + self._format_prize(index, prize))

    def _add_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            print("Prize name cannot be empty.")
            return

        quantity_text = self._ask("Quantity: ")
        if not quantity_text.isdigit() or int(quantity_text) < 1:
            print("Quantity must be a positive integer.")
            return

        drawer = self._ask("Associated lottery person (leave blank for none): ") or None

        groups = list(self.list_manager.get_group_info(self.users).keys())
        if groups:
            print("Available department groups:")
            for index, group in enumerate(groups, 1):
                print(f"  {index}. {group}")
        raw_avoid = self._ask(
            "Avoidance groups (numbers or names, comma separated, blank for none): "
        )
        avoid: list[str] = []
        for token in [item.strip() for item in raw_avoid.split(",") if item.strip()]:
            if token.isdigit() and groups and 1 <= int(token) <= len(groups):
                avoid.append(groups[int(token) - 1])
            else:
                avoid.append(token)

        try:
            prize = self.prize_manager.add_prize(name, int(quantity_text), avoid, drawer)
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")
            return
        print(f"Prize added: {prize.name} (quantity {prize.quantity})")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are required to reorder.")
            return
        self._view_prizes()
        raw = self._ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        tokens = raw.replace(",", " ").split()
        if not tokens or not all(token.isdigit() for token in tokens):
            print("Invalid input: please enter serial numbers only.")
            return
        order = [int(token) for token in tokens]
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
            self._view_prizes()
        else:
            print("Invalid order: each serial number from 1 to "
                  f"{len(prizes)} must appear exactly once.")

    # ---------------------------------------------------------- lottery module
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        self.lottery = LotteryManager(self.users)
        self.results = ResultManager()
        self.lottery_prizes = prizes

        print("\n========== Lottery Started ==========")
        print("Commands: Enter = draw next winner | 'pause' = interrupt | "
              "'terminate' = end current round")
        total = len(prizes)
        for index, prize in enumerate(prizes, 1):
            self._run_round(index, total, prize)

        print("\n========== All Rounds Completed ==========")
        self._print_summary(prizes, self.results)

    def _run_round(self, index: int, total: int, prize: Prize) -> None:
        assert self.lottery is not None and self.results is not None
        print(f"\n----- Round {index}/{total} -----")
        print(f"Prize: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {self.lottery.describe_rule(prize)}")

        command = self._ask("Press Enter to start this round, or type 'terminate' to skip: ").lower()
        if command == "terminate":
            print("Round skipped.")
            return

        round_winners: list[User] = []
        while len(round_winners) < prize.quantity:
            command = self._ask(
                "Press Enter to draw next, 'pause' to interrupt, 'terminate' to end round: "
            ).lower()
            if command == "terminate":
                print("Current round terminated.")
                break
            if command == "pause":
                if not self._handle_pause():
                    print("Current round terminated.")
                    break
            elif command not in ("", "continue"):
                print("Unknown command.")
                continue

            print(f"Currently drawing the {ordinal(len(round_winners) + 1)} winner...")
            winner = self.lottery.draw_one(prize)
            if winner is None:
                print("No eligible candidates remain for this prize.")
                break
            self.results.add_winner(winner, prize)
            round_winners.append(winner)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}")

        self.lottery.finish_round(prize, round_winners)

        print(f"Round {index} results ({len(round_winners)}/{prize.quantity} drawn):")
        if not round_winners:
            print("  (no winners)")
        for position, winner in enumerate(round_winners, 1):
            print(f"  {position}. {winner.name} ({winner.department})")

    def _handle_pause(self) -> bool:
        print("Lottery paused.")
        while True:
            command = self._ask("Type 'continue' to resume or 'terminate' to end this round: ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            print("Unknown command.")

    def _print_summary(self, prizes: list[Prize], results: ResultManager) -> None:
        winners_by_prize = results.get_winners_by_prize(prizes)
        print("\nComplete winner list (Name, Department, Prize):")
        any_winner = False
        for prize in prizes:
            winners = winners_by_prize.get(prize.name, [])
            print(f"\n{prize.name}:")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                any_winner = True
                print(f"  {winner.user.name}, {winner.user.department}, {prize.name}")
        if not any_winner:
            print("\nNo winners were drawn.")

    # ----------------------------------------------------------- result module
    def _view_results(self) -> None:
        if self.results is None:
            print("No lottery results yet.")
            return
        self._print_summary(self.lottery_prizes, self.results)

    def _export_results(self) -> None:
        if self.results is None:
            print("No lottery results to export.")
            return
        success, message = self.results.export_to_csv(self.lottery_prizes)
        print(message)


def main() -> None:
    LotterySystemCLI().run()


if __name__ == "__main__":
    main()
