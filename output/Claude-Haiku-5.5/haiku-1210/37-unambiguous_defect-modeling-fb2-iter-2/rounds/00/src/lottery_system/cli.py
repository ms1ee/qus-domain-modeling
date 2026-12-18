"""Command-line interface controlling the lottery process."""

import re

from lottery_system.models import CHEN_QIXIAN, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


DRAWER_CHOICES = [CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN]


def _ask(prompt):
    """Read a stripped line of user input."""
    return input(prompt).strip()


def ordinal(n):
    """Return the English ordinal form of n (1st, 2nd, 3rd, 11th...)."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def parse_int_list(text):
    """Parse whitespace/comma separated integers. Returns None if invalid."""
    tokens = [t for t in re.split(r"[,\s]+", text.strip()) if t]
    if not tokens:
        return None
    try:
        return [int(t) for t in tokens]
    except ValueError:
        return None


class LotteryCLI:
    """Interactive console application."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users = []
        self.lottery_manager = None
        self.list_loaded = False

    # ------------------------------------------------------------------ main
    def run(self):
        print("=== Company Team Building Smart Lottery System ===")
        handlers = {
            "1": self._menu_load_list,
            "2": self._show_groups,
            "3": self._menu_prizes,
            "4": self._menu_reorder_prizes,
            "5": self._run_lottery,
            "6": self._show_results,
        }
        while True:
            print("\n--- Main Menu ---")
            print("1. Load participant list")
            print("2. View department groups")
            print("3. Configure prizes")
            print("4. Reorder prizes")
            print("5. Start lottery")
            print("6. View winner list / export")
            print("0. Exit")
            choice = _ask("Select an option: ")
            if choice == "0":
                print("Goodbye!")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    # ------------------------------------------------------- list management
    def _menu_load_list(self):
        if self.result_manager.get_all_winners():
            print("The lottery has already started; the participant list cannot be changed.")
            return

        print("\n1. Built-in default list")
        print("2. Upload custom txt list (format per line: Name,Department)")
        print("0. Back")
        choice = _ask("Select: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = _ask("Enter the txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self._activate_list(valid)
            return

        print("\nIssues detected in the list:")
        for error in errors:
            print(f"  - {error}")
        for dup in duplicates:
            print(f"  - Duplicate name: {dup.name} ({dup.department})")
        print("Type 'remove' to drop invalid/duplicate data and continue,")
        print("or 'terminate' to abort the upload.")
        while True:
            command = _ask("> ").lower()
            if command == "remove":
                self._activate_list(valid)
                return
            if command == "terminate":
                print("Upload terminated.")
                return
            print("Invalid command. Type 'remove' or 'terminate'.")

    def _activate_list(self, users):
        if not users:
            print("No valid participants available.")
            return
        self.users = list(users)
        self.lottery_manager = LotteryManager(self.users)
        self.list_loaded = True
        print(f"Participant list loaded: {len(self.users)} valid participants.")
        self._show_groups()

    def _show_groups(self):
        if not self.list_loaded:
            print("Please load the participant list first.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nCurrent department groups:")
        for department in sorted(info):
            print(f"  {department}: {info[department]} people")
        print(f"Total groups: {len(info)}")

    def _select_groups(self):
        """Interactively select avoidance groups. Returns list[str]."""
        if not self.list_loaded:
            print("No participant list loaded; no avoidance groups can be selected.")
            return []
        groups = sorted(self.list_manager.get_group_info(self.users))
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        text = _ask("Select avoid groups by number or name, comma-separated (blank for none): ")
        selected = []
        for token in text.split(","):
            token = token.strip()
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(groups):
                group = groups[int(token) - 1]
            elif token in groups:
                group = token
            else:
                print(f"Ignored unknown group: {token}")
                continue
            if group not in selected:
                selected.append(group)
        return selected

    # ----------------------------------------------------------- prize config
    def _print_prizes(self):
        prizes = self.prize_manager.get_prizes()
        print("\nCurrent prize sequence:")
        if not prizes:
            print("  (no prizes configured)")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) or "-"
            drawer = prize.associated_drawer or "-"
            print(f"  {index}. {prize.name} | qty {prize.quantity} | "
                  f"drawer {drawer} | avoid {avoid}")

    def _menu_prizes(self):
        while True:
            self._print_prizes()
            print("\n1. Load preset prize library")
            print("2. Add custom prize")
            print("3. Set avoidance groups for a prize")
            print("4. Set associated lottery person for a prize")
            print("0. Back")
            choice = _ask("Select: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(error)
                if not errors:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                index = self._ask_prize_index()
                if index is not None:
                    groups = self._select_groups()
                    self.prize_manager.set_avoid_groups(index, groups)
                    print("Avoidance groups updated.")
            elif choice == "4":
                index = self._ask_prize_index()
                if index is not None:
                    drawer = self._select_drawer()
                    self.prize_manager.set_associated_drawer(index, drawer)
                    print("Associated lottery person updated.")
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _ask_prize_index(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return None
        text = _ask(f"Prize number (1-{len(prizes)}): ")
        if not text.isdigit() or not 1 <= int(text) <= len(prizes):
            print("Invalid prize number.")
            return None
        return int(text)

    def _ask_positive_int(self, prompt):
        while True:
            text = _ask(prompt)
            if text.isdigit() and int(text) >= 1:
                return int(text)
            print("Please enter a positive integer.")

    def _select_drawer(self):
        print("  0. None")
        for index, name in enumerate(DRAWER_CHOICES, start=1):
            print(f"  {index}. {name}")
        while True:
            text = _ask("Associated lottery person (number, 0 for none): ")
            if text in ("", "0"):
                return None
            if text.isdigit() and 1 <= int(text) <= len(DRAWER_CHOICES):
                return DRAWER_CHOICES[int(text) - 1]
            print("Invalid choice.")

    def _add_custom_prize(self):
        name = _ask("Prize name: ")
        if not name:
            print("Prize name must not be empty.")
            return
        quantity = self._ask_positive_int("Prize quantity: ")
        groups = self._select_groups()
        drawer = self._select_drawer()
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize added: {prize.name}")

    def _menu_reorder_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prizes()
        print("Enter the new order as serial numbers (e.g. '3 1 2').")
        order = parse_int_list(_ask("New order: "))
        if order is None or not self.prize_manager.reorder_prizes(order):
            print("Invalid order. Each prize number must appear exactly once.")
            return
        print("Prize order updated.")
        self._print_prizes()

    # ------------------------------------------------------- lottery process
    def _run_lottery(self):
        if not self.list_loaded or self.lottery_manager is None:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return

        print("\nDuring a round: press Enter to draw the next winner,")
        print("type 'pause' to interrupt, or 'terminate' to end the current round.")
        for round_number, prize in enumerate(prizes, start=1):
            print(f"\n========== Round {round_number}: {prize.name} ==========")
            print(f"Quantity: {prize.quantity}")
            print(f"Rule: {self.lottery_manager.describe_rule(prize)}")
            round_winners = self._run_round(prize)
            self._print_round_results(round_number, round_winners)

        print("\nAll lottery rounds completed.")
        self._show_results()

    def _run_round(self, prize):
        round_winners = []
        while len(round_winners) < prize.quantity:
            command = _ask("[Enter=draw | pause | terminate] > ").lower()
            if command == "terminate":
                print("Current round terminated and skipped.")
                break
            if command == "pause":
                if self._pause_loop():
                    break
                continue
            if command != "":
                print("Unknown command.")
                continue

            position = len(round_winners) + 1
            print(f"Currently drawing the {ordinal(position)} winner...")
            user = self.lottery_manager.draw(prize)
            if user is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) "
                  f"for winning {prize.name}!")
        return round_winners

    def _pause_loop(self):
        """Pause the lottery. Returns True if the round was terminated."""
        print("Lottery paused.")
        while True:
            command = _ask("Type 'continue' to resume or 'terminate' to skip this round: ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return False
            if command == "terminate":
                print("Current round terminated and skipped.")
                return True
            print("Invalid command.")

    def _print_round_results(self, round_number, round_winners):
        print(f"\n--- Results of round {round_number} ---")
        if not round_winners:
            print("No winners in this round.")
            return
        for winner in round_winners:
            print(f"  {winner.winning_order}. {winner.user.name} ({winner.user.department})")

    # --------------------------------------------------------------- results
    def _show_results(self):
        if not self.result_manager.get_all_winners():
            print("No winners yet.")
            return
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n========== Complete Winner List ==========")
        for prize_name, winners in grouped.items():
            if not winners:
                continue
            print(f"\n{prize_name}:")
            for winner in winners:
                print(f"  #{winner.winning_order} {winner.user.name} "
                      f"({winner.user.department})")

        answer = _ask("\nExport the winner list to awards_result_YYYYMMDD.txt? (y/n): ").lower()
        if answer in ("y", "yes"):
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)


def main():
    """Application entry point."""
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the lottery system.")


if __name__ == "__main__":
    main()
