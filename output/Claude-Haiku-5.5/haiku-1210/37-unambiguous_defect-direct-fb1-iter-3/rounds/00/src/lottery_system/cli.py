"""Command-line interface for the lottery system."""

from lottery_system.constants import LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

MAIN_MENU = """
========== Team Building Smart Lottery ==========
1. Load participant list
2. View department groups
3. Configure prizes
4. Adjust prize order
5. Start lottery
6. Show winner list
7. Export winner list (txt / CSV)
0. Exit
"""


def _ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryCLI:
    """Interactive command-line controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.result_manager: ResultManager | None = None

    # ------------------------------------------------------------------ #
    # Entry loop
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        self.prize_manager.load_default_prizes() if False else None
        print("Welcome to the Company Team Building Smart Lottery System.")
        handlers = {
            "1": self._load_participants,
            "2": self._show_groups,
            "3": self._configure_prizes,
            "4": self._reorder_prizes,
            "5": self._start_lottery,
            "6": self._show_winners,
            "7": self._export_results,
        }
        try:
            while True:
                choice = self._ask(MAIN_MENU + "Select an option: ")
                if choice == "0":
                    print("Goodbye!")
                    return
                handler = handlers.get(choice)
                if handler is None:
                    print("Invalid option, please try again.")
                    continue
                handler()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting lottery system.")

    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    # ------------------------------------------------------------------ #
    # List management
    # ------------------------------------------------------------------ #
    def _load_participants(self) -> None:
        print("\n1. Built-in default team building list")
        print("2. Custom txt list (one 'Name,Department' per line)")
        print("0. Back")
        choice = self._ask("Select: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter txt file path: ").strip('"').strip("'")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        verified = self._verify_list(users, errors)
        if verified is None:
            print("Upload terminated. Previous list is kept.")
            return
        self.users = verified
        if not self.users:
            print("Warning: no valid participants loaded.")
        else:
            print(f"Loaded {len(self.users)} valid participants.")
        self._show_groups()

    def _verify_list(self, users: list[User], errors: list[str]) -> list[User] | None:
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            return valid

        print("\nList verification found problems:")
        for error in errors:
            print(f"  - {error}")
        for dup in duplicates:
            print(f"  - Duplicate Name: '{dup.name}' ({dup.department}) - entry will be removed")
        print(f"Valid entries available: {len(valid)}")

        while True:
            choice = self._ask(
                "[r] Remove invalid/duplicate data and continue, [q] Terminate upload: "
            ).lower()
            if choice == "r":
                return valid
            if choice == "q":
                return None
            print("Please enter 'r' or 'q'.")

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        counts = self.list_manager.get_group_info(self.users)
        print("\nCurrent department groups:")
        for index, (department, count) in enumerate(counts.items(), start=1):
            print(f"  {index}. {department}: {count} people")
        print(f"Total participants: {len(self.users)}")

    # ------------------------------------------------------------------ #
    # Prize configuration
    # ------------------------------------------------------------------ #
    def _configure_prizes(self) -> None:
        print("\n1. Load preset prizes")
        print("2. Add custom prize")
        print("3. Set avoidance groups for a prize")
        print("4. Show prizes")
        print("0. Back")
        choice = self._ask("Select: ")
        if choice == "1":
            errors = self.prize_manager.load_default_prizes()
            if errors:
                for error in errors:
                    print(f"  - {error}")
            else:
                print("Preset prizes loaded.")
            self._show_prizes()
        elif choice == "2":
            self._add_custom_prize()
        elif choice == "3":
            self._set_avoid_groups()
        elif choice == "4":
            self._show_prizes()

    def _available_group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys()) if self.users else []

    def _add_custom_prize(self) -> None:
        groups = self._available_group_names()
        if groups:
            print("Available groups: " + ", ".join(groups))
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        avoid_text = self._ask("Avoidance groups (comma separated, empty for none): ")
        avoid = [item.strip() for item in avoid_text.split(",") if item.strip()]
        drawer = self._ask("Associated lottery person (empty for none): ")
        try:
            prize = self.prize_manager.add_prize(name, quantity, avoid, drawer or None)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize added: {prize.name} (quantity {prize.quantity})")

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        choice = self._ask("Select prize number: ")
        try:
            prize = prizes[int(choice) - 1]
        except (ValueError, IndexError):
            print("Invalid prize number.")
            return
        groups = self._available_group_names()
        if groups:
            print("Available groups: " + ", ".join(groups))
        text = self._ask("Avoidance groups (comma separated, empty for none): ")
        selected = [item.strip() for item in text.split(",") if item.strip()]
        self.prize_manager.set_avoid_groups(prize.name, selected)
        print(f"Avoidance groups for '{prize.name}' updated.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize sequence:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "not specified"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"avoid: {avoid} | lottery person: {drawer}"
            )

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask(
            "Enter new order as serial numbers separated by spaces (e.g. 2 1 3), empty to keep: "
        )
        if not text:
            return
        try:
            order = [int(item) for item in text.replace(",", " ").split()]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._show_prizes()
        else:
            print("Invalid order: each serial number must be used exactly once.")

    # ------------------------------------------------------------------ #
    # Lottery process
    # ------------------------------------------------------------------ #
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        manager = LotteryManager(self.users)
        self.result_manager = manager.result_manager
        print("\nLottery starts!")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(manager, index, len(prizes), prize)
        print("\nAll lottery rounds completed.")
        self._show_winners()

    def _run_round(self, manager: LotteryManager, index: int, total: int, prize: Prize) -> None:
        print(f"\n----- Round {index}/{total} -----")
        print(f"Prize: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        for line in self._describe_rules(manager, prize):
            print(f"Rule: {line}")

        round_winners: list[User] = []
        for number in range(1, prize.quantity + 1):
            print(f"Currently drawing the {_ordinal(number)} winner...")
            command = self._await_draw_command()
            if command == "terminate":
                print("Round terminated. Remaining winners of this prize are skipped.")
                break
            winner = manager.draw_next(prize)
            if winner is None:
                print("No eligible candidates remain for this prize. Round ends early.")
                break
            round_winners.append(winner)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}")

        manager.finish_round(prize, round_winners)

        print(f"Round {index} results (winning order):")
        if round_winners:
            for position, winner in enumerate(round_winners, start=1):
                print(f"  {position}. {winner.name} ({winner.department})")
        else:
            print("  (no winners)")

    def _await_draw_command(self) -> str:
        """Return 'draw' or 'terminate'. Handles pause / continue."""
        while True:
            command = self._ask(
                "Press Enter to draw the next winner, or type 'pause' / 'terminate': "
            ).lower()
            if command in ("", "draw"):
                return "draw"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = self._ask("> ").lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        return "draw"
                    if resume == "terminate":
                        return "terminate"
                    print("Please type 'continue' or 'terminate'.")
            print("Unknown command. Use Enter, 'pause' or 'terminate'.")

    def _describe_rules(self, manager: LotteryManager, prize: Prize) -> list[str]:
        rules = ["Previous winners are excluded."]
        if prize.associated_drawer == LI_BIN:
            rules.append("Relaxed rules for lottery person Li Bin: avoidance groups are not applied.")
        elif prize.associated_drawer == MA_JIAQI and manager.is_fallback_active():
            rules.append(
                "Cheng Ru group protection active: only Cheng Ru Group members are eligible "
                "(overrides avoidance groups)."
            )
        else:
            if prize.avoid_groups:
                rules.append("Avoidance groups excluded: " + ", ".join(prize.avoid_groups) + ".")
            else:
                rules.append("Avoidance groups: none.")
        drawer = prize.associated_drawer or "not specified"
        rules.append(f"Lottery person: {drawer}.")
        return rules

    # ------------------------------------------------------------------ #
    # Results
    # ------------------------------------------------------------------ #
    def _show_winners(self) -> None:
        if self.result_manager is None:
            print("No lottery results yet.")
            return
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n========== Winner List ==========")
        for prize_name, winners in grouped.items():
            print(f"\n{prize_name}")
            if not winners:
                print("  (no winners)")
            for position, winner in enumerate(winners, start=1):
                print(
                    f"  {position}. {winner.user.name} ({winner.user.department}) "
                    f"- {winner.prize_name}"
                )

    def _export_results(self) -> None:
        if self.result_manager is None:
            print("No lottery results to export. Run the lottery first.")
            return
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message if success else f"Error: {message}")


def main() -> None:
    """Start the interactive lottery system."""
    LotteryCLI().run()
