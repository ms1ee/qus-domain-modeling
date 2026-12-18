"""Interactive command-line interface and lottery process control."""

import queue
import re
import sys
import threading
import time

from lottery_system.constants import CHENG_RU_GROUP, LI_BIN, MA_JIAQI, KNOWN_DRAWERS
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager, same_group
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


class InputReader:
    """Reads stdin in a background thread so lottery commands can be
    received while winners are being drawn."""

    _EOF = object()

    def __init__(self, stream=None) -> None:
        self._stream = stream if stream is not None else sys.stdin
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._pump, name="stdin-reader", daemon=True)
        self._thread.start()

    def _pump(self) -> None:
        while True:
            try:
                line = self._stream.readline()
            except (OSError, ValueError):
                line = ""
            if not line:
                self._queue.put(self._EOF)
                return
            self._queue.put(line.strip())

    def _take(self, item):
        if item is self._EOF:
            self._queue.put(self._EOF)  # keep EOF sticky for later reads
            raise EOFError
        return item

    def read(self, prompt: str = "") -> str:
        """Blocking read of one line."""
        if prompt:
            print(prompt, end="", flush=True)
        return self._take(self._queue.get())

    def poll(self) -> str | None:
        """Non-blocking read; returns None if no line is waiting."""
        try:
            item = self._queue.get_nowait()
        except queue.Empty:
            return None
        return self._take(item)


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotterySystemCLI:
    """Menu-driven controller for the whole lottery workflow."""

    def __init__(self, reader=None, draw_delay: float = 0.4) -> None:
        self._reader = reader if reader is not None else InputReader()
        self._draw_delay = draw_delay
        self._list_manager = ListManager()
        self._prize_manager = PrizeManager()
        self._results = ResultManager()
        self._users = []
        self._lottery: LotteryManager | None = None
        self._lottery_done = False
        self._paused = False

    # ------------------------------------------------------------------ #
    # Basic I/O helpers
    # ------------------------------------------------------------------ #
    def _ask(self, prompt: str) -> str:
        return self._reader.read(prompt).strip()

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = self._ask(prompt)
            if raw.isdigit() and int(raw) > 0:
                return int(raw)
            print("Please enter a positive integer.")

    def _group_names(self) -> list[str]:
        return list(self._list_manager.get_group_info(self._users).keys())

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building Smart Lottery System")
        print("=" * 60)
        actions = {
            "1": self._load_default_list,
            "2": self._load_custom_list,
            "3": self._view_groups,
            "4": self._load_preset_prizes,
            "5": self._add_custom_prize,
            "6": self._set_avoid_groups,
            "7": self._reorder_prizes,
            "8": self._remove_prize,
            "9": self._view_prizes,
            "10": self._start_lottery,
            "11": self._export_results,
        }
        try:
            while True:
                self._print_menu()
                choice = self._ask("Select an option: ")
                if choice == "0":
                    break
                action = actions.get(choice)
                if action is None:
                    print("Invalid option, please try again.")
                    continue
                action()
        except EOFError:
            print("\nInput closed. Exiting.")
        print("Goodbye!")

    def _print_menu(self) -> None:
        print("\n----------------- Main Menu -----------------")
        print(" 1. Load built-in default team building list")
        print(" 2. Upload custom txt list (Name,Department Group)")
        print(" 3. View department groups and headcount")
        print(" 4. Load preset prize library")
        print(" 5. Add custom prize")
        print(" 6. Set avoidance groups for a prize")
        print(" 7. Reorder prizes (lottery sequence)")
        print(" 8. Remove a prize")
        print(" 9. View prize configuration")
        print("10. Start lottery")
        print("11. Export winner list (CSV in txt)")
        print(" 0. Exit")
        print("---------------------------------------------")

    # ------------------------------------------------------------------ #
    # List management
    # ------------------------------------------------------------------ #
    def _load_default_list(self) -> None:
        users, errors = self._list_manager.load_default_list()
        self._accept_users(users, errors)

    def _load_custom_list(self) -> None:
        path = self._ask("Enter path of the txt list file: ").strip('"').strip("'")
        users, errors = self._list_manager.load_custom_list(path)
        self._accept_users(users, errors)

    def _accept_users(self, users, errors) -> bool:
        if errors:
            print("\nInvalid data detected:")
            for error in errors:
                print(f"  - {error}")
            choice = self._ask(
                "Enter 'r' to remove invalid data and continue, or 'q' to terminate the upload: "
            ).lower()
            if choice != "r":
                print("Upload terminated. Current list is unchanged.")
                return False

        valid, duplicates = self._list_manager.validate_users(users)
        if duplicates:
            print("\nDuplicate names detected:")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")
            choice = self._ask(
                "Enter 'r' to remove duplicates and continue, or 'q' to terminate the upload: "
            ).lower()
            if choice != "r":
                print("Upload terminated. Current list is unchanged.")
                return False

        if not valid:
            print("No valid participants to load. Current list is unchanged.")
            return False

        self._users = valid
        print(f"Loaded {len(valid)} participants.")
        self._view_groups()
        return True

    def _view_groups(self) -> None:
        if not self._users:
            print("No participant list loaded.")
            return
        info = self._list_manager.get_group_info(self._users)
        print("\nCurrent valid department groups:")
        for index, (department, count) in enumerate(info.items(), 1):
            print(f"  {index}. {department}: {count} people")
        print(f"Total: {len(self._users)} people in {len(info)} groups")

    # ------------------------------------------------------------------ #
    # Prize configuration
    # ------------------------------------------------------------------ #
    def _load_preset_prizes(self) -> None:
        errors = self._prize_manager.load_default_prizes()
        if errors:
            for error in errors:
                print(f"  - {error}")
        else:
            print("Preset prize library loaded.")
        self._view_prizes()

    def _select_drawer(self) -> str | None:
        print("Known lottery persons: " + ", ".join(KNOWN_DRAWERS))
        raw = self._ask("Associated lottery person (Enter for none): ")
        return raw or None

    def _select_groups(self) -> list[str]:
        groups = self._group_names()
        if groups:
            print("Available department groups:")
            for index, group in enumerate(groups, 1):
                print(f"  {index}. {group}")
        raw = self._ask(
            "Select avoid groups by number or name, separated by commas (Enter for none): "
        )
        selected: list[str] = []
        for token in (t.strip() for t in raw.split(",")):
            if not token:
                continue
            if token.isdigit() and groups and 1 <= int(token) <= len(groups):
                name = groups[int(token) - 1]
            else:
                name = token
            if not any(same_group(name, s) for s in selected):
                selected.append(name)
        return selected

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity = self._ask_positive_int("Prize quantity: ")
        groups = self._select_groups()
        drawer = self._select_drawer()
        try:
            self._prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize '{name}' added.")

    def _set_avoid_groups(self) -> None:
        if not self._prize_manager.get_prizes():
            print("No prizes configured.")
            return
        self._view_prizes()
        raw = self._ask("Enter prize number: ")
        if not raw.isdigit():
            print("Invalid prize number.")
            return
        groups = self._select_groups()
        if self._prize_manager.set_avoid_groups(int(raw), groups):
            print("Avoidance groups updated.")
        else:
            print("Invalid prize number.")

    def _reorder_prizes(self) -> None:
        prizes = self._prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._view_prizes()
        raw = self._ask(
            "Enter new order as serial numbers separated by spaces or commas (e.g. 2 1 3): "
        )
        tokens = [t for t in re.split(r"[\s,]+", raw) if t]
        if not tokens or not all(t.isdigit() for t in tokens):
            print("Invalid input. Please enter serial numbers only.")
            return
        order = [int(t) for t in tokens]
        if self._prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
            self._view_prizes()
        else:
            print(f"Invalid order: must contain each number 1..{len(prizes)} exactly once.")

    def _remove_prize(self) -> None:
        if not self._prize_manager.get_prizes():
            print("No prizes configured.")
            return
        self._view_prizes()
        raw = self._ask("Enter prize number to remove: ")
        if raw.isdigit() and self._prize_manager.remove_prize(int(raw)):
            print("Prize removed.")
        else:
            print("Invalid prize number.")

    def _view_prizes(self) -> None:
        prizes = self._prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nLottery sequence:")
        for index, prize in enumerate(prizes, 1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {avoid}"
            )

    # ------------------------------------------------------------------ #
    # Lottery process
    # ------------------------------------------------------------------ #
    def _start_lottery(self) -> None:
        if not self._users:
            print("Please load a participant list first.")
            return
        prizes = self._prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self._lottery_done:
            print("The lottery has already been completed in this session.")
            return
        confirm = self._ask(f"Start lottery with {len(prizes)} round(s)? (y/n): ").lower()
        if confirm != "y":
            print("Lottery cancelled.")
            return

        self._lottery = LotteryManager(self._users)
        print("\nLottery started. Commands: 'pause' / 'continue' / 'terminate'.")
        for index, prize in enumerate(prizes, 1):
            self._run_round(self._lottery, prize, index, len(prizes))
        self._lottery_done = True
        self._print_final_summary(prizes)

    def _describe_rules(self, lottery: LotteryManager, prize) -> list[str]:
        drawer = prize.associated_drawer
        lines = [f"Lottery person: {drawer if drawer else 'Open draw (none specified)'}"]
        if drawer and same_group(drawer, LI_BIN):
            lines.append("Rule: previous winners excluded; avoid groups NOT applied (Li Bin rule).")
        else:
            lines.append("Rule: previous winners are excluded.")
            if prize.avoid_groups:
                lines.append("Avoid groups: " + ", ".join(prize.avoid_groups))
            else:
                lines.append("Avoid groups: none")
        if drawer and same_group(drawer, MA_JIAQI) and lottery.cheng_ru_protection_active():
            lines.append(
                f"Rule: {CHENG_RU_GROUP} protection active - only its members are eligible."
            )
        return lines

    def _apply_command(self, command: str) -> bool:
        """Apply a lottery command. Returns True if the round must terminate."""
        cmd = command.strip().lower()
        if cmd == "pause":
            if not self._paused:
                self._paused = True
                print("[Paused] Enter 'continue' to resume or 'terminate' to skip this round.")
        elif cmd == "continue":
            if self._paused:
                self._paused = False
                print("[Resumed] Drawing continues.")
            else:
                print("Lottery is not paused.")
        elif cmd == "terminate":
            return True
        elif cmd:
            print("Unknown command. Available during lottery: pause, continue, terminate.")
        return False

    def _check_commands(self) -> bool:
        """Process pending commands; blocks while paused. Returns True to terminate."""
        while True:
            command = self._reader.poll()
            if command is None:
                break
            if self._apply_command(command):
                return True
        while self._paused:
            command = self._reader.read("[paused] > ")
            if self._apply_command(command):
                return True
        return False

    def _run_round(self, lottery: LotteryManager, prize, index: int, total: int) -> list:
        print("\n" + "-" * 60)
        print(f"Round {index}/{total}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        for line in self._describe_rules(lottery, prize):
            print("  " + line)
        print("-" * 60)

        winners = []
        terminated = False
        self._paused = False

        while len(winners) < prize.quantity:
            if self._check_commands():
                terminated = True
                break
            position = len(winners) + 1
            print(f"Currently drawing the {ordinal(position)} winner...")
            time.sleep(self._draw_delay)
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible candidates remain for this prize.")
                break
            winners.append(user)
            self._results.add_winner(user, prize)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        self._paused = False
        lottery.record_round_result(prize, winners)

        if terminated:
            print("Round terminated by operator. Remaining winners skipped.")
        elif len(winners) < prize.quantity:
            print(f"Only {len(winners)} of {prize.quantity} winners could be drawn.")

        print(f"\nRound results for {prize.name} (winning order):")
        if winners:
            for number, user in enumerate(winners, 1):
                print(f"  {number}. {user.name} ({user.department})")
        else:
            print("  (no winners)")
        return winners

    def _print_final_summary(self, prizes) -> None:
        by_prize = self._results.get_winners_by_prize(prizes)
        print("\n" + "=" * 60)
        print("Final Winner List")
        print("=" * 60)
        for prize in prizes:
            print(f"\n[{prize.name}]")
            winners = by_prize.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  {winner.user.name} - {winner.user.department}")
        total = sum(len(v) for v in by_prize.values())
        print(f"\nTotal winners: {total}")

    # ------------------------------------------------------------------ #
    # Export
    # ------------------------------------------------------------------ #
    def _export_results(self) -> None:
        prizes = self._prize_manager.get_prizes()
        success, message = self._results.export_to_csv(prizes)
        print(message if success else f"Export failed: {message}")
