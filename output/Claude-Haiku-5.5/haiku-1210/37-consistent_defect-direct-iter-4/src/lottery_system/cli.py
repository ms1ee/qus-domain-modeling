"""Command-line interface for the lottery system."""

from __future__ import annotations

from lottery_system.constants import CHEN_QIXIAN, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import (
    ResultManager,
    Winner,
    sort_prizes_by_level,
)

MAIN_MENU = """
==================== Team Building Smart Lottery ====================
 1. Load participant list
 2. Prize configuration
 3. Start lottery
 4. View winner results
 5. Export results to CSV (txt)
 6. View group information
 0. Exit
====================================================================
"""

PRIZE_MENU = """
---------------------- Prize Configuration ----------------------
 1. Load preset prizes
 2. Add custom prize
 3. Edit avoidance groups / associated drawer of a prize
 4. Adjust round order
 5. View prizes
 0. Back
------------------------------------------------------------------
"""


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def confirm(prompt: str) -> bool:
    return input(prompt).strip().lower() in ("y", "yes")


class LotteryCLI:
    """Interactive console application."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ main
    def run(self) -> None:
        print("Welcome to the Team Building Smart Lottery System.")
        while True:
            print(MAIN_MENU)
            choice = input("Select an option: ").strip()
            if choice == "1":
                self._menu_load_list()
            elif choice == "2":
                self._menu_prizes()
            elif choice == "3":
                self._menu_start_lottery()
            elif choice == "4":
                self._show_results()
            elif choice == "5":
                self._menu_export()
            elif choice == "6":
                self._show_groups()
            elif choice == "0":
                print("Goodbye!")
                break
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------- list management
    def _menu_load_list(self) -> None:
        print("1) Built-in default team building list")
        print("2) Upload custom txt list (format: Name,Department per line)")
        print("0) Back")
        choice = input("Select: ").strip()

        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            users = self._load_custom()
            if users is None:
                return
            errors = []
        else:
            return

        if errors:
            print("Errors found:")
            for error in errors:
                print(f"  {error}")

        if not users:
            print("No valid participants loaded.")
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names detected:")
            for dup in duplicates:
                print(f"  {dup.name} ({dup.department})")
            if not confirm(
                "Remove duplicates and keep the first occurrence? (y = remove / n = terminate upload): "
            ):
                print("Upload terminated.")
                return
            users = valid

        self.users = users
        print(f"Loaded {len(self.users)} participants.")
        self._show_groups()

    def _load_custom(self) -> list[User] | None:
        path = input("Enter the path of the txt file: ").strip().strip('"').strip("'")
        users, errors = self.list_manager.load_custom_list(path)
        if errors:
            print("Invalid data found:")
            for error in errors:
                print(f"  {error}")
            if not confirm(
                "Remove invalid data and continue with valid entries? (y = continue / n = terminate upload): "
            ):
                print("Upload terminated.")
                return None
        if not users:
            print("No valid entries found in file.")
            return None
        return users

    def _show_groups(self) -> None:
        if not self.users:
            print("No participants loaded.")
            return
        print("Department groups:")
        for department, count in self.list_manager.get_group_info(self.users).items():
            print(f"  {department}: {count} people")

    # ------------------------------------------------------ prize management
    def _menu_prizes(self) -> None:
        while True:
            print(PRIZE_MENU)
            choice = input("Select: ").strip()
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"Error: {error}")
                print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._edit_prize_rules()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                self._show_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _add_custom_prize(self) -> None:
        name = input("Prize name: ").strip()
        try:
            quantity = int(input("Quantity: ").strip())
        except ValueError:
            print("Quantity must be an integer.")
            return
        groups_raw = input("Avoidance groups (comma-separated, blank for none): ").strip()
        groups = [g.strip() for g in groups_raw.split(",") if g.strip()]
        drawer = input("Associated lottery person (blank for none): ").strip() or None
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Added prize: {prize.name} (quantity {prize.quantity})")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _edit_prize_rules(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        try:
            index = int(input("Enter prize serial number to edit: ").strip())
        except ValueError:
            print("Invalid serial number.")
            return
        if not 1 <= index <= len(prizes):
            print("Invalid serial number.")
            return
        prize = prizes[index - 1]
        groups_raw = input(
            f"Avoidance groups (comma-separated, current: {', '.join(prize.avoid_groups) or 'none'}, blank clears): "
        ).strip()
        prize.avoid_groups = [g.strip() for g in groups_raw.split(",") if g.strip()]
        drawer = input(
            f"Associated lottery person (current: {prize.associated_drawer or 'none'}, blank clears): "
        ).strip()
        prize.associated_drawer = drawer or None
        print("Prize rules updated.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = input("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Round order updated.")
            self._show_prizes()
        else:
            print("Invalid order: must contain each serial number exactly once.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Prizes (round order):")
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) or "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"avoid groups: {groups} | lottery person: {drawer}"
            )

    # ------------------------------------------------------------- lottery
    def _menu_start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.result_manager.get_all_winners():
            if not confirm("Previous results exist. Clear them and start over? (y/n): "):
                return

        self.result_manager = ResultManager()
        self.lottery = LotteryManager(self.users)

        total = len(prizes)
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(prize, round_no, total)

        print("\nAll lottery rounds completed.")
        self._show_results()

    def _run_round(self, prize: Prize, round_no: int, total_rounds: int) -> list[Winner]:
        assert self.lottery is not None
        print(f"\n=== Round {round_no}/{total_rounds}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {self._describe_rule(prize)}")

        round_winners: list[Winner] = []
        for index in range(1, prize.quantity + 1):
            if self.lottery.count_eligible(prize) == 0:
                print("No eligible candidates remain for this prize; round ends early.")
                break

            print(f"Currently drawing the {ordinal(index)} winner...")
            command = self._ask_round_command()
            if command == "terminate":
                print("Current round terminated; skipping remaining draws of this prize.")
                break

            winner = self.lottery.draw(prize)
            if winner is None:
                print("No eligible candidate available.")
                break

            round_winners.append(self.result_manager.add_winner(winner, prize))
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")

        print(f"--- Round {round_no}/{total_rounds} results ({prize.name}) ---")
        if round_winners:
            for item in round_winners:
                print(f"  {item.sequence}. {item.user.name} ({item.user.department})")
        else:
            print("  No winners in this round.")
        return round_winners

    def _ask_round_command(self) -> str:
        """Prompt before each draw. Returns 'draw' or 'terminate'."""
        while True:
            raw = input("Press Enter to draw, or type 'pause' / 'terminate': ").strip().lower()
            if raw in ("", "draw"):
                return "draw"
            if raw == "terminate":
                return "terminate"
            if raw == "pause":
                print("Lottery paused.")
                while True:
                    resume = input("Type 'continue' to resume or 'terminate' to end this round: ").strip().lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        return "draw"
                    if resume == "terminate":
                        return "terminate"
                    print("Unknown command.")
            print("Unknown command.")

    def _describe_rule(self, prize: Prize) -> str:
        assert self.lottery is not None
        drawer = (prize.associated_drawer or "").strip()
        parts: list[str] = []
        if drawer.casefold() == LI_BIN.casefold():
            parts.append("Lottery person Li Bin: only previous winners are excluded; avoidance groups do not apply.")
        elif drawer.casefold() == MA_JIAQI.casefold() and self.lottery.is_cheng_ru_protection_active():
            parts.append("Cheng Ru Group protection active: only Cheng Ru Group members are eligible this round.")
        else:
            parts.append("Previous winners are excluded.")
            if prize.avoid_groups:
                groups = ", ".join(prize.avoid_groups)
                parts.append(f"Members of avoidance groups ({groups}) are drawn only after other members.")
        if drawer:
            parts.append(f"Lottery person: {drawer}.")
        if drawer.casefold() in (CHEN_QIXIAN.casefold(), JIN_DUO.casefold()):
            parts.append("Cheng Ru Group protection history is tracked for the next round.")
        return " ".join(parts)

    # ------------------------------------------------------------- results
    def _show_results(self) -> None:
        winners = self.result_manager.get_all_winners()
        if not winners:
            print("No winners yet.")
            return
        prizes = self.prize_manager.get_prizes()
        ordered = sort_prizes_by_level(prizes)
        grouped = self.result_manager.get_winners_by_prize(ordered)
        print("\n==================== Winner List ====================")
        for prize in ordered:
            items = grouped.get(prize.name, [])
            if not items:
                continue
            print(f"\n[{prize.name}]")
            for item in items:
                print(f"  {item.sequence}. {item.user.name} ({item.user.department})")
        print("=====================================================")

    def _menu_export(self) -> None:
        if not self.result_manager.get_all_winners():
            print("No winners to export.")
            return
        _, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> None:
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
