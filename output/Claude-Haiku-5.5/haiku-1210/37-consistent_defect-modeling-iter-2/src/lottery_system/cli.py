"""Command-line interaction for the team building lottery system."""
from __future__ import annotations

import time

from lottery_system.console import InputChannel
from lottery_system.models import normalize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner

MENU_TEXT = """
========== Team Building Smart Lottery ==========
 1. Load built-in default participant list
 2. Upload custom txt participant list
 3. View department groups and member counts
 4. Load preset prize library
 5. View prize library and lottery sequence
 6. Add custom prize
 7. Configure avoidance groups for a prize
 8. Adjust prize lottery sequence
 9. Start lottery process
10. View winner summary
11. Export winner list (txt/CSV)
 0. Exit
=================================================="""


def _ordinal(n: int) -> str:
    if 11 <= n % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _parse_numbers(text: str) -> list[int]:
    cleaned = text.replace(",", " ").replace("\uff0c", " ").split()
    return [int(item) for item in cleaned]


class LotteryApp:
    """Interactive command-line application controlling the whole lottery workflow."""

    ROUND_DELAY = 1.0
    POLL_INTERVAL = 0.05

    def __init__(self, channel: InputChannel | None = None, round_delay: float | None = None) -> None:
        self.channel = channel if channel is not None else InputChannel()
        self.round_delay = self.ROUND_DELAY if round_delay is None else round_delay
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list = []
        self._skip_round = False
        self._handlers = {
            "1": self._load_default_list,
            "2": self._upload_custom_list,
            "3": self._view_groups,
            "4": self._load_default_prizes,
            "5": self._view_prizes,
            "6": self._add_custom_prize,
            "7": self._configure_avoid_groups,
            "8": self._reorder_prizes,
            "9": self._start_lottery,
            "10": self._view_winners,
            "11": self._export_results,
        }

    # ------------------------------------------------------------------ main loop
    def run(self) -> None:
        self.channel.start()
        print("Welcome to the Team Building Smart Lottery System")
        try:
            while True:
                print(MENU_TEXT)
                choice = self.channel.prompt("Select an option: ").strip()
                if choice == "0":
                    break
                handler = self._handlers.get(choice)
                if handler is None:
                    print("Invalid option, please try again.")
                    continue
                handler()
        except (EOFError, KeyboardInterrupt):
            print("\nInput closed, exiting.")
        print("Goodbye!")

    # ------------------------------------------------------------- list handling
    def _print_issues(self, errors: list[str], duplicates: list) -> None:
        print(f"Validation found {len(errors)} format error(s) and {len(duplicates)} duplicate name(s):")
        for error in errors:
            print("  - " + error)
        for user in duplicates:
            print(f"  - Duplicate name: {user.name} ({user.department})")

    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        valid, duplicates = self.list_manager.validate_users(users)
        if errors or duplicates:
            self._print_issues(errors, duplicates)
        self.users = valid
        print(f"Loaded {len(valid)} participants from the built-in list.")

    def _upload_custom_list(self) -> None:
        raw = self.channel.prompt("Enter the path of the txt file (one 'Name,Department' per line): ")
        path = raw.strip().strip('"').strip("'")
        if not path:
            print("No path entered.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        if not users and not errors:
            print("The file contains no participant records.")
            return
        valid, duplicates = self.list_manager.validate_users(users)
        if errors or duplicates:
            self._print_issues(errors, duplicates)
            print("  [1] Remove invalid/duplicate data automatically and continue")
            print("  [2] Manually remove specific names and continue")
            print("  [3] Terminate upload (keep the current list)")
            choice = self.channel.prompt("Choose an option: ").strip()
            if choice == "1":
                pass
            elif choice == "2":
                names = self.channel.prompt("Enter names to remove, comma separated: ")
                to_remove = {normalize(n) for n in names.split(",") if normalize(n)}
                before = len(valid)
                valid = [u for u in valid if normalize(u.name) not in to_remove]
                print(f"Removed {before - len(valid)} participant(s).")
            else:
                print("Upload terminated. The previous participant list is unchanged.")
                return
        if not valid:
            print("No valid participants remain. Upload cancelled.")
            return
        self.users = valid
        print(f"Loaded {len(valid)} participants from '{path}'.")

    def _group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    def _view_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Current valid department groups:")
        for index, (group, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {group}: {count} member(s)")

    # ------------------------------------------------------------- prize handling
    def _load_default_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        if errors:
            for error in errors:
                print("Error: " + error)
        else:
            print("Preset prize library loaded.")

    def _print_prizes(self, prizes) -> None:
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "-"
            avoid = ", ".join(prize.avoid_groups or []) or "-"
            print(f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                  f"Lottery person: {drawer} | Avoid groups: {avoid}")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("The prize library is empty.")
            return
        print("Prize library (lottery sequence):")
        self._print_prizes(prizes)

    def _select_groups(self) -> list[str] | None:
        """Ask the operator to pick avoidance groups. Returns None on invalid input."""
        groups = self._group_names()
        if not groups:
            print("No participant list loaded; avoidance groups cannot be selected.")
            return []
        print("Available department groups:")
        for index, group in enumerate(groups, start=1):
            print(f"  {index}. {group}")
        text = self.channel.prompt("Select avoidance group numbers (comma separated, blank for none): ")
        if not text.strip():
            return []
        try:
            numbers = _parse_numbers(text)
        except ValueError:
            print("Invalid input: please enter numbers only.")
            return None
        if any(n < 1 or n > len(groups) for n in numbers):
            print("Invalid group number.")
            return None
        return [groups[n - 1] for n in dict.fromkeys(numbers)]

    def _add_custom_prize(self) -> None:
        name = self.channel.prompt("Prize name: ").strip()
        quantity_text = self.channel.prompt("Quantity: ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be a positive integer.")
            return
        drawer = self.channel.prompt(
            "Associated lottery person (blank for none, e.g. Chen Qixian / Jin Duo / Ma Jiaqi / Li Bin): "
        ).strip() or None
        groups = self._select_groups()
        if groups is None:
            return
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print(f"Prize '{name}' added.")

    def _select_prize_index(self, count: int) -> int | None:
        text = self.channel.prompt("Enter prize number: ").strip()
        try:
            number = int(text)
        except ValueError:
            print("Invalid prize number.")
            return None
        if number < 1 or number > count:
            print("Invalid prize number.")
            return None
        return number - 1

    def _configure_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prizes(prizes)
        index = self._select_prize_index(len(prizes))
        if index is None:
            return
        groups = self._select_groups()
        if groups is None:
            return
        prize = prizes[index]
        if self.prize_manager.set_avoid_groups(prize.name, groups):
            print(f"Avoidance groups for '{prize.name}' set to: {', '.join(groups) or 'none'}")
        else:
            print("Failed to update avoidance groups.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Current lottery sequence:")
        self._print_prizes(prizes)
        text = self.channel.prompt("Enter new order as serial numbers, e.g. '2 1 3': ")
        try:
            order = _parse_numbers(text)
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated:")
            self._print_prizes(self.prize_manager.get_prizes())
        else:
            print(f"Invalid order: each serial number from 1 to {len(prizes)} must appear exactly once.")

    # ------------------------------------------------------------ lottery control
    def _handle_commands(self) -> None:
        """Process any pending operator commands without blocking."""
        while True:
            raw = self.channel.poll()
            if raw is None:
                return
            command = raw.strip().lower()
            if not command:
                continue
            if command == "pause":
                self._paused_loop()
            elif command == "terminate":
                self._skip_round = True
                print("Terminate requested: the current round will end and be skipped.")
            elif command == "continue":
                print("Lottery is already running.")
            else:
                print(f"Unknown command '{raw.strip()}'. Available commands: pause, continue, terminate")

    def _paused_loop(self) -> None:
        print("Lottery PAUSED. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = self.channel.prompt("").strip().lower()
            if command == "continue":
                print("Lottery resumed.")
                return
            if command == "terminate":
                self._skip_round = True
                print("Round terminated by operator.")
                return
            print("Lottery is paused. Type 'continue' or 'terminate'.")

    def _wait(self, seconds: float) -> None:
        """Suspense delay that keeps processing operator commands."""
        end_time = time.monotonic() + seconds
        while True:
            remaining = end_time - time.monotonic()
            if remaining <= 0:
                return
            self._handle_commands()
            time.sleep(min(self.POLL_INTERVAL, max(0.0, remaining)))

    def _run_round(self, lottery: LotteryManager, prize) -> list[Winner]:
        self._skip_round = False
        winners: list[Winner] = []
        for order in range(1, prize.quantity + 1):
            self._handle_commands()
            if self._skip_round:
                print("Round terminated by operator; moving on to the next round.")
                break
            print(f"Currently drawing the {_ordinal(order)} winner...", flush=True)
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize; the round ends early.")
                break
            if lottery.fallback_applied:
                print("[Fallback] Cheng Ru group protection applied: pool limited to Cheng Ru group members.")
            self._wait(self.round_delay)
            winner = self.result_manager.add_winner(user, prize)
            winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
        self._skip_round = False
        return winners

    def _print_round_results(self, winners: list[Winner]) -> None:
        print("Current round results (winning order):")
        if not winners:
            print("  (no winners in this round)")
        for winner in winners:
            print(f"  {winner.winning_order}. {winner.user.name} ({winner.user.department}) - {winner.prize_name}")

    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first (option 1 or 2).")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Please load presets or add prizes first.")
            return
        self.result_manager = ResultManager()
        lottery = LotteryManager(self.users)
        print(f"Lottery started: {len(prizes)} round(s). Commands: pause / continue / terminate")
        for round_no, prize in enumerate(prizes, start=1):
            print("\n" + "-" * 60)
            print(f"Round {round_no}/{len(prizes)} | Prize: {prize.name} | Quantity: {prize.quantity}")
            print(f"Rules: {prize.describe_rules()}")
            print("-" * 60)
            round_winners = self._run_round(lottery, prize)
            lottery.finish_round(prize, [w.user for w in round_winners])
            self._print_round_results(round_winners)
        print("\nLottery process completed.")
        self._print_summary(prizes)

    def _print_summary(self, prizes) -> None:
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n========== Winner Summary (prize level high to low) ==========")
        for prize_name, winners in grouped.items():
            print(f"[{prize_name}]")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  #{winner.winning_order} {winner.user.name} ({winner.user.department})")

    def _view_winners(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes or not self.result_manager.get_winners():
            print("No winners recorded yet.")
            return
        self._print_summary(prizes)

    def _export_results(self) -> None:
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main() -> None:
    LotteryApp().run()
