"""Command-line interaction for the lottery process."""

from __future__ import annotations

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner


def ordinal(number: int) -> str:
    """Return the English ordinal form of a positive integer, e.g. 1st, 2nd, 11th."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def describe_rules(prize: Prize) -> list[str]:
    """Build human-readable rule descriptions for a prize round."""
    rules: list[str] = []
    drawer = prize.associated_drawer
    if drawer:
        rules.append(f"Lottery person: {drawer}")
    else:
        rules.append("Lottery person: none specified (default rules)")
    rules.append("Previous winners are excluded.")

    if drawer == LotteryManager.LI_BIN:
        rules.append("Special rule: avoidance groups do not apply.")
    elif prize.avoid_groups:
        rules.append(
            "Avoidance groups (drawn after other members): "
            + ", ".join(prize.avoid_groups)
        )
    else:
        rules.append("Avoidance groups: none")

    if drawer == LotteryManager.FALLBACK_DRAWER:
        rules.append(
            "Fallback protection: if the last two lottery persons "
            f"({', '.join(LotteryManager.TRACKED_DRAWERS)}) produced no "
            f"{LotteryManager.PROTECTED_GROUP} winners, only "
            f"{LotteryManager.PROTECTED_GROUP} members are eligible."
        )
    return rules


class LotteryCLI:
    """Interactive command-line controller for the whole lottery workflow."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    # ---------------------------------------------------------------- entry
    def run(self) -> None:
        print("=== Company Team Building Smart Lottery System ===")
        try:
            if not self._setup_users():
                print("No participant list loaded. Exiting.")
                return
            self._main_menu()
        except (KeyboardInterrupt, EOFError):
            print("\nExiting system.")

    # ------------------------------------------------------------ list setup
    def _setup_users(self) -> bool:
        while True:
            print("\n--- Participant List ---")
            print("1. Load built-in default list")
            print("2. Upload custom txt list (format: Name,Department Group)")
            print("0. Exit")
            choice = self._ask("Select: ")
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
                if self._accept_users(users, errors):
                    return True
            elif choice == "2":
                path = self._ask("Enter txt file path: ")
                users, errors = self.list_manager.load_custom_list(path)
                if self._accept_users(users, errors):
                    return True
            elif choice == "0":
                return False
            else:
                print("Invalid choice.")

    def _accept_users(self, users: list[User], errors: list[str]) -> bool:
        if errors:
            print("Invalid entries found:")
            for error in errors:
                print(f"  {error}")

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names found (extra entries):")
            for user in duplicates:
                print(f"  Duplicate: {user.name} ({user.department})")

        if not errors and not duplicates:
            self._set_users(valid)
            print(f"Loaded {len(valid)} participants.")
            return True

        if not valid:
            print("No valid participants remain. Upload cancelled.")
            return False

        while True:
            answer = self._ask(
                "Type 'remove' to discard invalid/duplicate data and continue, "
                "or 'terminate' to cancel this upload: "
            ).lower()
            if answer == "remove":
                self._set_users(valid)
                print(f"Loaded {len(valid)} valid participants (invalid data removed).")
                return True
            if answer == "terminate":
                print("Upload terminated.")
                return False
            print("Please type 'remove' or 'terminate'.")

    def _set_users(self, users: list[User]) -> None:
        self.users = list(users)
        self.lottery = None

    def _show_groups(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        print("\n--- Department Groups ---")
        if not info:
            print("No groups available.")
            return
        for department, count in info.items():
            print(f"  {department}: {count} people")
        print(f"  Total: {len(self.users)} people")

    # ------------------------------------------------------------ main menu
    def _main_menu(self) -> None:
        while True:
            print("\n=== Main Menu ===")
            print("1. Show department groups")
            print("2. Load default prize library")
            print("3. Add custom prize")
            print("4. Show prize list")
            print("5. Reorder lottery rounds")
            print("6. Start lottery")
            print("7. Show current winners")
            print("8. Export winner list")
            print("0. Exit")
            choice = self._ask("Select: ")
            if choice == "1":
                self._show_groups()
            elif choice == "2":
                self._load_default_prizes()
            elif choice == "3":
                self._add_custom_prize()
            elif choice == "4":
                self._show_prizes()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "6":
                self._start_lottery()
            elif choice == "7":
                self._show_results()
            elif choice == "8":
                self._export_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid choice.")

    # --------------------------------------------------------- prize config
    def _load_default_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        if errors:
            for error in errors:
                print(f"  {error}")
        else:
            print("Default prize library loaded.")

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            print("Prize name cannot be empty. Cancelled.")
            return
        while True:
            raw = self._ask("Prize quantity: ")
            if raw.isdigit() and int(raw) > 0:
                quantity = int(raw)
                break
            print("Please enter a positive integer.")
        groups_raw = self._ask("Avoidance groups (comma-separated, blank for none): ")
        groups = [g.strip() for g in groups_raw.split(",") if g.strip()]
        drawer = self._ask("Associated lottery person (blank for none): ")
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer or None)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        print("\n--- Prize List (lottery round order) ---")
        if not prizes:
            print("No prizes configured.")
            return
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoidance groups: {groups}"
            )

    def _reorder_prizes(self) -> None:
        self._show_prizes()
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            return
        raw = self._ask(
            "Enter new round order as serial numbers separated by spaces "
            "(e.g. 2 1 3), or blank to cancel: "
        )
        if not raw:
            print("Reorder cancelled.")
            return
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            print("Invalid input. Please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery round order updated.")
            self._show_prizes()
        else:
            print(f"Invalid order. Use each number from 1 to {len(prizes)} exactly once.")

    # ------------------------------------------------------ lottery process
    def _start_lottery(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not self.users:
            print("No participants loaded. Load a list first.")
            return
        if not prizes:
            print("No prizes configured. Add prizes first.")
            return
        if self.lottery is None:
            self.lottery = LotteryManager(self.users)

        print("\n=== Lottery Start ===")
        print("Commands: Enter = draw next | pause | continue | terminate (end current round)")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, prize, len(prizes))

        print("\n=== Lottery Finished ===")
        self._show_results()
        answer = self._ask("Export winner list to txt file now? (y/n): ").lower()
        if answer == "y":
            self._export_results()

    def _run_round(self, index: int, prize: Prize, total_rounds: int) -> list[User]:
        assert self.lottery is not None
        print(f"\n--- Round {index}/{total_rounds}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        for rule in describe_rules(prize):
            print(f"  Rule: {rule}")

        round_winners: list[User] = []
        paused = False
        while len(round_winners) < prize.quantity:
            next_number = len(round_winners) + 1
            if paused:
                command = self._ask("[PAUSED] Type 'continue' or 'terminate': ").lower()
                if command == "continue":
                    paused = False
                    print("Lottery resumed.")
                elif command == "terminate":
                    print("Round terminated by operator.")
                    break
                else:
                    print("Lottery is paused. Type 'continue' or 'terminate'.")
                continue

            command = self._ask(
                f"Press Enter to draw winner {next_number}/{prize.quantity}, "
                "or type pause / terminate: "
            ).lower()
            if command == "pause":
                paused = True
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                continue
            if command == "terminate":
                print("Round terminated by operator.")
                break
            if command == "continue":
                print("Lottery is not paused.")
                continue
            if command:
                print("Unknown command.")
                continue

            print(f"Currently drawing the {ordinal(next_number)} winner...")
            winner = self.lottery.draw_one(prize)
            if winner is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            round_winners.append(winner)
            self.result_manager.add_winner(winner, prize)
            print(
                f"Congratulations {winner.name} ({winner.department}) "
                f"for winning {prize.name}!"
            )

        if len(round_winners) == prize.quantity:
            print(f"All {prize.quantity} winner(s) drawn for this round.")

        self.lottery.record_round_result(prize, round_winners)

        print(f"--- Round results for {prize.name} (winning order) ---")
        if not round_winners:
            print("  No winners in this round.")
        for position, winner in enumerate(round_winners, start=1):
            print(f"  {position}. {winner.name} ({winner.department})")
        return round_winners

    # ------------------------------------------------------------- results
    def _show_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        summary: list[Winner] = self.result_manager.get_summary(prizes)
        print("\n--- Winner List (prize level high to low, then winning order) ---")
        if not summary:
            print("No winners yet.")
            return
        for winner in summary:
            print(
                f"  {winner.user.name} | {winner.user.department} | "
                f"{winner.prize_name} | {winner.timestamp:%Y-%m-%d %H:%M:%S}"
            )

    def _export_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        success, message = self.result_manager.export_to_csv(prizes)
        print(message)


def main() -> None:
    """Start the interactive lottery system."""
    LotteryCLI().run()


if __name__ == "__main__":
    main()
