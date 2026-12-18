import queue
import sys
import threading
import time

from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

_NOTHING = object()


class InputReader:
    """Reads stdin in a background thread so lottery commands can be polled."""

    def __init__(self, stream=None):
        self._stream = stream if stream is not None else sys.stdin
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._pump, daemon=True)
        self._thread.start()

    def _pump(self):
        while True:
            try:
                line = self._stream.readline()
            except (OSError, ValueError):
                line = ""
            if not line:
                self._queue.put(None)
                return
            self._queue.put(line.strip())

    def read(self):
        """Blocking read. Returns None when input is closed."""
        return self._queue.get()

    def poll(self):
        """Non-blocking read. Returns _NOTHING when no input is pending."""
        try:
            return self._queue.get_nowait()
        except queue.Empty:
            return _NOTHING


def _ordinal(number: int) -> str:
    if 11 <= number % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemApp:
    DRAW_DELAY = 0.8

    def __init__(self, reader=None):
        self.reader = reader if reader is not None else InputReader()
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users = []
        self.lottery = None

    # ----- input helpers -------------------------------------------------
    def prompt(self, text: str) -> str:
        print(text, end="", flush=True)
        line = self.reader.read()
        if line is None:
            raise EOFError
        return line

    # ----- main loop -----------------------------------------------------
    def run(self):
        print("=" * 60)
        print("Company Team Building Smart Lottery System")
        print("=" * 60)
        actions = {
            "1": self.menu_load_list,
            "2": self.menu_view_groups,
            "3": self.menu_prize_config,
            "4": self.menu_reorder_prizes,
            "5": self.menu_start_lottery,
            "6": self.menu_view_winners,
            "7": self.menu_export,
        }
        while True:
            print("\nMain Menu")
            print(" 1. Load participant list")
            print(" 2. View department groups")
            print(" 3. Prize configuration")
            print(" 4. Reorder prize sequence")
            print(" 5. Start lottery")
            print(" 6. View winners")
            print(" 7. Export winner list")
            print(" 0. Exit")
            choice = self.prompt("Select an option: ").strip()
            if choice == "0":
                print("Goodbye!")
                return
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            action()

    # ----- list management -----------------------------------------------
    def menu_load_list(self):
        print("\nList source:")
        print(" 1. Built-in default team building list")
        print(" 2. Custom txt file (format: Name,Department Group)")
        print(" 0. Back")
        choice = self.prompt("Select: ").strip()
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self.prompt("Enter txt file path: ").strip().strip('"')
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if errors or duplicates:
            print("\nList verification found issues:")
            for error in errors:
                print(f"  - {error}")
            for dup in duplicates:
                print(f"  - Duplicate Name: '{dup.name}' ({dup.department}) appears more than once")
            print("Type 'remove' to discard invalid data and keep valid entries,")
            print("or 'terminate' to abort the upload.")
            answer = self.prompt("Your choice: ").strip().lower()
            if answer != "remove":
                print("Upload terminated. Current list unchanged.")
                return

        if not valid:
            print("No valid entries found. List not loaded.")
            return

        self.users = valid
        self.result_manager = ResultManager()
        self.lottery = None
        print(f"Loaded {len(valid)} participants.")

    def menu_view_groups(self):
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Valid department groups:")
        for index, (department, count) in enumerate(info.items(), start=1):
            print(f" {index}. {department}: {count} people")
        print(f"Total: {len(self.users)} people")

    def _select_groups(self) -> list[str]:
        if not self.users:
            print("No list loaded; no groups available.")
            return []
        groups = list(self.list_manager.get_group_info(self.users).keys())
        print("Available groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        raw = self.prompt("Select groups (numbers or names, comma-separated; blank for none): ").strip()
        selected: list[str] = []
        for token in [t.strip() for t in raw.split(",") if t.strip()]:
            if token.isdigit() and 1 <= int(token) <= len(groups):
                name = groups[int(token) - 1]
            else:
                matches = [g for g in groups if g.casefold() == token.casefold()]
                if not matches:
                    print(f"  Ignored unknown group '{token}'.")
                    continue
                name = matches[0]
            if name not in selected:
                selected.append(name)
        return selected

    # ----- prize configuration -------------------------------------------
    def menu_prize_config(self):
        print("\nPrize configuration:")
        print(" 1. Load preset prizes")
        print(" 2. Add custom prize")
        print(" 3. Set avoidance groups for a prize")
        print(" 4. View prizes")
        print(" 0. Back")
        choice = self.prompt("Select: ").strip()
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
            self._set_avoid_groups()
        elif choice == "4":
            self._show_prizes()

    def _add_custom_prize(self):
        name = self.prompt("Prize name: ").strip()
        while True:
            raw = self.prompt("Quantity: ").strip()
            if raw.isdigit() and int(raw) > 0:
                quantity = int(raw)
                break
            print("Quantity must be a positive integer.")
        drawer = self.prompt("Associated lottery person (blank for none): ").strip() or None
        groups = self._select_groups()
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            print(f"Could not add prize: {exc}")
            return
        print(f"Prize '{prize.name}' added.")

    def _set_avoid_groups(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = self.prompt("Enter prize serial number: ").strip()
        if not raw.isdigit() or not 1 <= int(raw) <= len(prizes):
            print("Invalid prize serial number.")
            return
        groups = self._select_groups()
        self.prize_manager.set_avoid_groups(int(raw), groups)
        print("Avoidance groups updated.")

    def _show_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured yet.")
            return
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "None"
            groups = ", ".join(prize.avoid_groups) or "None"
            print(f" {index}. {prize.name} | Quantity: {prize.quantity} | "
                  f"Lottery person: {drawer} | Avoid groups: {groups}")

    def menu_reorder_prizes(self):
        if not self.prize_manager.get_prizes():
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = self.prompt("Enter new sequence as serial numbers (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            print("Invalid input. Please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
            self._show_prizes()
        else:
            print("Invalid sequence. Each serial number must appear exactly once.")

    # ----- lottery process -----------------------------------------------
    def menu_start_lottery(self):
        if not self.users:
            print("Load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Configure at least one prize first.")
            return
        answer = self.prompt("Type 'start' to begin the lottery: ").strip().lower()
        if answer != "start":
            print("Lottery cancelled.")
            return
        if self.lottery is None:
            self.lottery = LotteryManager(self.users, result_manager=self.result_manager)

        print("Commands during the lottery: 'pause', 'continue', 'terminate' (ends current round).")
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, prize)

        print("\nAll lottery rounds completed.")
        self._print_results(prizes)

    def _run_round(self, round_no: int, prize):
        print(f"\n=== Round {round_no}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {self.lottery.describe_rules(prize)}")

        round_winners = []
        for position in range(1, prize.quantity + 1):
            print(f"Currently drawing the {_ordinal(position)} winner...")
            time.sleep(self.DRAW_DELAY)
            if self._check_commands() == "terminate":
                print(f"Round {round_no} terminated. Skipping remaining winners.")
                break
            winner = self.lottery.draw_one(prize)
            if winner is None:
                print("No eligible participants remain for this prize.")
                break
            round_winners.append(winner.user)
            print(f"Congratulations {winner.user.name} ({winner.user.department}) "
                  f"for winning {prize.name}!")

        self.lottery.finish_round(prize, round_winners)
        print(f"\nRound {round_no} results ({prize.name}):")
        if not round_winners:
            print("  (no winners)")
        for index, user in enumerate(round_winners, start=1):
            print(f"  {index}. {user.name} ({user.department})")

    def _check_commands(self) -> str:
        """Process pending commands. Returns 'terminate' or 'go'. Blocks while paused."""
        while True:
            command = self.reader.poll()
            if command is _NOTHING:
                return "go"
            if command is None:
                raise EOFError
            if command == "":
                continue
            if command == "terminate":
                return "terminate"
            if command == "continue":
                print("Lottery is not paused.")
                continue
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    response = self.reader.read()
                    if response is None:
                        raise EOFError
                    if response == "continue":
                        print("Lottery resumed.")
                        break
                    if response == "terminate":
                        return "terminate"
                    if response == "pause":
                        print("Lottery is already paused.")
                    else:
                        print("While paused, type 'continue' or 'terminate'.")
                continue
            print(f"Unknown command '{command}'. Available: pause, continue, terminate.")

    # ----- results -------------------------------------------------------
    def _print_results(self, prizes):
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n===== Winner List (by prize level) =====")
        if not any(grouped.values()):
            print("No winners yet.")
        for prize_name, winners in grouped.items():
            print(f"\n{prize_name}")
            if not winners:
                print("  (no winners)")
            for index, winner in enumerate(winners, start=1):
                print(f"  {index}. {winner.user.name} ({winner.user.department})")

    def menu_view_winners(self):
        self._print_results(self.prize_manager.get_prizes())

    def menu_export(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        _, message = self.result_manager.export_to_csv(prizes)
        print(message)


def main() -> int:
    app = LotterySystemApp()
    try:
        app.run()
    except EOFError:
        print("\nInput closed. Exiting.")
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting.")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
