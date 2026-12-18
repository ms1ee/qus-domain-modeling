"""Interactive command-line interface for the lottery process."""

from __future__ import annotations

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner

DRAWER_HINT = "Chen Qixian / Jin Duo / Ma Jiaqi / Li Bin"


def ordinal(n: int) -> str:
    """Return the English ordinal form of n (1st, 2nd, 3rd, 11th ...)."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def parse_group_selection(text: str, groups: list[str]) -> tuple[list[str] | None, str]:
    """Parse comma-separated group numbers or names. Returns (selection, error)."""
    selected: list[str] = []
    for token in [t.strip() for t in text.split(",") if t.strip()]:
        if token.isdigit():
            index = int(token)
            if not 1 <= index <= len(groups):
                return None, f"Invalid group number: {token}"
            name = groups[index - 1]
        else:
            matches = [g for g in groups if g.casefold() == token.casefold()]
            if not matches:
                return None, f"Unknown group: {token}"
            name = matches[0]
        if name not in selected:
            selected.append(name)
    return selected, ""


class LotteryApp:
    """Drives the menu, list/prize configuration, lottery rounds and results."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.results: ResultManager | None = None

    # ------------------------------------------------------------------ menu
    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 60)
        while True:
            self._print_menu()
            choice = input("Select an option: ").strip()
            if choice == "1":
                self.load_list()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.prize_menu()
            elif choice == "4":
                self.reorder_prizes()
            elif choice == "5":
                self.start_lottery()
            elif choice == "6":
                self.show_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    @staticmethod
    def _print_menu() -> None:
        print("\n----- Main Menu -----")
        print("1. Load participant list")
        print("2. View department groups")
        print("3. Prize configuration")
        print("4. Reorder lottery rounds")
        print("5. Start lottery")
        print("6. View results / export")
        print("0. Exit")

    # ---------------------------------------------------------- list loading
    def load_list(self) -> None:
        print("\n1) Built-in default team building list")
        print("2) Upload custom txt list (format: Name,Department Group)")
        print("0) Cancel")
        choice = input("Select: ").strip()
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
            self._review_and_commit(users, errors)
        elif choice == "2":
            path = input("Enter txt file path: ").strip().strip('"')
            users, errors = self.list_manager.load_custom_list(path)
            self._review_and_commit(users, errors)
        elif choice == "0":
            return
        else:
            print("Invalid option.")

    def _review_and_commit(self, users: list[User], errors: list[str]) -> bool:
        valid, duplicates = self.list_manager.validate_users(users)

        if not errors and not duplicates:
            self.users = valid
            print(f"List loaded successfully: {len(valid)} participants.")
            return True

        print("\n=== Validation Report ===")
        print(f"Format errors: {len(errors)}    Duplicate entries: {len(duplicates)}")
        for error in errors:
            print(f"  {error}")
        for dup in duplicates:
            print(f"  Duplicate Name: {dup.name} ({dup.department}) - entry ignored")

        while True:
            action = input(
                "[R] Remove invalid data and keep valid participants, "
                "[T] Terminate upload: "
            ).strip().lower()
            if action == "r":
                if not valid:
                    print("No valid participants remain. Upload terminated.")
                    return False
                self.users = valid
                print(f"Invalid data removed. List loaded: {len(valid)} participants.")
                return True
            if action == "t":
                print("Upload terminated. Previous list (if any) is kept.")
                return False
            print("Please enter R or T.")

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded. Please load a list first.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\n=== Department Groups ===")
        for index, (group, count) in enumerate(info.items(), start=1):
            print(f"{index}. {group}: {count} people")
        print(f"Total: {len(self.users)} participants in {len(info)} groups")

    def _group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    # -------------------------------------------------------- prize config
    def prize_menu(self) -> None:
        while True:
            print("\n----- Prize Configuration -----")
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. Set avoidance groups for a prize")
            print("4. View prizes")
            print("0. Back")
            choice = input("Select: ").strip()
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(error)
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.set_avoid_groups()
            elif choice == "4":
                self.view_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\n=== Prizes (lottery sequence) ===")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"{index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {avoid}"
            )

    def add_custom_prize(self) -> None:
        name = input("Prize name: ").strip()
        if not name:
            print("Prize name must not be empty.")
            return
        while True:
            raw = input("Quantity: ").strip()
            if raw.isdigit() and int(raw) >= 1:
                quantity = int(raw)
                break
            print("Please enter a positive integer.")
        drawer = input(f"Associated lottery person ({DRAWER_HINT}, blank for none): ").strip()

        avoid_groups: list[str] = []
        groups = self._group_names()
        if groups:
            print("Department groups:")
            for index, group in enumerate(groups, start=1):
                print(f"  {index}. {group}")
            text = input("Avoidance groups (numbers or names, comma-separated, blank for none): ")
            if text.strip():
                selection, error = parse_group_selection(text, groups)
                if selection is None:
                    print(error)
                    return
                avoid_groups = selection
        else:
            print("No participant list loaded; no avoidance groups can be set.")

        try:
            prize = self.prize_manager.add_prize(name, quantity, avoid_groups, drawer or None)
            print(f"Prize added: {prize.name} (quantity {prize.quantity}).")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.view_prizes()
        raw = input("Select prize number: ").strip()
        if not raw.isdigit() or not 1 <= int(raw) <= len(prizes):
            print("Invalid prize number.")
            return
        prize: Prize = prizes[int(raw) - 1]

        groups = self._group_names()
        if not groups:
            print("No participant list loaded; no groups available.")
            return
        print("Department groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        text = input("Avoidance groups (numbers or names, comma-separated, blank clears): ")
        selection, error = parse_group_selection(text, groups)
        if selection is None:
            print(error)
            return
        prize.avoid_groups = selection
        print(f"Avoidance groups for '{prize.name}': {', '.join(selection) or 'None'}")

    def reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.view_prizes()
        raw = input("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
            self.view_prizes()
        else:
            print("Invalid order: every prize serial number must appear exactly once.")

    # ----------------------------------------------------------- lottery
    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.results is not None and self.results.get_winners():
            confirm = input("A previous lottery exists. Results will be cleared. Continue? (y/n): ")
            if confirm.strip().lower() != "y":
                return

        self.results = ResultManager()
        manager = LotteryManager(self.users)
        print("\n########## LOTTERY START ##########")
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, total, prize, manager, self.results)
        print("\n########## LOTTERY FINISHED ##########")
        self._print_summary(prizes, self.results)

    def _run_round(
        self,
        index: int,
        total: int,
        prize: Prize,
        manager: LotteryManager,
        results: ResultManager,
    ) -> None:
        print(f"\n=== Round {index}/{total}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {manager.describe_rule(prize)}")

        round_winners: list[Winner] = []
        drawn = 0
        while drawn < prize.quantity:
            command = input(
                f"[Enter]=draw {ordinal(drawn + 1)} winner | pause | terminate: "
            ).strip().lower()

            if command == "terminate":
                print("Round terminated manually.")
                break
            if command == "pause":
                if self._wait_while_paused() == "terminate":
                    print("Round terminated manually.")
                    break
                # Resumed: fall through and draw the next winner.
            elif command == "continue":
                print("The lottery is not paused.")
                continue
            elif command != "":
                print("Unknown command. Use Enter, pause or terminate.")
                continue

            print(f"Currently drawing the {ordinal(drawn + 1)} winner...")
            user = manager.draw_winner(prize)
            if user is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            winner = results.add_winner(user, prize)
            round_winners.append(winner)
            drawn += 1
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        print(f"--- Round results: {prize.name} ---")
        if not round_winners:
            print("  (no winners in this round)")
        for winner in round_winners:
            print(
                f"  {winner.winning_order}. {winner.user.name} "
                f"({winner.user.department})"
            )

    @staticmethod
    def _wait_while_paused() -> str:
        print("*** Lottery PAUSED ***")
        while True:
            command = input("Type 'continue' to resume or 'terminate' to end this round: ")
            command = command.strip().lower()
            if command == "continue":
                print("Lottery resumed.")
                return "continue"
            if command == "terminate":
                return "terminate"
            print("Unknown command.")

    @staticmethod
    def _print_summary(prizes: list[Prize], results: ResultManager) -> None:
        grouped = results.get_winners_by_prize(prizes)
        print("\n=== Complete Winner List (by prize level, high to low) ===")
        for prize_name, winners in grouped.items():
            print(f"\n[{prize_name}]")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  {winner.winning_order}. {winner.user.name} "
                    f"({winner.user.department}) - {prize_name}"
                )

    # ------------------------------------------------------------ results
    def show_results(self) -> None:
        if self.results is None or not self.results.get_winners():
            print("No lottery results yet. Please run the lottery first.")
            return
        prizes = self.prize_manager.get_prizes()
        self._print_summary(prizes, self.results)
        choice = input("\nExport results to txt (CSV format)? (y/n): ").strip().lower()
        if choice == "y":
            _, message = self.results.export_to_csv(prizes)
            print(message)


def main() -> None:
    app = LotteryApp()
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting lottery system.")


if __name__ == "__main__":
    main()
