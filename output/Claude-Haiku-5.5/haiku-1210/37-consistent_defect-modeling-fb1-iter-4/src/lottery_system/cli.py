"""Command-line interface for the team building lottery system."""

import re
import time

from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import (
    CHENG_RU_GROUP,
    LI_BIN,
    MA_JIAQI,
    LotteryManager,
)
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


GROUP_SEPARATOR = re.compile(r"[;,]")

MAIN_MENU = """
========== Main Menu ==========
1. Load default team building list
2. Upload custom txt list
3. View department groups
4. Configure prizes
5. Start lottery
6. Export winner list (txt, CSV format)
0. Exit"""

PRIZE_MENU = """
---------- Prize Configuration ----------
1. Load preset prizes
2. Add custom prize
3. Set avoidance groups for a prize
4. Set lottery person for a prize
5. Reorder prizes
6. View prizes
0. Back to main menu"""


def ordinal(number):
    """Return the English ordinal form of a positive integer."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemCLI:
    """Interactive command-line controller."""

    def __init__(self, input_func=input, output_func=print, draw_delay=0.3):
        self._input = input_func
        self._print = output_func
        self.draw_delay = draw_delay
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users = []

    def _ask(self, prompt):
        return self._input(prompt)

    # ----- main loop -------------------------------------------------------

    def run(self):
        self._print("=== Company Team Building Smart Lottery System ===")
        while True:
            self._print(MAIN_MENU)
            try:
                choice = self._ask("Select an option: ").strip()
            except (EOFError, KeyboardInterrupt):
                self._print("\nExiting system.")
                return
            if choice == "1":
                self._load_default_list()
            elif choice == "2":
                self._load_custom_list()
            elif choice == "3":
                self._show_groups()
            elif choice == "4":
                self._configure_prizes()
            elif choice == "5":
                self._start_lottery()
            elif choice == "6":
                self._export_results()
            elif choice == "0":
                self._print("Goodbye!")
                return
            else:
                self._print("Invalid option, please try again.")

    # ----- list management -------------------------------------------------

    def _load_default_list(self):
        users, errors = self.list_manager.load_default_list()
        self._verify_and_apply(users, errors)

    def _load_custom_list(self):
        path = self._ask("Enter the path of the txt list file: ").strip()
        users, errors = self.list_manager.load_custom_list(path)
        self._verify_and_apply(users, errors)

    def _verify_and_apply(self, users, errors):
        for error in errors:
            self._print(f"  {error}")
        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            self._print(f"Duplicate names detected ({len(duplicates)}):")
            for dup in duplicates:
                self._print(f"  Duplicate: {dup.name} ({dup.department})")
        if not errors and not duplicates:
            self._apply_list(valid)
            return True
        if not valid:
            self._print("No valid entries found. Upload terminated.")
            return False
        self._print(
            f"{len(valid)} valid entries, {len(errors)} format error(s), "
            f"{len(duplicates)} duplicate(s)."
        )
        while True:
            choice = self._ask(
                "Enter 'r' to remove invalid/duplicate data and continue, "
                "or 't' to terminate upload: "
            ).strip().lower()
            if choice == "r":
                self._apply_list(valid)
                return True
            if choice == "t":
                self._print("Upload terminated. Previous list is unchanged.")
                return False
            self._print("Please enter 'r' or 't'.")

    def _apply_list(self, users):
        self.users = list(users)
        self.result_manager = ResultManager()
        self._print(f"List loaded successfully: {len(self.users)} participants.")

    def _show_groups(self):
        if not self.users:
            self._print("No participant list loaded.")
            return
        groups = self.list_manager.get_group_info(self.users)
        self._print("Department groups:")
        for department, count in groups.items():
            self._print(f"  {department}: {count} member(s)")
        self._print(f"Total: {len(self.users)} participant(s), {len(groups)} group(s).")

    # ----- prize configuration ---------------------------------------------

    def _configure_prizes(self):
        while True:
            self._print(PRIZE_MENU)
            choice = self._ask("Select an option: ").strip()
            if choice == "1":
                for message in self.prize_manager.load_default_prizes():
                    self._print(message)
                self._print("Preset prizes processed.")
            elif choice == "2":
                self._add_prize()
            elif choice == "3":
                self._set_avoid_groups()
            elif choice == "4":
                self._set_drawer()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "6":
                self._show_prizes()
            elif choice == "0":
                return
            else:
                self._print("Invalid option, please try again.")

    @staticmethod
    def _parse_groups(text):
        return [g.strip() for g in GROUP_SEPARATOR.split(text) if g.strip()]

    def _add_prize(self):
        name = self._ask("Prize name: ").strip()
        if not name:
            self._print("Prize name must not be empty.")
            return
        quantity_text = self._ask("Quantity: ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            self._print("Quantity must be an integer.")
            return
        groups = self._parse_groups(
            self._ask("Avoidance groups (comma-separated, empty for none): ")
        )
        drawer = self._ask("Associated lottery person (empty for none): ").strip() or None
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            self._print(f"Cannot add prize: {exc}")
            return
        self._print(f"Prize '{name}' added.")

    def _show_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        for position, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) or "None"
            self._print(
                f"{position}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {prize.associated_drawer or 'None'} | "
                f"Avoidance groups: {groups}"
            )

    def _ask_position(self, prompt):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return None
        self._show_prizes()
        text = self._ask(prompt).strip()
        try:
            position = int(text)
        except ValueError:
            self._print("Invalid serial number.")
            return None
        if not 1 <= position <= len(prizes):
            self._print("Serial number out of range.")
            return None
        return position

    def _set_avoid_groups(self):
        position = self._ask_position("Enter the serial number of the prize: ")
        if position is None:
            return
        groups = self._parse_groups(
            self._ask("Avoidance groups (comma-separated, empty to clear): ")
        )
        if self.prize_manager.set_avoid_groups(position, groups):
            self._print("Avoidance groups updated.")

    def _set_drawer(self):
        position = self._ask_position("Enter the serial number of the prize: ")
        if position is None:
            return
        drawer = self._ask("Lottery person (empty to clear): ").strip()
        if self.prize_manager.set_associated_drawer(position, drawer):
            self._print("Lottery person updated.")

    def _reorder_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask(
            "Enter the new order as serial numbers separated by spaces (e.g. 2 1 3): "
        )
        try:
            order = [int(token) for token in text.split()]
        except ValueError:
            self._print("Invalid input. Use integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._print("Prize order updated.")
            self._show_prizes()
        else:
            self._print("Invalid order. Each serial number must appear exactly once.")

    # ----- lottery process -------------------------------------------------

    def _start_lottery(self):
        if not self.users:
            self._print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("Please configure prizes first.")
            return
        manager = LotteryManager(self.users)
        self.result_manager = ResultManager()
        self._print("\nLottery started!")
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, len(prizes), manager, prize)
        self._print("\n=== Lottery finished. Complete winner list ===")
        self._show_final_results(prizes)

    @staticmethod
    def _describe_rule(manager, prize):
        if prize.associated_drawer == LI_BIN:
            return ("Special rule for Li Bin: only previous winners are excluded; "
                    "avoidance groups do not apply.")
        parts = ["Previous winners are excluded."]
        if prize.avoid_groups:
            parts.append(
                f"Members of avoidance groups ({', '.join(prize.avoid_groups)}) remain "
                f"eligible but are drawn after other members."
            )
        if prize.associated_drawer == MA_JIAQI:
            state = ("ACTIVE - pool limited to Cheng Ru Group members"
                     if manager.is_fallback_active(prize) else "inactive")
            parts.append(f"Fallback ({CHENG_RU_GROUP} protection): {state}.")
        return " ".join(parts)

    def _run_round(self, round_no, total_rounds, manager, prize):
        self._print(f"\n--- Round {round_no}/{total_rounds} ---")
        self._print(f"Prize: {prize.name} | Quantity: {prize.quantity}")
        self._print(f"Lottery person: {prize.associated_drawer or 'None'}")
        self._print(f"Rule: {self._describe_rule(manager, prize)}")

        round_winners = []
        paused = False
        drawn = 0
        status = "completed"

        while drawn < prize.quantity:
            if paused:
                prompt = ("[PAUSED] Type 'continue' to resume or 'terminate' to skip "
                          "this round: ")
            else:
                prompt = ("Press Enter to draw the next winner, 'pause' to interrupt, "
                          "or 'terminate' to skip this round: ")
            command = self._ask(prompt).strip().lower()

            if paused:
                if command == "continue":
                    paused = False
                    self._print("Lottery resumed.")
                elif command == "terminate":
                    status = "terminated"
                    break
                else:
                    self._print("Lottery is paused. Type 'continue' or 'terminate'.")
                continue

            if command == "pause":
                paused = True
                self._print("Lottery paused.")
            elif command == "continue":
                self._print("Lottery is not paused.")
            elif command == "terminate":
                status = "terminated"
                break
            elif command == "":
                self._print(f"Currently drawing the {ordinal(drawn + 1)} winner...")
                if self.draw_delay > 0:
                    time.sleep(self.draw_delay)
                user = manager.draw(prize)
                if user is None:
                    status = "exhausted"
                    self._print("No eligible participants remain for this prize.")
                    break
                drawn += 1
                winner = self.result_manager.add_winner(user, prize)
                round_winners.append(winner)
                self._print(
                    f"Congratulations {user.name} ({user.department}) for winning "
                    f"{prize.name}!"
                )
            else:
                self._print("Unknown command.")

        if status == "terminated":
            self._print(f"Round terminated early: {drawn} of {prize.quantity} drawn.")
        elif status == "exhausted":
            self._print(f"Round ended: {drawn} of {prize.quantity} drawn.")
        else:
            self._print(f"Round completed: {drawn} of {prize.quantity} drawn.")

        self._print("Round results (winning order):")
        if not round_winners:
            self._print("  No winners in this round.")
        for winner in round_winners:
            self._print(
                f"  {winner.winning_order}. {winner.user.name} "
                f"({winner.user.department}) - {winner.prize_name}"
            )

    def _show_final_results(self, prizes):
        winners = self.result_manager.get_sorted_winners(prizes)
        if not winners:
            self._print("No winners.")
            return
        current_prize = None
        for winner in winners:
            if winner.prize_name != current_prize:
                current_prize = winner.prize_name
                self._print(f"\n{current_prize}:")
            self._print(
                f"  [{winner.winning_order}] {winner.user.name} "
                f"({winner.user.department})"
            )

    # ----- export ----------------------------------------------------------

    def _export_results(self):
        if not self.result_manager.get_winners():
            self._print("No lottery results to export. Run the lottery first.")
            return
        _, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        self._print(message)


def main():
    """Start the interactive lottery system."""
    LotterySystemCLI().run()
