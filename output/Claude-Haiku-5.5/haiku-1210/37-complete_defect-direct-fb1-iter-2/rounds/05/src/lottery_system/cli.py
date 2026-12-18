"""Command-line interface: list management, prize configuration, lottery control, results."""

import time

from lottery_system.config import (
    FALLBACK_DRAWER,
    PROTECTED_GROUP,
    SPECIAL_DRAWER,
)
from lottery_system.console import InputHub
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager

DRAW_INTERVAL = 1.0        # seconds between two draws during a round
PAUSE_POLL_INTERVAL = 0.2  # polling period while paused

MAIN_MENU = """
==================== Team Building Smart Lottery ====================
  1. Load participant list
  2. View department groups
  3. Configure prizes
  4. Start lottery
  5. Export winner list
  0. Exit
====================================================================="""


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def describe_rules(prize: Prize, lottery: LotteryManager) -> list[str]:
    rules = ["Previous winners are excluded."]
    if prize.associated_drawer == SPECIAL_DRAWER:
        rules.append("Special lottery person: avoidance groups are NOT applied.")
    elif prize.avoid_groups:
        rules.append("Avoided groups: " + ", ".join(prize.avoid_groups) + ".")
    if prize.associated_drawer:
        rules.append(f"Lottery person: {prize.associated_drawer}.")
    if prize.associated_drawer == FALLBACK_DRAWER:
        if lottery.is_fallback_active(prize):
            rules.append(
                f"Cheng Ru group protection ACTIVE: only '{PROTECTED_GROUP}' members are eligible."
            )
        else:
            rules.append(
                f"Cheng Ru group protection applies if the last two draws by Chen Qixian/Jin Duo "
                f"had no '{PROTECTED_GROUP}' winner."
            )
    return rules


class LotterySystemCLI:
    def __init__(self, hub: InputHub | None = None):
        self.hub = hub if hub is not None else InputHub()
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ main loop
    def run(self):
        print("Welcome to the Team Building Smart Lottery System.")
        actions = {
            "1": self._load_list,
            "2": self._show_groups,
            "3": self._prize_menu,
            "4": self._start_lottery,
            "5": self._export,
        }
        while True:
            print(MAIN_MENU)
            choice = self.hub.ask("Select an option: ")
            if choice == "0":
                print("Goodbye!")
                return
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            action()

    # ------------------------------------------------------------ list management
    def _load_list(self):
        print("\nParticipant list source:")
        print("  1. Built-in default list")
        print("  2. Upload custom txt file (each line: Name,Department Group)")
        print("  0. Back")
        choice = self.hub.ask("Your choice: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self.hub.ask("Enter the txt file path: ").strip().strip('"')
            users, errors = self.list_manager.load_custom_list(path)
        elif choice == "0":
            return
        else:
            print("Invalid choice.")
            return

        accepted = self._review_list(users, errors)
        if accepted is not None:
            self.users = accepted
            print(f"Participant list loaded: {len(self.users)} people.")

    def _review_list(self, users: list[User], errors: list[str]) -> list[User] | None:
        while True:
            valid, duplicates = self.list_manager.validate_users(users)
            if not errors and not duplicates:
                return valid

            print("\nData issues detected:")
            for error in errors:
                print(f"  - {error}")
            for dup in duplicates:
                print(f"  - Duplicate name: {dup.name} ({dup.department})")
            print("Options:")
            print("  [r] Remove invalid and duplicate entries, then continue")
            print("  [m] Manually remove people by name")
            print("  [t] Terminate upload (keep previous list)")
            choice = self.hub.ask("Your choice: ").strip().lower()

            if choice == "r":
                users = valid
                errors = []
            elif choice == "m":
                raw = self.hub.ask("Enter names to remove, separated by commas: ")
                names = {n.strip() for n in raw.split(",") if n.strip()}
                before = len(users)
                users = [u for u in users if u.name not in names]
                print(f"Removed {before - len(users)} entries.")
            elif choice == "t":
                print("List upload terminated.")
                return None
            else:
                print("Invalid choice.")

    def _show_groups(self):
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for group, count in info.items():
            print(f"  {group}: {count} people")

    # ----------------------------------------------------------- prize management
    def _prize_menu(self):
        while True:
            print("\nPrize configuration:")
            print("  1. Load default prize library")
            print("  2. Add custom prize")
            print("  3. Set lottery order")
            print("  4. View prizes")
            print("  0. Back")
            choice = self.hub.ask("Your choice: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"  - {error}")
                if not errors:
                    print("Default prize library loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._sort_prizes()
            elif choice == "4":
                self._show_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid choice.")

    def _show_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nLottery order:")
        for i, prize in enumerate(prizes, 1):
            avoid = ", ".join(prize.avoid_groups) or "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"  {i}. {prize.name} | quantity: {prize.quantity} | "
                f"avoid groups: {avoid} | lottery person: {drawer}"
            )

    def _add_custom_prize(self):
        name = self.hub.ask("Prize name: ").strip()
        if not name:
            print("Prize name cannot be empty.")
            return
        qty_text = self.hub.ask("Quantity (positive integer): ").strip()
        if not qty_text.isdigit() or int(qty_text) <= 0:
            print("Quantity must be a positive integer.")
            return
        if self.users:
            groups = sorted({u.department for u in self.users})
            print("Available department groups: " + ", ".join(groups))
        avoid_text = self.hub.ask("Avoid groups (comma separated, blank for none): ")
        avoid = [g.strip() for g in avoid_text.split(",") if g.strip()]
        drawer = self.hub.ask("Associated lottery person (blank for none): ").strip() or None
        try:
            self.prize_manager.add_prize(name, int(qty_text), avoid, drawer)
            print(f"Prize added: {name}")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _sort_prizes(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = self.hub.ask(
            f"Enter new order as serial numbers separated by spaces (1-{len(prizes)}), blank to keep: "
        )
        if not raw.strip():
            return
        try:
            order = [int(x) for x in raw.split()]
        except ValueError:
            print("Invalid input: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery order updated.")
            self._show_prizes()
        else:
            print("Invalid order: each serial number from 1 to N must appear exactly once.")

    # ------------------------------------------------------------ lottery control
    def _start_lottery(self):
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.lottery is not None and self.lottery.result_manager.winners:
            answer = self.hub.ask("A lottery was already run. Start a new one and discard results? (y/n): ")
            if answer.strip().lower() != "y":
                return

        lottery = LotteryManager(self.users)
        self.lottery = lottery
        print("\n######################## Lottery started ########################")
        print("Commands during a round: 'pause' | 'continue' | 'terminate' (ends current round)")

        for index, prize in enumerate(prizes, 1):
            round_winners = self._run_round(lottery, prize, index, len(prizes))
            lottery.finish_round(prize)
            self._print_round_results(prize, round_winners)

        self._print_summary(prizes)

    def _run_round(self, lottery: LotteryManager, prize: Prize, index: int, total: int) -> list[User]:
        print(f"\n----- Round {index}/{total}: {prize.name} | Quantity: {prize.quantity} -----")
        for rule in describe_rules(prize, lottery):
            print(f"  Rule: {rule}")

        if not lottery._get_eligible_pool(prize):
            print("No eligible candidates for this prize; round skipped.")
            return []

        drawn: list[User] = []
        paused = False
        terminated = False
        next_draw = time.monotonic() + DRAW_INTERVAL

        while len(drawn) < prize.quantity and not terminated:
            timeout = PAUSE_POLL_INTERVAL if paused else max(0.0, next_draw - time.monotonic())
            cmd = self.hub.poll(timeout)

            if cmd is not None:
                if cmd == "pause":
                    if paused:
                        print("Lottery is already paused.")
                    else:
                        paused = True
                        print("Lottery paused. Type 'continue' to resume or 'terminate' to skip this round.")
                elif cmd == "continue":
                    if paused:
                        paused = False
                        next_draw = time.monotonic() + DRAW_INTERVAL
                        print("Lottery resumed.")
                    else:
                        print("Lottery is not paused.")
                elif cmd == "terminate":
                    terminated = True
                    print("Current round terminated; remaining winners of this round are skipped.")
                elif cmd:
                    print("Unknown command. Available: pause, continue, terminate.")
                continue

            if paused or time.monotonic() < next_draw:
                continue

            print(f"Currently drawing the {ordinal(len(drawn) + 1)} winner...")
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible candidates left; round ends.")
                break
            drawn.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
            next_draw = time.monotonic() + DRAW_INTERVAL

        if len(drawn) < prize.quantity:
            print(f"Round ended with {len(drawn)} of {prize.quantity} winners.")
        return drawn

    def _print_round_results(self, prize: Prize, winners: list[User]):
        print(f"\nResults for {prize.name}:")
        if not winners:
            print("  (no winners)")
        for position, user in enumerate(winners, 1):
            print(f"  {position}. {user.name} ({user.department})")

    def _print_summary(self, prizes: list[Prize]):
        if self.lottery is None:
            return
        grouped = self.lottery.result_manager.get_winners_by_prize(prizes)
        print("\n######################## Final winner list ########################")
        print("Name | Department | Prize")
        for prize in prizes:
            for winner in grouped.get(prize.name, []):
                print(f"{winner.user.name} | {winner.user.department} | {winner.prize_name}")
        total = sum(len(v) for v in grouped.values())
        print(f"Total winners: {total}")

    # -------------------------------------------------------------------- export
    def _export(self):
        if self.lottery is None or not self.lottery.result_manager.winners:
            print("No lottery results to export yet.")
            return
        _, message = self.lottery.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)


def main():
    try:
        LotterySystemCLI().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
