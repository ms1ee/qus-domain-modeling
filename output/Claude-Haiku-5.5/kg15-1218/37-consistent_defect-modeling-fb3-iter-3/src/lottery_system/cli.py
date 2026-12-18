import re

from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, sort_prizes_by_level


def _ordinal(n):
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Command-line interaction for the lottery process."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users = []

    def _ask(self, prompt=""):
        return input(prompt).strip()

    # ----- main flow -----------------------------------------------------
    def run(self):
        print("=" * 60)
        print("Company Team Building Smart Lottery System")
        print("=" * 60)
        if not self._setup_participants():
            print("Program ended without starting a lottery.")
            return
        self._configure_prizes()
        self._run_lottery()
        self._show_summary()
        self._export_results()
        print("Thank you for using the system.")

    # ----- participants --------------------------------------------------
    def _setup_participants(self):
        while True:
            print("\nSelect participant list source:")
            print("  1. Built-in default team building list")
            print("  2. Upload custom txt list (format: Name,Department Group)")
            print("  0. Exit")
            choice = self._ask("Your choice: ")
            if choice == "0":
                return False
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = self._ask("Enter txt file path: ").strip('"').strip("'")
                users, errors = self.list_manager.load_custom_list(path)
            else:
                print("Invalid choice.")
                continue

            if not users and errors:
                self._print_issues(errors, [])
                continue

            valid, duplicates = self.list_manager.validate_users(users)
            if errors or duplicates:
                self._print_issues(errors, duplicates)
                print("  1. Remove invalid data and continue with valid entries")
                print("  2. Terminate upload and choose another list")
                if self._ask("Your choice: ") != "1":
                    continue

            if not valid:
                print("No valid participants found.")
                continue

            self.users = valid
            break

        print(f"\nLoaded {len(self.users)} participants.")
        self._show_group_info()
        return True

    def _print_issues(self, errors, duplicates):
        print("\nValidation issues:")
        for error in errors:
            print(f"  [Error] {error}")
        for dup in duplicates:
            print(f"  [Duplicate] {dup.name} ({dup.department}) - duplicate name, removed")

    def _show_group_info(self):
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for group, count in info.items():
            print(f"  {group}: {count} people")

    # ----- prize configuration ------------------------------------------
    def _configure_prizes(self):
        print("\n=== Prize Configuration ===")
        if self._ask("Load preset prizes? (y/n) [y]: ").lower() in ("", "y", "yes"):
            for error in self.prize_manager.load_default_prizes():
                print(f"  [Note] {error}")
        while True:
            print("\nPrize menu:")
            print("  1. Add custom prize")
            print("  2. Set avoidance groups for a prize")
            print("  3. Reorder prizes")
            print("  4. Show prizes")
            print("  5. Show department groups")
            print("  6. Start lottery")
            choice = self._ask("Your choice: ")
            if choice == "1":
                self._add_custom_prize()
            elif choice == "2":
                self._set_avoid_groups()
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "4":
                self._show_prizes()
            elif choice == "5":
                self._show_group_info()
            elif choice == "6":
                if not self.prize_manager.get_prizes():
                    print("Please add at least one prize first.")
                    continue
                break
            else:
                print("Invalid choice.")

    def _available_groups(self):
        return list(self.list_manager.get_group_info(self.users).keys())

    def _choose_groups(self):
        groups_all = self._available_groups()
        print("Available department groups:")
        for index, group in enumerate(groups_all, start=1):
            print(f"  {index}. {group}")
        text = self._ask("Avoidance groups (numbers or names, comma separated; blank = none): ")
        if not text:
            return []
        chosen = []
        for token in re.split(r"[,，]", text):
            token = token.strip()
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(groups_all):
                chosen.append(groups_all[int(token) - 1])
                continue
            match = next((g for g in groups_all if g.casefold() == token.casefold()), None)
            if match:
                chosen.append(match)
            else:
                print(f"  Unknown group ignored: {token}")
        return list(dict.fromkeys(chosen))

    def _add_custom_prize(self):
        name = self._ask("Prize name: ")
        if not name:
            print("Prize name cannot be empty.")
            return
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        drawer = self._ask("Associated lottery person (blank for none): ") or None
        groups = self._choose_groups()
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize added: {name}")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _show_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nCurrent prize sequence:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) or "None"
            drawer = prize.associated_drawer or "None"
            print(f"  {index}. {prize.name} | quantity {prize.quantity} | "
                  f"drawer: {drawer} | avoid: {avoid}")

    def _set_avoid_groups(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask("Enter prize serial number: ")
        if not text.isdigit() or not (1 <= int(text) <= len(prizes)):
            print("Invalid serial number.")
            return
        prize = prizes[int(text) - 1]
        groups = self._choose_groups()
        self.prize_manager.update_avoid_groups(prize.name, groups)
        print(f"Avoidance groups updated for {prize.name}.")

    def _reorder_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask("Enter new order as serial numbers (e.g. 3 1 2): ")
        try:
            order = [int(t) for t in re.split(r"[\s,]+", text) if t]
        except ValueError:
            print("Invalid input; use serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
        else:
            print("Invalid order; each serial number must appear exactly once.")

    # ----- lottery process -----------------------------------------------
    def _run_lottery(self):
        prizes = self.prize_manager.get_prizes()
        lottery = LotteryManager(self.users)
        print("\n=== Lottery Start ===")
        for number, prize in enumerate(prizes, start=1):
            self._run_round(lottery, number, len(prizes), prize)

    def _run_round(self, lottery, number, total, prize):
        print(f"\n--- Round {number}/{total}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {lottery.describe_rule(prize)}")

        round_winners = []
        paused = False
        while len(round_winners) < prize.quantity:
            if paused:
                cmd = self._ask("[PAUSED] Type 'continue' to resume or 'terminate' to end this round: ").lower()
                if cmd == "continue":
                    paused = False
                    print("Lottery resumed.")
                elif cmd == "terminate":
                    print("Round terminated. Skipping remaining draws of this round.")
                    break
                else:
                    print("Lottery is paused. Type 'continue' or 'terminate'.")
                continue

            position = _ordinal(len(round_winners) + 1)
            cmd = self._ask(
                f"Press Enter to draw the {position} winner, or type 'pause' / 'terminate': "
            ).lower()
            if cmd == "pause":
                paused = True
                print("Lottery paused.")
                continue
            if cmd == "terminate":
                print("Round terminated. Skipping remaining draws of this round.")
                break
            if cmd:
                print("Unknown command.")
                continue

            print(f"Currently drawing the {position} winner...")
            user = lottery.draw(prize)
            if user is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        print(f"\nRound {number} results ({prize.name}):")
        if round_winners:
            for winner in round_winners:
                print(f"  {winner.prize_order}. {winner.user.name} ({winner.user.department})")
        else:
            print("  (no winners drawn)")

    # ----- summary and export --------------------------------------------
    def _show_summary(self):
        prizes = sort_prizes_by_level(self.prize_manager.get_prizes())
        winners_map = self.result_manager.get_winners_by_prize(prizes)
        print("\n=== Final Winner List ===")
        for prize in prizes:
            print(f"\n[{prize.name}] (quantity {prize.quantity})")
            entries = winners_map.get(prize.name, [])
            if not entries:
                print("  (no winners)")
            for winner in entries:
                print(f"  {winner.prize_order}. {winner.user.name} "
                      f"({winner.user.department}) - {prize.name}")

    def _export_results(self):
        if self._ask("\nExport winner list to file? (y/n) [y]: ").lower() not in ("", "y", "yes"):
            return
        prizes = self.prize_manager.get_prizes()
        success, message = self.result_manager.export_to_csv(prizes)
        print(message)
