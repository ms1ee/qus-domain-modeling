"""Command-line interface for the lottery process."""

from __future__ import annotations

from lottery_system.models import (
    CHENG_RU_GROUP,
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
)
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import Winner, sort_prizes_by_level

MAIN_MENU = """
=============================================
  Company Team Building Smart Lottery System
=============================================
1. Load participant list
2. View department groups
3. Configure prizes
4. Start lottery
5. View winner summary
6. Export winners to txt (CSV format)
0. Exit
"""

PRIZE_MENU = """
--- Prize Configuration ---
1. View prizes
2. Load default prize library
3. Add custom prize
4. Set avoidance groups for a prize
5. Set associated lottery person for a prize
6. Reorder prizes
0. Back to main menu
"""


def _ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def _parse_groups(text: str) -> list[str]:
    return [part.strip() for part in text.split(",") if part.strip()]


class LotterySystemCLI:
    """Interactive console application."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self.completed_prizes: set[str] = set()

    # ----- helpers -------------------------------------------------------
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt)

    # ----- main loop -----------------------------------------------------
    def run(self) -> None:
        try:
            while True:
                print(MAIN_MENU)
                choice = self._ask("Select an option: ").strip()
                if choice == "1":
                    self.menu_load_list()
                elif choice == "2":
                    self.menu_group_info()
                elif choice == "3":
                    self.menu_prizes()
                elif choice == "4":
                    self.menu_start_lottery()
                elif choice == "5":
                    self.menu_results()
                elif choice == "6":
                    self.menu_export()
                elif choice == "0":
                    print("Goodbye!")
                    return
                else:
                    print("Invalid option, please try again.")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting the lottery system.")

    # ----- list management -----------------------------------------------
    def menu_load_list(self) -> None:
        print("\n--- Load Participant List ---")
        print("1. Use built-in default team building list")
        print("2. Upload custom txt list (format: Name,Department Group per line)")
        print("0. Cancel")
        choice = self._ask("Select an option: ").strip()

        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter txt file path: ").strip().strip('"')
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        if errors:
            print("Errors found in list:")
            for message in errors:
                print(f"  - {message}")

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names found (later occurrences ignored):")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")

        if errors or duplicates:
            print("1. Remove invalid data and continue")
            print("2. Terminate upload")
            action = self._ask("Select an option: ").strip()
            if action != "1":
                print("Upload terminated. Participant list unchanged.")
                return

        if not valid:
            print("No valid participants found. Participant list unchanged.")
            return

        self.users = valid
        self.lottery = None
        self.completed_prizes.clear()
        print(f"Loaded {len(valid)} valid participants.")

    def menu_group_info(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\n--- Department Groups ---")
        for department, count in info.items():
            print(f"  {department}: {count} people")
        print(f"Total groups: {len(info)}, total people: {len(self.users)}")

    # ----- prize configuration -------------------------------------------
    def menu_prizes(self) -> None:
        while True:
            print(PRIZE_MENU)
            choice = self._ask("Select an option: ").strip()
            if choice == "1":
                self._show_prizes()
            elif choice == "2":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for message in errors:
                        print(f"  - {message}")
                else:
                    print("Default prize library loaded.")
            elif choice == "3":
                self._add_custom_prize()
            elif choice == "4":
                self._set_avoid_groups()
            elif choice == "5":
                self._set_drawer()
            elif choice == "6":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nCurrent lottery order:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) or "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {drawer} | avoid groups: {avoid}"
            )

    def _select_prize_index(self) -> int | None:
        self._show_prizes()
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            return None
        text = self._ask("Enter prize serial number: ").strip()
        try:
            number = int(text)
        except ValueError:
            print("Invalid serial number.")
            return None
        if not 1 <= number <= len(prizes):
            print("Serial number out of range.")
            return None
        return number - 1

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ").strip()
        quantity_text = self._ask("Quantity: ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        drawer = self._ask("Associated lottery person (optional, Enter to skip): ").strip() or None
        groups = _parse_groups(
            self._ask("Avoidance groups, comma-separated (optional, Enter to skip): ")
        )
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize added: {prize.name} (quantity {prize.quantity}).")

    def _set_avoid_groups(self) -> None:
        index = self._select_prize_index()
        if index is None:
            return
        if self.users:
            departments = ", ".join(self.list_manager.get_group_info(self.users).keys())
            print(f"Available groups: {departments}")
        groups = _parse_groups(self._ask("Avoidance groups (comma-separated, empty to clear): "))
        if self.prize_manager.set_avoid_groups(index, groups):
            print("Avoidance groups updated.")
        else:
            print("Failed to update avoidance groups.")

    def _set_drawer(self) -> None:
        index = self._select_prize_index()
        if index is None:
            return
        drawer = self._ask("Associated lottery person (empty to clear): ").strip()
        if self.prize_manager.set_associated_drawer(index, drawer or None):
            print("Associated lottery person updated.")
        else:
            print("Failed to update lottery person.")

    def _reorder_prizes(self) -> None:
        self._show_prizes()
        if not self.prize_manager.get_prizes():
            return
        text = self._ask(
            "Enter new order as serial numbers separated by spaces (e.g. '2 1 3'): "
        ).strip()
        try:
            order = [int(part) for part in text.split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._show_prizes()
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # ----- lottery process -----------------------------------------------
    def menu_start_lottery(self) -> None:
        if not self.users:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.lottery is None:
            self.lottery = LotteryManager(self.users)
            self.completed_prizes = set()

        pending = [prize for prize in prizes if prize.name not in self.completed_prizes]
        if not pending:
            print("All prizes have already been drawn.")
            return

        print("\nLottery controls: Enter = draw next winner, 'pause' = pause, "
              "'terminate' = end this round.")
        total = len(pending)
        for number, prize in enumerate(pending, start=1):
            self._run_round(prize, number, total)

    def _describe_rules(self, prize: Prize) -> str:
        parts: list[str] = []
        if prize.associated_drawer:
            parts.append(f"Lottery person: {prize.associated_drawer}")
        if prize.associated_drawer == LI_BIN:
            parts.append("Special rule: only previous winners are excluded "
                         "(avoidance groups not applied)")
        else:
            avoid = ", ".join(prize.avoid_groups) or "none"
            parts.append(f"Avoidance groups: {avoid}")
        if prize.associated_drawer == MA_JIAQI and self.lottery is not None \
                and self.lottery.is_cheng_ru_protection_active():
            parts.append(f"Fallback active: pool limited to {CHENG_RU_GROUP} members")
        parts.append("Previous winners are always excluded")
        return "; ".join(parts)

    def _run_round(self, prize: Prize, number: int, total: int) -> None:
        assert self.lottery is not None
        print(f"\n===== Round {number}/{total}: {prize.name} =====")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {self._describe_rules(prize)}")

        self.lottery.start_round(prize)
        round_winners: list[Winner] = []
        try:
            if self.lottery.available_count() == 0:
                print("No eligible participants for this round. Round skipped.")
                return

            while len(round_winners) < prize.quantity:
                if self.lottery.available_count() == 0:
                    print("No more eligible participants; round ends early.")
                    break

                command = self._ask(
                    "Press Enter to draw next, or type pause/terminate: "
                ).strip().lower()

                if command == "pause":
                    if self._pause_loop():
                        print("Round terminated.")
                        break
                    continue
                if command == "terminate":
                    print("Round terminated by operator.")
                    break
                if command != "":
                    print("Unknown command. Use Enter, 'pause' or 'terminate'.")
                    continue

                position = len(round_winners) + 1
                print(f"Currently drawing the {_ordinal(position)} winner...")
                winner = self.lottery.draw_next()
                if winner is None:
                    print("No winner could be drawn; round ends.")
                    break
                round_winners.append(winner)
                user = winner.user
                print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
        finally:
            self.lottery.finish_round()
            self.completed_prizes.add(prize.name)

        print(f"\nRound results for {prize.name} (winning order):")
        if not round_winners:
            print("  (no winners)")
        for index, winner in enumerate(round_winners, start=1):
            print(f"  {index}. {winner.user.name} ({winner.user.department})")
        if len(round_winners) < prize.quantity:
            print(f"Note: {len(round_winners)}/{prize.quantity} winners drawn.")

    def _pause_loop(self) -> bool:
        """Pause the lottery. Returns True if the operator terminates the round."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = self._ask("> ").strip().lower()
            if command == "continue":
                print("Lottery resumed.")
                return False
            if command == "terminate":
                return True
            print("Please type 'continue' or 'terminate'.")

    # ----- results -------------------------------------------------------
    def menu_results(self) -> None:
        if self.lottery is None:
            print("No lottery has been run yet.")
            return
        prizes = sort_prizes_by_level(self.prize_manager.get_prizes())
        winners_map = self.lottery.result_manager.get_winners_by_prize(prizes)
        print("\n========== Winner Summary ==========")
        total = 0
        for prize in prizes:
            winners = winners_map.get(prize.name, [])
            print(f"\n{prize.name}")
            if not winners:
                print("  (no winners)")
            for index, winner in enumerate(winners, start=1):
                total += 1
                print(
                    f"  {index}. {winner.user.name} ({winner.user.department}) "
                    f"- {winner.timestamp}"
                )
        print(f"\nTotal winners: {total}")

    def menu_export(self) -> None:
        if self.lottery is None:
            print("No lottery results to export.")
            return
        success, message = self.lottery.result_manager.export_to_csv(
            self.prize_manager.get_prizes()
        )
        print(message)


def main() -> None:
    """Start the interactive lottery system."""
    LotterySystemCLI().run()
