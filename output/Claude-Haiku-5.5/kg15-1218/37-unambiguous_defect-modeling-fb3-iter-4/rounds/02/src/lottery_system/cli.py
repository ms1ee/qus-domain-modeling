"""Command-line interface controlling the whole lottery process."""
from lottery_system.models import LOTTERY_PERSONS, LI_BIN, MA_JIAQI
from lottery_system.services.list_manager import ListManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.result_manager import ResultManager

MENU = """
=== Team Building Smart Lottery System ===
1. Load participant list (default / custom txt)
2. View department groups
3. Prize configuration
4. Start lottery
5. View winner list
6. Export results
0. Exit"""

PRIZE_MENU = """
--- Prize configuration ---
1. Show prizes
2. Add prize
3. Set avoidance groups for a prize
4. Reorder prizes
5. Load preset prizes
0. Back"""


def ask(prompt: str) -> str:
    return input(prompt).strip()


def ordinal(n: int) -> str:
    if 11 <= n % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class App:
    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list = []
        self.lottery: LotteryManager | None = None
        self.results = ResultManager()
        self.lottery_done = False

    # ------------------------------------------------------------------ main loop
    def run(self) -> None:
        print("Welcome to the Team Building Smart Lottery System")
        while True:
            print(MENU)
            choice = ask("Select an option: ")
            if choice == "1":
                self.load_list()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.prize_menu()
            elif choice == "4":
                self.run_lottery()
            elif choice == "5":
                self.show_winners()
            elif choice == "6":
                self.export_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------ list management
    def load_list(self) -> None:
        print("1. Built-in default list")
        print("2. Upload custom txt list (one 'name,department' per line)")
        choice = ask("Select list source: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = ask("Enter txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Invalid choice.")
            return
        self.review_and_accept(users, errors)

    def review_and_accept(self, users, errors) -> None:
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self.accept_list(valid)
            return

        print(f"Validation found {len(errors)} format error(s) "
              f"and {len(duplicates)} duplicate name(s):")
        for error in errors:
            print(f"  {error}")
        for dup in duplicates:
            print(f"  Duplicate - {dup.name} ({dup.department})")

        if not valid:
            print("No valid participants remain. Upload terminated.")
            return

        choice = ask("[R] Remove invalid/duplicate entries and continue  "
                     "[T] Terminate upload: ").lower()
        if choice == "r":
            self.accept_list(valid)
        else:
            print("Upload terminated. Previous list kept.")

    def accept_list(self, valid) -> None:
        self.users = list(valid)
        self.lottery = LotteryManager(self.users)
        self.results = ResultManager()
        self.lottery_done = False
        print(f"Participant list loaded: {len(self.users)} valid participant(s).")

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Current department groups:")
        for department, count in info.items():
            print(f"  {department}: {count} member(s)")
        print(f"Total: {len(self.users)} participant(s)")

    # ------------------------------------------------------------ prize config
    def prize_menu(self) -> None:
        while True:
            print(PRIZE_MENU)
            choice = ask("Select an option: ")
            if choice == "1":
                self.show_prizes()
            elif choice == "2":
                self.add_prize_flow()
            elif choice == "3":
                self.edit_avoidance_flow()
            elif choice == "4":
                self.reorder_flow()
            elif choice == "5":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(error)
                print("Preset prizes loaded.")
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Prizes (lottery order):")
        for index, prize in enumerate(prizes, 1):
            drawer = prize.associated_drawer or "None"
            avoid = ", ".join(prize.avoid_groups) or "None"
            print(f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                  f"lottery person: {drawer} | avoid groups: {avoid}")

    def add_prize_flow(self) -> None:
        name = ask("Prize name: ")
        if not name:
            print("Prize name must not be empty.")
            return
        quantity = self._ask_positive_int("Quantity: ")
        drawer = self._choose_drawer()
        groups = self._choose_groups()
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize added: {name}")
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")

    def edit_avoidance_flow(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.show_prizes()
        raw = ask("Select prize number: ")
        if not raw.isdigit() or not 1 <= int(raw) <= len(prizes):
            print("Invalid prize number.")
            return
        prize = prizes[int(raw) - 1]
        prize.avoid_groups = self._choose_groups()
        print(f"Avoidance groups updated for {prize.name}.")

    def reorder_flow(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.show_prizes()
        raw = ask("Enter new order as serial numbers, e.g. '2 1 3': ")
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            print("Invalid input: please enter numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self.show_prizes()
        else:
            print("Invalid order: every prize number must appear exactly once.")

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = ask(prompt)
            if raw.isdigit() and int(raw) > 0:
                return int(raw)
            print("Please enter a positive integer.")

    def _choose_drawer(self):
        print("Associated lottery person:")
        print("  0. None")
        for index, person in enumerate(LOTTERY_PERSONS, 1):
            print(f"  {index}. {person}")
        while True:
            choice = ask("Select lottery person: ")
            if choice in ("", "0"):
                return None
            if choice.isdigit() and 1 <= int(choice) <= len(LOTTERY_PERSONS):
                return LOTTERY_PERSONS[int(choice) - 1]
            print("Invalid selection.")

    def _choose_groups(self) -> list:
        if not self.users:
            print("No participant list loaded; avoidance groups cannot be selected now.")
            return []
        groups = list(self.list_manager.get_group_info(self.users).keys())
        print("Department groups:")
        for index, group in enumerate(groups, 1):
            print(f"  {index}. {group}")
        while True:
            raw = ask("Select avoidance groups by number (comma separated, blank for none): ")
            if not raw:
                return []
            try:
                indexes = [int(token) for token in raw.split(",") if token.strip()]
            except ValueError:
                print("Please enter numbers separated by commas.")
                continue
            if all(1 <= i <= len(groups) for i in indexes):
                return list(dict.fromkeys(groups[i - 1] for i in indexes))
            print("Invalid group number.")

    # ------------------------------------------------------------ lottery
    def run_lottery(self) -> None:
        if not self.users or self.lottery is None:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return
        if self.lottery_done:
            print("Lottery already completed for this list. Reload the list to restart.")
            return

        print("\n=== Lottery start ===")
        print("Commands at each draw prompt: [Enter] draw next, 'pause', 'terminate'.")
        for index, prize in enumerate(prizes, 1):
            self._run_round(index, prize)
        self.lottery_done = True
        print("\n=== Lottery finished ===")
        self.show_winners()

    def _run_round(self, index: int, prize) -> None:
        print(f"\n--- Round {index}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {self._describe_rules(prize)}")

        self.lottery.begin_round(prize)
        round_winners = []
        terminated = False
        for position in range(1, prize.quantity + 1):
            if self._await_command():
                terminated = True
                break
            print(f"Currently drawing the {ordinal(position)} winner...")
            user = self.lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize.")
                break
            self.results.add_winner(user, prize)
            round_winners.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
        self.lottery.end_round(prize)

        if terminated:
            print("Round terminated manually.")
        print(f"Round results for {prize.name}:")
        if not round_winners:
            print("  (no winners)")
        for position, user in enumerate(round_winners, 1):
            print(f"  {position}. {user.name} ({user.department})")

    def _await_command(self) -> bool:
        """Wait at a draw prompt. Returns True if the current round should terminate."""
        while True:
            command = ask("Press Enter to draw next (or type pause / terminate): ").lower()
            if command == "":
                return False
            if command == "terminate":
                return True
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = ask("(paused) ").lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        return False
                    if resume == "terminate":
                        return True
                    print("Please type 'continue' or 'terminate'.")
            print("Unknown command. Use Enter, 'pause' or 'terminate'.")

    def _describe_rules(self, prize) -> str:
        parts = ["Previous winners excluded"]
        if prize.associated_drawer == LI_BIN:
            parts.append("Lottery person Li Bin: relaxed filtering "
                         "(group avoidance not applied)")
        else:
            if prize.avoid_groups:
                parts.append("Avoided groups: " + ", ".join(prize.avoid_groups))
            else:
                parts.append("No group avoidance")
            if prize.associated_drawer:
                parts.append(f"Lottery person: {prize.associated_drawer}")
            else:
                parts.append("No specific lottery person")
        if self.lottery is not None and self.lottery.fallback_active(prize):
            parts.append("Cheng Ru group protection active: pool limited to Cheng Ru group members")
        return "; ".join(parts)

    # ------------------------------------------------------------ results
    def show_winners(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes or not self.results.winners:
            print("No winners yet.")
            return
        grouped = self.results.get_winners_by_prize(prizes)
        print("\n=== Winner list ===")
        for prize_name, winners in grouped.items():
            print(f"{prize_name}:")
            if not winners:
                print("  (no winners)")
            for position, winner in enumerate(winners, 1):
                print(f"  {position}. {winner.user.name} ({winner.user.department})")

    def export_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        _, message = self.results.export_to_csv(prizes)
        print(message)


def main() -> None:
    app = App()
    try:
        app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExit.")
