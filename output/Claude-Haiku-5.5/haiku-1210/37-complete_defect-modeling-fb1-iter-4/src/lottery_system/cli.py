"""Command-line interaction for the lottery process."""
from lottery_system.config import LI_BIN, CHEN_QIXIAN, JIN_DUO, MA_JIAQI
from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ordinal(n: int) -> str:
    """Return the English ordinal form of a positive integer, e.g. 1st, 2nd, 11th."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _ask(prompt: str) -> str:
    return input(prompt).strip()


class LotteryCLI:
    """Interactive controller for the whole lottery process."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.groups: list[str] = []
        self.lottery_manager: LotteryManager | None = None

    # ------------------------------------------------------------------ flow
    def run(self) -> None:
        print("=== Company Team Building Smart Lottery System ===")
        if not self._setup_participants():
            print("Goodbye.")
            return
        if not self._prize_menu():
            print("Goodbye.")
            return

    # ----------------------------------------------------- participant setup
    def _setup_participants(self) -> bool:
        while True:
            print("\n[Participant List]")
            print("  1. Use built-in default list")
            print("  2. Upload custom txt list (each line: Name,Department Group)")
            print("  0. Exit")
            choice = _ask("Select: ")
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
                for error in errors:
                    print(error)
            elif choice == "2":
                users = self._load_custom_list()
                if users is None:
                    continue
            elif choice == "0":
                return False
            else:
                print("Invalid option.")
                continue

            if not users:
                print("No valid participants loaded.")
                continue
            self.users = users
            self._show_groups()
            return True

    def _load_custom_list(self) -> list[User] | None:
        path = _ask("Enter path of the txt file: ")
        if not path:
            print("No path entered.")
            return None

        users, errors = self.list_manager.load_custom_list(path)
        for error in errors:
            print(error)
        valid, duplicates = self.list_manager.validate_users(users)

        if duplicates:
            print("Duplicate names detected (later entries will be removed):")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")

        if errors or duplicates:
            while True:
                print("Enter 'r' to remove invalid/duplicate data and continue,")
                action = _ask("or 't' to terminate the upload: ").lower()
                if action == "t":
                    print("Upload terminated.")
                    return None
                if action == "r":
                    users = valid
                    break
                print("Invalid option.")

        if not valid:
            print("No valid participants remain after verification.")
            return None
        return valid

    def _show_groups(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        self.groups = list(info.keys())
        print(f"\nLoaded {len(self.users)} participants. Department groups:")
        for index, (department, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {department}: {count} people")

    # ------------------------------------------------------------ prize menu
    def _prize_menu(self) -> bool:
        """Returns True if the lottery was run, False if the user exited."""
        while True:
            print("\n[Prize Configuration]")
            print("  1. Load preset prize library")
            print("  2. Add custom prize")
            print("  3. Set avoidance groups for a prize")
            print("  4. Set associated lottery person for a prize")
            print("  5. Adjust prize sequence")
            print("  6. View prizes")
            print("  7. Start lottery")
            print("  0. Exit")
            choice = _ask("Select: ")

            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(error)
                else:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._set_avoid_groups()
            elif choice == "4":
                self._set_drawer()
            elif choice == "5":
                self._reorder()
            elif choice == "6":
                self._print_prizes()
            elif choice == "7":
                if not self.prize_manager.get_prizes():
                    print("Please add at least one prize first.")
                    continue
                self._run_lottery()
                return True
            elif choice == "0":
                return False
            else:
                print("Invalid option.")

    def _add_custom_prize(self) -> None:
        name = _ask("Prize name: ")
        quantity = self._ask_positive_int("Quantity: ")
        print(f"Known lottery persons: {CHEN_QIXIAN}, {JIN_DUO}, {MA_JIAQI}, {LI_BIN}")
        drawer = _ask("Associated lottery person (blank for none): ")
        try:
            prize = self.prize_manager.add_prize(name, quantity, [], drawer or None)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize '{prize.name}' added.")
        if _ask("Set avoidance groups now? (y/n): ").lower() in ("y", "yes"):
            index = len(self.prize_manager.get_prizes()) - 1
            self.prize_manager.set_avoid_groups(index, self._select_groups())

    def _set_avoid_groups(self) -> None:
        index = self._ask_prize_index()
        if index is None:
            return
        groups = self._select_groups()
        self.prize_manager.set_avoid_groups(index, groups)
        print("Avoidance groups updated.")

    def _set_drawer(self) -> None:
        index = self._ask_prize_index()
        if index is None:
            return
        drawer = _ask("Associated lottery person (blank for none): ")
        self.prize_manager.set_associated_drawer(index, drawer or None)
        print("Associated lottery person updated.")

    def _reorder(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes to reorder.")
            return
        self._print_prizes()
        raw = _ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            print("Invalid order: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
            self._print_prizes()
        else:
            print("Invalid order: each serial number must appear exactly once.")

    def _print_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nCurrent prize sequence:")
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "None"
            print(f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                  f"Lottery person: {drawer} | Avoid groups: {groups}")

    def _ask_prize_index(self) -> int | None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return None
        self._print_prizes()
        raw = _ask("Enter prize number: ")
        if not raw.isdigit() or not 1 <= int(raw) <= len(prizes):
            print("Invalid prize number.")
            return None
        return int(raw) - 1

    def _select_groups(self) -> list[str]:
        """Let the user pick department groups by number or name. Blank means none."""
        print("Available department groups:")
        for index, group in enumerate(self.groups, start=1):
            print(f"  {index}. {group}")
        while True:
            raw = _ask("Enter group numbers separated by commas (blank for none): ")
            if not raw:
                return []
            selected: list[str] = []
            valid = True
            for token in (part.strip() for part in raw.split(",")):
                if not token:
                    continue
                if token.isdigit() and 1 <= int(token) <= len(self.groups):
                    group = self.groups[int(token) - 1]
                else:
                    matches = [g for g in self.groups if g.casefold() == token.casefold()]
                    if not matches:
                        valid = False
                        print(f"Unknown group: {token}")
                        break
                    group = matches[0]
                if group not in selected:
                    selected.append(group)
            if valid:
                return selected

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = _ask(prompt)
            if raw.isdigit() and int(raw) > 0:
                return int(raw)
            print("Please enter a positive integer.")

    # ------------------------------------------------------------ lottery run
    def _run_lottery(self) -> None:
        self.lottery_manager = LotteryManager(self.users)
        prizes = self.prize_manager.get_prizes()
        total = len(prizes)
        print("\n########## Lottery Start ##########")
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, total, prize)
        print("\n########## Lottery Finished ##########")
        self._show_summary(prizes)

    def _run_round(self, round_no: int, total: int, prize) -> None:
        assert self.lottery_manager is not None
        print(f"\n===== Round {round_no}/{total}: {prize.name} =====")
        print(f"Quantity: {prize.quantity}")
        print(f"Lottery person: {prize.associated_drawer or 'None'}")
        print(f"Rules: {self.lottery_manager.describe_rules(prize)}")

        if self.lottery_manager.count_eligible(prize) == 0:
            print("No eligible participants for this round. Round skipped.")
            self.lottery_manager.record_round_result(prize, [])
            return

        round_winners = []
        drawn = 0
        while drawn < prize.quantity:
            command = _ask(
                f"[{prize.name}] Press Enter to draw winner #{drawn + 1}, "
                "or type 'pause' / 'terminate': "
            ).lower()
            if command == "terminate":
                print("Current round terminated by operator.")
                break
            if command == "pause":
                if not self._pause_loop():
                    break
                continue
            if command == "continue":
                print("Lottery is not paused.")
                continue
            if command:
                print(f"Unknown command: '{command}'.")
                continue

            if self.lottery_manager.count_eligible(prize) == 0:
                print("No more eligible participants. Round ends.")
                break

            drawn += 1
            print(f"Currently drawing the {ordinal(drawn)} winner...")
            user = self.lottery_manager.draw_one(prize)
            if user is None:
                print("No more eligible participants. Round ends.")
                drawn -= 1
                break
            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        self.lottery_manager.record_round_result(prize, [w.user for w in round_winners])

        print(f"\n--- Results of {prize.name} ---")
        if not round_winners:
            print("No winners in this round.")
        for winner in round_winners:
            print(f"  {winner.winning_order}. {winner.user.name} ({winner.user.department})")

    def _pause_loop(self) -> bool:
        """Wait while paused. Returns True to resume, False if the round is terminated."""
        print("Lottery PAUSED. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = _ask("[PAUSED] > ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                print("Current round terminated by operator.")
                return False
            print("Please type 'continue' or 'terminate'.")

    def _show_summary(self, prizes) -> None:
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n===== Complete Winner List =====")
        for prize in prizes:
            print(f"{prize.name}:")
            winners = grouped[prize.name]
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  {winner.winning_order}. {winner.user.name} | {winner.user.department}")

        if _ask("\nExport results to file? (y/n): ").lower() in ("y", "yes"):
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)


def main() -> int:
    """Program entry point."""
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting system.")
        return 1
    return 0
