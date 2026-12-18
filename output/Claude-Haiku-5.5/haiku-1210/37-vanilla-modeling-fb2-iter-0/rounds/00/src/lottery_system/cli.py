"""Command-line interface for the lottery process."""

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import Winner


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive text-based controller for the whole lottery workflow."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    def run(self) -> int:
        print("Welcome to the Team Building Smart Lottery System.")
        try:
            while True:
                print(
                    "\n===== Main Menu =====\n"
                    "1. Load participant list\n"
                    "2. View department groups\n"
                    "3. Prize configuration\n"
                    "4. Start lottery\n"
                    "5. View results\n"
                    "6. Export results\n"
                    "0. Exit"
                )
                choice = input("Select an option: ").strip()
                if choice == "1":
                    self._load_participants()
                elif choice == "2":
                    self._show_groups()
                elif choice == "3":
                    self._prize_menu()
                elif choice == "4":
                    self._start_lottery()
                elif choice == "5":
                    self._show_results()
                elif choice == "6":
                    self._export_results()
                elif choice == "0":
                    print("Goodbye!")
                    return 0
                else:
                    print("Invalid option, please try again.")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            return 0

    # ---------- Participant list ----------

    def _load_participants(self) -> None:
        print("\n1. Built-in default list\n2. Upload custom txt list\n0. Back")
        choice = input("Select: ").strip()
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = input("Enter txt file path (lines: Name,Department Group): ").strip().strip('"')
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        if errors:
            print(f"\nFound {len(errors)} problem(s) in the list:")
            for error in errors:
                print(f"  - {error}")
            decision = input(
                "Type 'r' to remove invalid data and continue, or 't' to terminate the upload: "
            ).strip().lower()
            if decision != "r":
                print("Upload terminated. Participant list unchanged.")
                return

        valid, _ = self.list_manager.validate_users(users)
        if not valid:
            print("No valid participants found. Participant list unchanged.")
            return
        self.users = valid
        print(f"Loaded {len(valid)} participant(s).")

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for group, count in info.items():
            print(f"  {group}: {count} member(s)")

    # ---------- Prize configuration ----------

    def _prize_menu(self) -> None:
        print(
            "\n----- Prize Configuration -----\n"
            "1. Load preset prizes\n"
            "2. Add custom prize\n"
            "3. View prizes\n"
            "4. Reorder lottery sequence\n"
            "0. Back"
        )
        choice = input("Select: ").strip()
        if choice == "1":
            errors = self.prize_manager.load_default_prizes()
            if errors:
                for error in errors:
                    print(f"  - {error}")
            else:
                print("Preset prizes loaded.")
        elif choice == "2":
            self._add_custom_prize()
        elif choice == "3":
            self._show_prizes()
        elif choice == "4":
            self._reorder_prizes()

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nCurrent lottery sequence:")
        for index, prize in enumerate(prizes, 1):
            drawer = prize.associated_drawer or "-"
            groups = ", ".join(prize.avoid_groups) or "-"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {drawer} | avoid groups: {groups}"
            )

    def _add_custom_prize(self) -> None:
        name = input("Prize name: ").strip()
        quantity_text = input("Quantity: ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return

        groups_text = input("Avoidance groups (comma-separated, blank for none): ")
        groups = [g.strip() for g in groups_text.split(",") if g.strip()]
        if groups and self.users:
            known = {_fold(u.department) for u in self.users}
            unknown = [g for g in groups if _fold(g) not in known]
            if unknown:
                print(f"Warning: unknown group(s): {', '.join(unknown)}")

        drawer = input("Associated lottery person (blank for none): ").strip() or None
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize added: {prize.name} (quantity {prize.quantity})")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _reorder_prizes(self) -> None:
        if not self.prize_manager.get_prizes():
            print("No prizes configured.")
            return
        self._show_prizes()
        text = input("Enter the new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in text.split()]
        except ValueError:
            print("Invalid input: serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
            self._show_prizes()
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # ---------- Lottery process ----------

    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.lottery and self.lottery.result_manager.get_all_winners():
            confirm = input("Existing results will be cleared. Start a new lottery? (y/n): ")
            if confirm.strip().lower() != "y":
                return

        self.lottery = LotteryManager(self.users)
        print("\n===== Lottery Started =====")
        total = len(prizes)
        for index, prize in enumerate(prizes, 1):
            print(f"\n----- Round {index}/{total}: {prize.name} -----")
            print(f"Quantity: {prize.quantity}")
            print(f"Rule: {self.lottery.describe_rule(prize)}")
            round_winners = self._run_round(prize)
            self.lottery.complete_round(prize, round_winners)
            print(f"Round {index} finished with {len(round_winners)} winner(s).")

        print("\n===== Lottery Finished =====")
        self._show_results()

    def _run_round(self, prize) -> list[Winner]:
        """Run the interactive draw loop for one prize round."""
        assert self.lottery is not None
        winners: list[Winner] = []
        paused = False
        drawn = 0
        while drawn < prize.quantity:
            if paused:
                prompt = "Paused. Type 'continue' to resume or 'terminate' to end this round: "
            else:
                prompt = (
                    "Press Enter to draw the next winner, 'pause' to interrupt, "
                    "'terminate' to skip this round: "
                )
            command = input(prompt).strip().lower()

            if command == "pause":
                if paused:
                    print("Lottery is already paused.")
                else:
                    paused = True
                    print("Lottery paused.")
            elif command == "continue":
                if paused:
                    paused = False
                    print("Lottery resumed.")
                else:
                    print("Lottery is not paused.")
            elif command == "terminate":
                print("Round terminated early.")
                break
            elif paused:
                print("Lottery is paused. Type 'continue' or 'terminate'.")
            elif command == "":
                print(f"Currently drawing the {_ordinal(drawn + 1)} winner...")
                winner = self.lottery.draw_one(prize)
                if winner is None:
                    print("No eligible participants remain for this prize. Round ends.")
                    break
                winners.append(winner)
                drawn += 1
                user = winner.user
                print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
            else:
                print("Unknown command.")
        return winners

    # ---------- Results ----------

    def _show_results(self) -> None:
        if not self.lottery:
            print("No lottery has been run yet.")
            return
        prizes = sorted(self.prize_manager.get_prizes(), key=lambda p: p.level)
        results = self.lottery.result_manager.get_winners_by_prize(prizes)
        if not any(results.values()):
            print("No winners recorded yet.")
            return
        print("\n===== Winner List =====")
        for prize in prizes:
            print(f"\n{prize.name}")
            winners = results.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for position, winner in enumerate(winners, 1):
                user = winner.user
                stamp = winner.time.strftime("%Y-%m-%d %H:%M:%S")
                print(f"  {position}. {user.name} ({user.department}) - {stamp}")

    def _export_results(self) -> None:
        if not self.lottery or not self.lottery.result_manager.get_all_winners():
            print("No winner results to export.")
            return
        prizes = self.prize_manager.get_prizes()
        _, message = self.lottery.result_manager.export_to_csv(prizes)
        print(message)


def _fold(text: str) -> str:
    return text.strip().casefold()
