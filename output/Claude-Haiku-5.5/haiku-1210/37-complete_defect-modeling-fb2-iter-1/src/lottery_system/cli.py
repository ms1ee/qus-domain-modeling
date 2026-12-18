"""Command-line interface for the lottery system."""

import queue
import sys
import threading
import time

from lottery_system.config import FALLBACK_DRAWER, LI_BIN
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager
from lottery_system.utils import norm

DRAW_DELAY_SECONDS = 0.8


class InputHub:
    """Single stdin reader thread feeding a queue, so that menu and lottery
    control can both consume input without racing on sys.stdin."""

    _EOF = object()

    def __init__(self, stream=None):
        self._stream = stream if stream is not None else sys.stdin
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._reader, daemon=True, name="stdin-reader")
        self._thread.start()

    def _reader(self):
        while True:
            try:
                line = self._stream.readline()
            except (OSError, ValueError):
                line = ""
            if not line:
                self._queue.put(self._EOF)
                return
            self._queue.put(line.rstrip("\r\n"))

    def _unwrap(self, item) -> str:
        if item is self._EOF:
            raise EOFError("input closed")
        return item.strip()

    def ask(self, prompt: str) -> str:
        print(prompt, end="", flush=True)
        return self._unwrap(self._queue.get())

    def wait(self) -> str:
        return self._unwrap(self._queue.get()).lower()

    def poll(self):
        try:
            item = self._queue.get_nowait()
        except queue.Empty:
            return None
        return self._unwrap(item).lower()


def ordinal(n: int) -> str:
    if 11 <= n % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def describe_rule(prize, lottery: LotteryManager) -> str:
    drawer = prize.associated_drawer
    parts: list[str] = []
    if drawer:
        parts.append(f"Lottery person: {drawer}.")
    parts.append("Previous winners are excluded.")
    if drawer and norm(drawer) == norm(LI_BIN):
        parts.append("Special rule: avoidance groups are not applied.")
    elif prize.avoid_groups:
        parts.append("Avoided groups: " + ", ".join(prize.avoid_groups) + ".")
    else:
        parts.append("No avoidance groups.")
    if drawer and norm(drawer) == norm(FALLBACK_DRAWER):
        text = (
            "Fallback (Cheng Ru Group protection): if neither of the last two draws "
            "by Chen Qixian/Jin Duo included Cheng Ru Group members, the pool is "
            "limited to Cheng Ru Group members."
        )
        if lottery.is_fallback_active():
            text += " [ACTIVE for this round]"
        parts.append(text)
    return " ".join(parts)


class LotteryApp:
    def __init__(self, input_hub: InputHub):
        self.io = input_hub
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users = []
        self.result_manager = None

    # ----- main loop -------------------------------------------------------
    def run(self) -> int:
        print("=" * 60)
        print("Company Team Building Smart Lottery System")
        print("=" * 60)
        while True:
            self._print_menu()
            choice = self.io.ask("Select an option: ")
            if choice == "1":
                self.load_default_list()
            elif choice == "2":
                self.upload_custom_list()
            elif choice == "3":
                self.show_groups()
            elif choice == "4":
                self.manage_prizes()
            elif choice == "5":
                self.reorder_prizes()
            elif choice == "6":
                self.start_lottery()
            elif choice == "7":
                self.show_results()
            elif choice == "8":
                self.export_results()
            elif choice == "0":
                print("Goodbye!")
                return 0
            else:
                print("Invalid option, please try again.")

    @staticmethod
    def _print_menu():
        print("\n--- Main Menu ---")
        print("1. Load built-in default team list")
        print("2. Upload custom txt list (Name,Department Group)")
        print("3. View department groups and member counts")
        print("4. Manage prizes")
        print("5. Reorder prizes (lottery sequence)")
        print("6. Start lottery")
        print("7. View winner list")
        print("8. Export winner list")
        print("0. Exit")

    # ----- member list -----------------------------------------------------
    def load_default_list(self):
        users, _ = self.list_manager.load_default_list()
        self.users = users
        print(f"Default list loaded: {len(users)} members.")

    def upload_custom_list(self):
        path = self.io.ask("Enter the path of the txt file: ").strip().strip('"')
        if not path:
            print("Upload cancelled.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        if not users and errors:
            for err in errors:
                print("  - " + err)
            print("Upload terminated.")
            return

        valid, duplicates = self.list_manager.validate_users(users)
        problems = list(errors)
        problems += [
            f"Duplicate name: '{d.name}' ({d.department}) - duplicate entry ignored"
            for d in duplicates
        ]
        if problems:
            print("Problems found in the uploaded file:")
            for problem in problems:
                print("  - " + problem)
            answer = self.io.ask(
                "Remove invalid/duplicate data and continue? (y = remove and continue, n = terminate upload): "
            ).lower()
            if answer not in ("y", "yes"):
                print("Upload terminated. Previous list kept.")
                return

        if not valid:
            print("No valid members found. Upload terminated.")
            return
        self.users = valid
        print(f"Custom list loaded: {len(valid)} valid members.")

    def show_groups(self):
        if not self.users:
            print("No member list loaded yet.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Current valid department groups:")
        for department, count in info.items():
            print(f"  {department}: {count} member(s)")

    # ----- prizes ----------------------------------------------------------
    def manage_prizes(self):
        while True:
            print("\n--- Prize Management ---")
            print("1. View prizes")
            print("2. Load preset prizes")
            print("3. Add custom prize")
            print("0. Back")
            choice = self.io.ask("Select an option: ")
            if choice == "1":
                self.show_prizes()
            elif choice == "2":
                errors = self.prize_manager.load_default_prizes()
                for err in errors:
                    print("  - " + err)
                if not errors:
                    print("Preset prizes loaded.")
            elif choice == "3":
                self.add_custom_prize()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def add_custom_prize(self):
        name = self.io.ask("Prize name: ")
        quantity_text = self.io.ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Error: quantity must be an integer.")
            return
        groups_text = self.io.ask("Avoid groups (comma-separated, blank for none): ")
        groups = [g.strip() for g in groups_text.split(",") if g.strip()]
        drawer = self.io.ask("Associated lottery person (blank for none): ").strip()
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer or None)
            print(f"Prize added: {prize.name} (quantity {prize.quantity}).")
        except ValueError as exc:
            print(f"Error: {exc}")

    def show_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Prize list (lottery sequence):")
        for idx, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "-"
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "-"
            print(f"  {idx}. {prize.name} | quantity: {prize.quantity} | "
                  f"lottery person: {drawer} | avoid groups: {groups}")

    def reorder_prizes(self):
        if not self.prize_manager.get_prizes():
            print("No prizes configured.")
            return
        self.show_prizes()
        text = self.io.ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(x) for x in text.split()]
        except ValueError:
            print("Invalid input: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self.show_prizes()
        else:
            print("Invalid order: every prize serial number must appear exactly once.")

    # ----- lottery ---------------------------------------------------------
    def start_lottery(self):
        if not self.users:
            print("Please load a member list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.result_manager is not None and self.result_manager.get_winners():
            answer = self.io.ask("A lottery has already been run. Starting again clears previous results. Continue? (y/n): ")
            if answer.lower() not in ("y", "yes"):
                return

        self.result_manager = ResultManager()
        lottery = LotteryManager(self.users)
        total_rounds = len(prizes)
        print(f"\nStarting lottery with {total_rounds} round(s).")
        print("Commands: 'pause' to interrupt, 'continue' to resume, 'terminate' to skip current round.")

        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, total_rounds, prize, lottery, self.result_manager)

        print("\n=== Lottery finished ===")
        self.show_results()

    def _wait_while_paused(self) -> bool:
        """Block until 'continue' (returns True) or 'terminate' (returns False)."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to skip this round.")
        while True:
            cmd = self.io.wait()
            if cmd == "continue":
                print("Lottery resumed.")
                return True
            if cmd == "terminate":
                return False
            if cmd == "pause":
                print("Lottery is already paused.")
            elif cmd:
                print(f"Command '{cmd}' ignored while paused.")

    def _run_round(self, round_no, total_rounds, prize, lottery, results):
        print(f"\n=== Round {round_no}/{total_rounds}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {describe_rule(prize, lottery)}")

        round_winners = []
        while len(round_winners) < prize.quantity:
            cmd = self.io.poll()
            if cmd == "terminate":
                print("Round terminated by operator.")
                break
            if cmd == "pause":
                if not self._wait_while_paused():
                    print("Round terminated by operator.")
                    break
            elif cmd and cmd != "continue":
                print(f"Command '{cmd}' ignored.")

            order = len(round_winners) + 1
            print(f"Currently drawing the {ordinal(order)} winner...", flush=True)
            time.sleep(DRAW_DELAY_SECONDS)

            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible candidates remain for this prize; round ends.")
                break
            winner = results.add_winner(user, prize)
            round_winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        print(f"Round {round_no} results (winning order):")
        if round_winners:
            for w in round_winners:
                print(f"  {w.order}. {w.user.name} ({w.user.department})")
        else:
            print("  (no winners)")

    # ----- results ---------------------------------------------------------
    def show_results(self):
        if self.result_manager is None or not self.result_manager.get_winners():
            print("No lottery results yet.")
            return
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n=== Complete winner list ===")
        for prize in prizes:
            print(f"{prize.name}:")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for w in winners:
                print(f"  {w.order}. {w.user.name} ({w.user.department}) - {prize.name}")

    def export_results(self):
        if self.result_manager is None or not self.result_manager.get_winners():
            print("No lottery results to export.")
            return
        ok, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main(argv=None, stream=None) -> int:
    hub = InputHub(stream)
    app = LotteryApp(hub)
    try:
        return app.run()
    except EOFError:
        print("\nInput closed. Exiting.")
        return 0
    except KeyboardInterrupt:
        print("\nExiting.")
        return 130
