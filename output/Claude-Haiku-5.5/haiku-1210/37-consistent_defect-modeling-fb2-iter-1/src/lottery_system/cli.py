"""Command-line interaction for the lottery system."""

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.result_manager import ResultManager
from lottery_system.utils import ordinal


class LotteryCLI:
    """Interactive command-line controller."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery_manager: LotteryManager | None = None

    # ------------------------------------------------------------------ main loop
    def run(self):
        print("=" * 60)
        print("  Company Team Building Smart Lottery System")
        print("=" * 60)
        while True:
            print("\n--- Main Menu ---")
            print("1. Load participant list")
            print("2. View department groups")
            print("3. Configure prizes")
            print("4. Start lottery")
            print("5. Results and export")
            print("0. Exit")
            choice = input("Select an option: ").strip()
            if choice == "1":
                self.menu_load_list()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.menu_prizes()
            elif choice == "4":
                self.run_lottery()
            elif choice == "5":
                self.menu_results()
            elif choice == "0":
                print("Goodbye!")
                break
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------ list management
    def menu_load_list(self):
        print("\n1. Load built-in default list")
        print("2. Upload custom txt list (each line: Name,Department Group)")
        print("0. Back")
        choice = input("Select an option: ").strip()
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = input("Enter the txt file path: ").strip().strip('"')
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return
        self._review_and_confirm(users, errors)

    def _review_and_confirm(self, users, errors):
        if errors:
            print(f"\nFound {len(errors)} format error(s):")
            for err in errors:
                print(f"  - {err}")

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"\nFound {len(duplicates)} duplicate name(s):")
            for dup in duplicates:
                print(f"  - Duplicate: {dup.name} ({dup.department})")

        if not errors and not duplicates:
            self._accept_list(valid)
            print(f"Loaded {len(valid)} participant(s) successfully.")
            return

        if not valid:
            print("No valid participants remain. Upload cancelled.")
            return

        print(
            f"\n1. Remove invalid data and keep {len(valid)} valid participant(s)"
            "\n2. Terminate upload"
        )
        choice = input("Select an option: ").strip()
        if choice == "1":
            self._accept_list(valid)
            print(f"Loaded {len(valid)} participant(s) after removing invalid data.")
        else:
            print("Upload terminated; previous list kept.")

    def _accept_list(self, users):
        self.users = list(users)
        self.lottery_manager = None

    def show_groups(self):
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for dept, count in info.items():
            print(f"  {dept}: {count} person(s)")
        print(f"Total: {len(self.users)} participant(s), {len(info)} group(s)")

    # ----------------------------------------------------------- prize management
    def menu_prizes(self):
        while True:
            print("\n--- Prize Configuration ---")
            print("1. Load preset prizes")
            print("2. Add custom prize")
            print("3. Edit avoidance groups / lottery person of a prize")
            print("4. Adjust prize sequence")
            print("5. View prizes")
            print("0. Back")
            choice = input("Select an option: ").strip()
            if choice == "1":
                for err in self.prize_manager.load_default_prizes():
                    print(f"  - {err}")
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
                break
            else:
                print("Invalid option.")

    def _show_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize sequence:")
        for idx, prize in enumerate(prizes, 1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {idx}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoidance groups: {groups}"
            )

    def _read_int(self, prompt, minimum=1):
        raw = input(prompt).strip()
        try:
            value = int(raw)
        except ValueError:
            return None
        return value if value >= minimum else None

    def _add_custom_prize(self):
        name = input("Prize name: ").strip()
        if not name:
            print("Prize name cannot be empty.")
            return
        quantity = self._read_int("Prize quantity (positive integer): ")
        if quantity is None:
            print("Invalid quantity.")
            return
        avoid_groups = self._select_groups()
        drawer = input("Associated lottery person (blank for none): ").strip() or None
        try:
            self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _edit_prize_rules(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        idx = self._read_int("Enter the prize number to edit: ")
        if idx is None or idx > len(prizes):
            print("Invalid prize number.")
            return
        prize = prizes[idx - 1]
        avoid_groups = self._select_groups()
        drawer = input("Associated lottery person (blank for none): ").strip() or None
        self.prize_manager.update_rules(prize.name, avoid_groups, drawer)
        print(f"Rules for '{prize.name}' updated.")

    def _reorder_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = input("Enter the new sequence as serial numbers (e.g. 3 1 2): ").strip()
        tokens = raw.replace(",", " ").split()
        try:
            order = [int(t) for t in tokens]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
            self._show_prizes()
        else:
            print("Invalid sequence: each serial number from 1 to "
                  f"{len(prizes)} must appear exactly once.")

    def _select_groups(self) -> list[str]:
        if not self.users:
            print("No participant list loaded; avoidance groups are unavailable.")
            return []
        groups = sorted(self.list_manager.get_group_info(self.users).keys())
        print("Available department groups:")
        for i, group in enumerate(groups, 1):
            print(f"  {i}. {group}")
        raw = input("Enter avoidance group numbers separated by commas (blank for none): ").strip()
        selected: list[str] = []
        for token in raw.replace(" ", ",").split(","):
            token = token.strip()
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(groups):
                group = groups[int(token) - 1]
                if group not in selected:
                    selected.append(group)
            else:
                print(f"Ignored invalid group number: {token}")
        return selected

    # ---------------------------------------------------------------- lottery run
    def run_lottery(self):
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        self.lottery_manager = LotteryManager(self.users)
        self.result_manager = ResultManager()
        print("\nLottery starts!")
        print("At each draw: press Enter to draw, type 'pause' to pause, "
              "or 'terminate' to end the current round.")

        for round_no, prize in enumerate(prizes, 1):
            self._run_round(round_no, len(prizes), prize)

        print("\n" + "=" * 60)
        print("Lottery finished. Final winner list:")
        self._print_summary(prizes)

    def _run_round(self, round_no, total_rounds, prize: Prize):
        print("\n" + "=" * 60)
        print(f"Round {round_no}/{total_rounds}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {self.lottery_manager.describe_rules(prize)}")
        print("=" * 60)

        round_winners = []
        for i in range(1, prize.quantity + 1):
            command = self._prompt_command()
            if command == "terminate":
                print("Round terminated; remaining draws skipped.")
                break
            print(f"Currently drawing the {ordinal(i)} winner...")
            winner = self.lottery_manager.draw(prize)
            if winner is None:
                print("No eligible participants remain for this prize; round ends.")
                break
            record = self.result_manager.add_winner(winner, prize)
            round_winners.append(record)
            print(f"Congratulations {winner.name} ({winner.department}) "
                  f"for winning {prize.name}!")

        print(f"\nRound {round_no} results ({len(round_winners)}/{prize.quantity} drawn):")
        if not round_winners:
            print("  (no winners)")
        for record in round_winners:
            print(f"  #{record.winning_order}: {record.user.name} "
                  f"({record.user.department})")

    def _prompt_command(self) -> str:
        """Return 'draw' or 'terminate' after processing pause/continue commands."""
        while True:
            cmd = input("[Enter] draw next | 'pause' | 'terminate' > ").strip().lower()
            if cmd == "":
                return "draw"
            if cmd == "terminate":
                return "terminate"
            if cmd == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    sub = input("paused > ").strip().lower()
                    if sub == "continue":
                        print("Lottery resumed.")
                        return "draw"
                    if sub == "terminate":
                        return "terminate"
                    print("Unknown command. Use 'continue' or 'terminate'.")
            print("Unknown command. Use Enter, 'pause', or 'terminate'.")

    def _print_summary(self, prizes):
        winners = self.result_manager.get_winners_by_prize(prizes)
        if not any(winners.values()):
            print("No winners yet.")
            return
        for prize_name, prize_winners in winners.items():
            print(f"\n[{prize_name}]")
            if not prize_winners:
                print("  (no winners)")
            for record in prize_winners:
                print(f"  #{record.winning_order}: {record.user.name} "
                      f"({record.user.department})")

    # ------------------------------------------------------------------ results
    def menu_results(self):
        print("\n1. View results")
        print("2. Export results to txt (CSV format)")
        print("0. Back")
        choice = input("Select an option: ").strip()
        prizes = self.prize_manager.get_prizes()
        if choice == "1":
            self._print_summary(prizes)
        elif choice == "2":
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)


def main():
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExited.")
