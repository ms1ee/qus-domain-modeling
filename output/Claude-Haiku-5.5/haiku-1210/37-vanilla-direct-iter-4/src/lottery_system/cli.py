"""Command-line interaction for the lottery system."""

from __future__ import annotations

from lottery_system.models import Prize, User, normalize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import (
    LI_BIN,
    MA_JIAQI,
    LotteryManager,
)
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

MENU = """
========== Team Building Smart Lottery ==========
1. Load participant list
2. View department groups and headcount
3. Prize configuration
4. Start lottery
5. View / export results
0. Exit
"""

PRIZE_MENU = """
--- Prize Configuration ---
1. Load preset prizes
2. Add custom prize
3. View prizes
4. Adjust lottery order
0. Back
"""

RESULT_MENU = """
--- Results ---
1. View winner list
2. Export winner list (txt/CSV)
0. Back
"""


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def describe_rule(prize: Prize, lottery: LotteryManager) -> str:
    """Build a human-readable description of the rules for a prize round."""
    drawer = normalize(prize.associated_drawer or "")
    parts: list[str] = []
    if drawer == normalize(LI_BIN):
        parts.append("Special rule (Li Bin): only previous winners are excluded; "
                     "avoid groups are not applied")
    else:
        parts.append("Previous winners are excluded")
        groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
        parts.append(f"Avoid groups: {groups}")
    if drawer == normalize(MA_JIAQI):
        if lottery.is_fallback_active(prize):
            parts.append("Fallback active: only Cheng Ru Group members are eligible")
        else:
            parts.append("Fallback not triggered")
    lottery_person = prize.associated_drawer or "not specified"
    parts.append(f"Lottery person: {lottery_person}")
    return "; ".join(parts)


class LotterySystemCLI:
    """Interactive command-line application."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    # --------------------------------------------------------------- main loop
    def run(self) -> None:
        while True:
            print(MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._menu_load_list()
            elif choice == "2":
                self._menu_groups()
            elif choice == "3":
                self._menu_prizes()
            elif choice == "4":
                self._menu_start_lottery()
            elif choice == "5":
                self._menu_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------ list module
    def _menu_load_list(self) -> None:
        print("1. Load built-in default list")
        print("2. Upload custom txt list (each line: Name,Department Group)")
        choice = self._ask("Select: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter txt file path: ").strip('"')
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Invalid choice.")
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self.users = valid
            print(f"Loaded {len(valid)} participants.")
            return

        print("Verification problems found:")
        for error in errors:
            print(f"  - {error}")
        for dup in duplicates:
            print(f"  - Duplicate name: {dup.name} ({dup.department})")
        print(f"Valid participants: {len(valid)}")

        action = self._ask(
            "Enter 'R' to remove invalid/duplicate data and keep valid entries, "
            "or 'T' to terminate upload: "
        ).upper()
        if action == "R":
            if not valid:
                print("No valid participants remain; upload terminated. Previous list kept.")
                return
            self.users = valid
            print(f"Loaded {len(valid)} participants (invalid data removed).")
        else:
            print("Upload terminated. Previous list kept.")

    def _menu_groups(self) -> None:
        if not self.users:
            print("No participant list loaded yet.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for department, count in info.items():
            print(f"  {department}: {count} people")
        print(f"Total: {len(self.users)} people")

    # ---------------------------------------------------------- prize module
    def _menu_prizes(self) -> None:
        while True:
            print(PRIZE_MENU)
            choice = self._ask("Select: ")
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
                self._view_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        try:
            quantity = int(self._ask("Quantity: "))
        except ValueError:
            print("Quantity must be an integer.")
            return
        info = self.list_manager.get_group_info(self.users) if self.users else {}
        if info:
            print("Available groups: " + ", ".join(info.keys()))
        avoid_text = self._ask("Avoid groups (comma-separated, blank for none): ")
        avoid = [g.strip() for g in avoid_text.split(",") if g.strip()]
        drawer = self._ask("Associated lottery person (blank for none): ")
        try:
            self.prize_manager.add_prize(name, quantity, avoid, drawer or None)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print("Prize added.")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nLottery order:")
        for index, prize in enumerate(prizes, 1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "not specified"
            print(f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                  f"avoid groups: {groups} | lottery person: {drawer}")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._view_prizes()
        text = self._ask("Enter new order as serial numbers (e.g. 2 1 3): ")
        try:
            order = [int(x) for x in text.replace(",", " ").split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery order updated.")
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # ------------------------------------------------------- lottery process
    def _menu_start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.result_manager.winners:
            confirm = self._ask("Existing results will be cleared. Continue? (y/n): ")
            if confirm.lower() != "y":
                return
            self.result_manager = ResultManager()

        lottery = LotteryManager(self.users)
        total_rounds = len(prizes)
        for index, prize in enumerate(prizes, 1):
            print(f"\n--- Round {index}/{total_rounds} ---")
            print(f"Prize: {prize.name}")
            print(f"Quantity: {prize.quantity}")
            print(f"Rule: {describe_rule(prize, lottery)}")

            round_winners = self._run_round(prize, lottery)
            lottery.end_round(prize)

            if round_winners:
                print("Round results (winning order):")
                for position, winner in enumerate(round_winners, 1):
                    print(f"  {position}. {winner.name} ({winner.department})")
            print(f"Round finished: {len(round_winners)}/{prize.quantity} "
                  f"winners drawn for {prize.name}.")

        print("\nAll rounds completed.")
        self._show_summary()

    def _run_round(self, prize: Prize, lottery: LotteryManager) -> list[User]:
        drawn: list[User] = []
        while len(drawn) < prize.quantity:
            print(f"Currently drawing the {_ordinal(len(drawn) + 1)} winner...")
            command = self._ask(
                "Press Enter to draw | 'pause' to interrupt | 'terminate' to skip this round: "
            ).lower()

            if command == "pause":
                command = self._handle_pause()

            if command == "terminate":
                print("Current round terminated. Remaining winners for this prize are skipped.")
                break
            if command not in ("", "continue"):
                print("Unknown command. Please try again.")
                continue

            winner = lottery.draw(prize)
            if winner is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            self.result_manager.add_winner(winner, prize)
            drawn.append(winner)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")
        return drawn

    def _handle_pause(self) -> str:
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = self._ask("(paused) > ").lower()
            if command in ("continue", "terminate"):
                return command
            print("Only 'continue' or 'terminate' is accepted while paused.")

    # ------------------------------------------------------------- results
    def _show_summary(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n========== Winner List ==========")
        for prize_name, winners in grouped.items():
            print(f"\n{prize_name}:")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  #{winner.sequence} {winner.user.name} ({winner.user.department})")

    def _menu_results(self) -> None:
        while True:
            print(RESULT_MENU)
            choice = self._ask("Select: ")
            if choice == "1":
                self._show_summary()
            elif choice == "2":
                _, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
                print(message)
            elif choice == "0":
                return
            else:
                print("Invalid option.")


def main() -> None:
    app = LotterySystemCLI()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
