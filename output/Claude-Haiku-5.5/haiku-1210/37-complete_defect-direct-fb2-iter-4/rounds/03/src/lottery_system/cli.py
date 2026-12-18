"""Command-line interaction for the lottery system."""

from lottery_system.constants import LI_BIN, MA_JIAQI, normalize_text
from lottery_system.models import Prize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotterySystemCLI:
    """Interactive text menu controlling the whole lottery process."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users = []

    # ----- basic helpers -------------------------------------------------
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    def _ask_int(self, prompt: str, minimum: int = 1) -> int:
        while True:
            raw = self._ask(prompt)
            try:
                value = int(raw)
            except ValueError:
                print("Please enter an integer.")
                continue
            if value < minimum:
                print(f"Value must be at least {minimum}.")
                continue
            return value

    # ----- main loop -----------------------------------------------------
    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 60)
        while True:
            self._print_main_menu()
            choice = self._ask("Select an option: ")
            if choice == "1":
                self.load_user_list()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.prize_config_menu()
            elif choice == "4":
                self.reorder_prizes_menu()
            elif choice == "5":
                self.start_lottery()
            elif choice == "6":
                self.show_results()
            elif choice == "0":
                print("Goodbye!")
                break
            else:
                print("Invalid option, please try again.")

    @staticmethod
    def _print_main_menu() -> None:
        print("\n----- Main Menu -----")
        print("1. Load participant list")
        print("2. View department groups")
        print("3. Prize configuration")
        print("4. View / reorder prize sequence")
        print("5. Start lottery")
        print("6. View results / export")
        print("0. Exit")

    # ----- list management -----------------------------------------------
    def load_user_list(self) -> None:
        print("\n1. Built-in default team building list")
        print("2. Upload custom txt list (format: Name,Department Group)")
        print("0. Cancel")
        choice = self._ask("Select: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter the txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        valid, duplicates = self.list_manager.validate_users(users)
        problems = list(errors)
        problems += [f"Duplicate name: '{u.name}' ({u.department})" for u in duplicates]

        if problems:
            print("Verification found the following problems:")
            for problem in problems:
                print(f"  - {problem}")
            while True:
                answer = self._ask(
                    "Enter 'r' to remove invalid/duplicate entries and continue, "
                    "or 't' to terminate upload: ").lower()
                if answer == "r":
                    break
                if answer == "t":
                    print("Upload terminated. Current list is unchanged.")
                    return
                print("Please enter 'r' or 't'.")

        if not valid:
            print("No valid users found. List not loaded.")
            return
        self.users = valid
        print(f"Loaded {len(valid)} participants.")

    def show_groups(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for dept, count in sorted(info.items()):
            print(f"  {dept}: {count} people")

    # ----- prize configuration -------------------------------------------
    def prize_config_menu(self) -> None:
        while True:
            print("\n----- Prize Configuration -----")
            print("1. Load preset prize library")
            print("2. Add custom prize")
            print("3. View prizes")
            print("0. Back")
            choice = self._ask("Select: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for err in errors:
                        print(f"  - {err}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.show_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            print("Prize name cannot be empty.")
            return
        quantity = self._ask_int("Quantity: ", minimum=1)
        raw_groups = self._ask("Avoid groups (comma-separated, blank for none): ")
        avoid_groups = [g.strip() for g in raw_groups.split(",") if g.strip()]
        drawer = self._ask("Associated lottery person (blank for none): ") or None
        try:
            self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
            print("Prize added.")
        except ValueError as e:
            print(f"Error: {e}")

    def show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nCurrent prize sequence:")
        for idx, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "not specified"
            print(f"  {idx}. {prize.name} | Quantity: {prize.quantity} | "
                  f"Lottery person: {drawer} | Avoid groups: {groups}")

    def reorder_prizes_menu(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.show_prizes()
        raw = self._ask("Enter new order as serial numbers separated by spaces "
                        "(e.g. 2 1 3), blank to cancel: ")
        if not raw:
            return
        try:
            order = [int(x) for x in raw.split()]
        except ValueError:
            print("Invalid input: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
            self.show_prizes()
        else:
            print(f"Invalid order. Please use each number from 1 to {len(prizes)} exactly once.")

    # ----- lottery process -----------------------------------------------
    def _describe_rules(self, prize: Prize, lm: LotteryManager) -> str:
        parts = []
        drawer = prize.associated_drawer
        parts.append(f"Lottery person: {drawer}" if drawer else "Lottery person: not specified")
        if drawer and normalize_text(drawer) == normalize_text(LI_BIN):
            parts.append("Special rule: only previous winners are excluded "
                         "(group avoidance not applied)")
        else:
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            parts.append(f"Avoid groups: {groups}")
        parts.append("previous winners excluded")
        if drawer and normalize_text(drawer) == normalize_text(MA_JIAQI):
            if lm.is_fallback_active():
                parts.append("Cheng Ru Group protection ACTIVE: only Cheng Ru Group "
                             "members are eligible (if any remain)")
            else:
                parts.append("Cheng Ru Group protection triggers if the last two "
                             "Chen Qixian/Jin Duo rounds had no Cheng Ru Group winner")
        return "; ".join(parts)

    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        lm = LotteryManager(self.users)
        print("\nThe lottery begins!")
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            self._run_round(lm, prize, index, total)

        print("\n========== Lottery Finished: Winner Summary ==========")
        self._print_summary(prizes)

    def _run_round(self, lm: LotteryManager, prize: Prize, index: int, total: int) -> None:
        print(f"\n===== Round {index}/{total}: {prize.name} =====")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {self._describe_rules(prize, lm)}")
        lm.start_round(prize)

        drawn = 0
        terminated = False
        while drawn < prize.quantity:
            cmd = self._ask("Press Enter to draw, or type 'pause' / 'terminate': ").lower()
            if cmd == "terminate":
                terminated = True
                break
            if cmd == "pause":
                if self._handle_pause():
                    terminated = True
                    break
                continue
            if cmd:
                print("Unknown command.")
                continue

            print(f"Currently drawing the {_ordinal(drawn + 1)} winner...")
            user = lm.draw_next(prize)
            if user is None:
                print("No eligible candidates remain for this round.")
                break
            drawn += 1
            self.result_manager.add_winner(user, prize)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        round_winners = lm.finish_round(prize)
        if terminated:
            print("Round terminated; remaining winners of this round are skipped.")
        if round_winners:
            print(f"Round results for {prize.name} (in winning order):")
            for pos, user in enumerate(round_winners, start=1):
                print(f"  {pos}. {user.name} ({user.department})")
        else:
            print("No winners were drawn in this round.")

    def _handle_pause(self) -> bool:
        """Pause the lottery. Returns True if the round should be terminated."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            cmd = self._ask("(paused) > ").lower()
            if cmd == "continue":
                print("Lottery resumed.")
                return False
            if cmd == "terminate":
                return True
            print("Please type 'continue' or 'terminate'.")

    # ----- results -------------------------------------------------------
    def _print_summary(self, prizes) -> None:
        grouped = self.result_manager.get_winners_by_prize(prizes)
        for prize in prizes:
            print(f"{prize.name}:")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  - {winner.user.name} ({winner.user.department})")

    def show_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\n========== Winner List ==========")
        self._print_summary(prizes)
        answer = self._ask("Export winner list to txt (CSV format)? (y/n): ").lower()
        if answer == "y":
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)


def main() -> None:
    cli = LotterySystemCLI()
    try:
        cli.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExited.")
