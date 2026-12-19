"""Command-line interaction for the team building lottery system."""

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.lottery_manager import LOTTERY_DRAWERS, LotteryManager
from lottery_system.services.result_manager import ResultManager


class _ExitProgram(Exception):
    """Raised when input is closed or the user interrupts the program."""


def _ask(prompt: str = "") -> str:
    try:
        return input(prompt)
    except EOFError:
        raise _ExitProgram()


def _ordinal(n: int) -> str:
    if 11 <= n % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotterySystemCLI:
    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ main
    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building Smart Lottery System")
        print("=" * 60)
        while True:
            print("\n--- Main Menu ---")
            print("1. Load participant list")
            print("2. View department groups")
            print("3. Configure prizes")
            print("4. Start lottery")
            print("5. Export winner list")
            print("0. Exit")
            choice = _ask("Select an option: ").strip()
            if choice == "1":
                self._load_list_menu()
            elif choice == "2":
                self._show_groups()
            elif choice == "3":
                self._configure_prizes_menu()
            elif choice == "4":
                self._start_lottery()
            elif choice == "5":
                self._export_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    def _ask_choice(self, prompt: str, allowed: set[str]) -> str:
        while True:
            answer = _ask(prompt).strip().lower()
            if answer in allowed:
                return answer
            print(f"Invalid input. Allowed: {', '.join(sorted(allowed))}")

    # ------------------------------------------------------- list management
    def _load_list_menu(self) -> None:
        print("\n--- Load Participant List ---")
        print("1. Built-in default list")
        print("2. Upload custom txt list (format: Name,Department Group per line)")
        print("0. Back")
        choice = _ask("Select an option: ").strip()
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
            self._apply_loaded_list(users, errors)
        elif choice == "2":
            path = _ask("Enter txt file path: ").strip().strip('"')
            if not path:
                return
            users, errors = self.list_manager.load_custom_list(path)
            self._apply_loaded_list(users, errors)

    def _apply_loaded_list(self, users: list[User], errors: list[str]) -> None:
        if errors:
            print("Problems found in the list:")
            for error in errors:
                print(f"  - {error}")
            print("Enter 'remove' to discard the invalid lines and continue,")
            print("or 'terminate' to abort this upload.")
            if self._ask_choice("Your choice (remove/terminate): ", {"remove", "terminate"}) == "terminate":
                print("Upload terminated.")
                return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names found (later entries):")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")
            print("Enter 'remove' to delete the duplicates and continue,")
            print("or 'terminate' to abort this upload.")
            if self._ask_choice("Your choice (remove/terminate): ", {"remove", "terminate"}) == "terminate":
                print("Upload terminated.")
                return

        if not valid:
            print("No valid participants available. Load aborted.")
            return

        self.users = valid
        self.lottery = None
        print(f"Loaded {len(valid)} participants.")

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for department in sorted(info):
            print(f"  {department}: {info[department]} people")

    # --------------------------------------------------------- prize config
    def _configure_prizes_menu(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            print("1. Load preset prizes")
            print("2. Add custom prize")
            print("3. Reorder lottery rounds")
            print("4. List prizes")
            print("0. Back")
            choice = _ask("Select an option: ").strip()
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
                self._reorder_prizes()
            elif choice == "4":
                self._print_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _available_groups(self) -> list[str]:
        return sorted(self.list_manager.get_group_info(self.users).keys())

    def _add_custom_prize(self) -> None:
        name = _ask("Prize name: ").strip()
        if not name:
            print("Prize name cannot be empty.")
            return
        quantity_text = _ask("Quantity: ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return

        groups = self._available_groups()
        avoid_groups: list[str] = []
        if groups:
            print("Available groups: " + ", ".join(groups))
            text = _ask("Avoid groups (comma-separated, blank for none): ")
            selected = [g.strip() for g in text.split(",") if g.strip()]
            unknown = [g for g in selected if g not in groups]
            if unknown:
                print(f"Ignoring unknown groups: {', '.join(unknown)}")
            avoid_groups = [g for g in selected if g in groups]

        print("Lottery person:")
        print("  0. None")
        for i, drawer in enumerate(LOTTERY_DRAWERS, start=1):
            print(f"  {i}. {drawer}")
        drawer_text = _ask("Select lottery person (blank for none): ").strip()
        drawer = None
        if drawer_text:
            if drawer_text.isdigit() and 1 <= int(drawer_text) <= len(LOTTERY_DRAWERS):
                drawer = LOTTERY_DRAWERS[int(drawer_text) - 1]
            elif drawer_text == "0":
                drawer = None
            else:
                print("Invalid lottery person selection.")
                return

        try:
            self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize '{name}' added.")

    def _print_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize sequence:")
        for i, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) or "None"
            print(
                f"  {i}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {prize.associated_drawer or 'None'} | Avoid groups: {avoid}"
            )

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are required to reorder.")
            return
        self._print_prizes()
        text = _ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(x) for x in text.split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
        else:
            print("Invalid order. Each serial number must be used exactly once.")

    # ------------------------------------------------------------ lottery
    def _start_lottery(self) -> None:
        if not self.users:
            print("Load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Configure prizes first.")
            return

        self.result_manager = ResultManager()
        self.lottery = LotteryManager(self.users)
        print("\nLottery started!")
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, prize)
        print("\nAll lottery rounds completed.")
        self._print_summary(prizes)

        if self._ask_choice("Export winner list now? (y/n): ", {"y", "n"}) == "y":
            self._export_results()

    def _run_round(self, round_no: int, prize) -> None:
        assert self.lottery is not None
        print(f"\n=== Round {round_no}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {self.lottery.describe_rules(prize)}")

        round_winners: list[User] = []
        terminated = False
        while len(round_winners) < prize.quantity and not terminated:
            print(f"Currently drawing the {_ordinal(len(round_winners) + 1)} winner...")
            command = _ask(
                "Press Enter to draw, or type 'pause' / 'terminate': "
            ).strip().lower()

            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = _ask("> ").strip().lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        break
                    if resume == "terminate":
                        terminated = True
                        break
                    print("Unknown command. Type 'continue' or 'terminate'.")
                continue

            if command == "terminate":
                terminated = True
                break

            if command == "continue":
                print("Lottery is already running.")
                continue

            if command != "":
                print("Unknown command.")
                continue

            user = self.lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize.")
                break

            round_winners.append(user)
            winner = self.result_manager.add_winner(user, prize)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        if terminated:
            print(f"Round {round_no} terminated.")
        self.lottery.finish_round(prize, round_winners)

        print(f"Round {round_no} results ({len(round_winners)} winner(s)):")
        if not round_winners:
            print("  (no winners)")
        for index, user in enumerate(round_winners, start=1):
            print(f"  {index}. {user.name} ({user.department})")

    def _print_summary(self, prizes) -> None:
        winners_map = self.result_manager.get_winners_by_prize(prizes)
        print("\n=== Complete Winner List ===")
        for prize in prizes:
            print(f"[{prize.name}]")
            winners = winners_map.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  {winner.winning_order}. {winner.user.name} "
                    f"({winner.user.department})"
                )

    def _export_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        winners_map = self.result_manager.get_winners_by_prize(prizes)
        if not any(winners_map.values()):
            print("No winners to export.")
            return
        _, message = self.result_manager.export_to_csv(prizes)
        print(message)


def main() -> None:
    cli = LotterySystemCLI()
    try:
        cli.run()
    except (_ExitProgram, KeyboardInterrupt):
        print("\nExiting lottery system.")


if __name__ == "__main__":
    main()
