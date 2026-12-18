"""Command-line interface and lottery process control."""

import time
from datetime import datetime

from lottery_system.models import Prize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner
from lottery_system.utils import normalize


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive command-line application."""

    def __init__(self, input_func=input, output_func=print, draw_delay: float = 0.3) -> None:
        self._input = input_func
        self._print = output_func
        self._draw_delay = draw_delay
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.lottery_manager: LotteryManager | None = None
        self.users = []
        self.process_status = "IDLE"
        self.current_round_index = 0
        self.start_time: datetime | None = None

    # ----------------------------------------------------------------- utilities
    def _ask(self, prompt: str = "") -> str:
        return self._input(prompt).strip()

    def _out(self, message: str = "") -> None:
        self._print(message)

    # ---------------------------------------------------------------- main loop
    def run(self) -> None:
        self._out("=== Company Team Building Smart Lottery System ===")
        while True:
            self._out("\n--- Main Menu ---")
            self._out("1. Load built-in default participant list")
            self._out("2. Upload custom txt participant list")
            self._out("3. View department groups")
            self._out("4. Prize configuration")
            self._out("5. Start lottery")
            self._out("6. Export results")
            self._out("0. Exit")
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._load_default_list()
            elif choice == "2":
                self._upload_custom_list()
            elif choice == "3":
                self._show_groups()
            elif choice == "4":
                self._prize_menu()
            elif choice == "5":
                self._start_lottery()
            elif choice == "6":
                self._export()
            elif choice == "0":
                self._out("Goodbye!")
                return
            else:
                self._out("Invalid option, please try again.")

    # ------------------------------------------------------- participant list
    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._finalize_list(users, errors)

    def _upload_custom_list(self) -> None:
        path = self._ask("Enter the path of the txt file (one 'Name,Department Group' per line): ")
        path = path.strip('"').strip("'")
        users, errors = self.list_manager.load_custom_list(path)
        self._finalize_list(users, errors)

    def _finalize_list(self, users, errors) -> bool:
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            if not valid:
                self._out("The list contains no valid participants.")
                return False
            self.users = valid
            self._out(f"Participant list loaded: {len(valid)} participants.")
            return True

        self._out("Verification found issues:")
        for error in errors:
            self._out(f"  - {error}")
        for dup in duplicates:
            self._out(f"  - Duplicate name: {dup.name} ({dup.department})")

        while True:
            choice = self._ask(
                "Type 'remove' to remove invalid/duplicate data and continue, "
                "or 'terminate' to cancel the upload: "
            ).lower()
            if choice == "remove":
                if not valid:
                    self._out("No valid data remains; upload cancelled.")
                    return False
                self.users = valid
                self._out(
                    f"Invalid/duplicate data removed. Participant list loaded: {len(valid)} participants."
                )
                return True
            if choice == "terminate":
                self._out("Upload terminated. Previous list (if any) is kept.")
                return False
            self._out("Please type 'remove' or 'terminate'.")

    def _show_groups(self) -> None:
        if not self.users:
            self._out("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._out("Department groups:")
        for dept in sorted(info):
            self._out(f"  {dept}: {info[dept]} people")
        self._out(f"Total: {len(self.users)} people")

    # ------------------------------------------------------------ prize config
    def _prize_menu(self) -> None:
        while True:
            self._out("\n--- Prize Configuration ---")
            self._out("1. Load preset prizes")
            self._out("2. Add custom prize")
            self._out("3. View prizes")
            self._out("4. Reorder prizes")
            self._out("0. Back")
            choice = self._ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for err in errors:
                        self._out(f"  - {err}")
                else:
                    self._out("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._view_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                self._out("Invalid option, please try again.")

    def _select_avoid_groups(self) -> list[str]:
        if not self.users:
            self._out("No participant list loaded; no avoidance groups can be selected.")
            return []
        groups = sorted(self.list_manager.get_group_info(self.users))
        for idx, group in enumerate(groups, start=1):
            self._out(f"  {idx}. {group}")
        raw = self._ask("Enter avoidance group numbers separated by commas (blank for none): ")
        if not raw:
            return []
        selected: list[str] = []
        for token in raw.replace(" ", "").split(","):
            if token.isdigit() and 1 <= int(token) <= len(groups):
                group = groups[int(token) - 1]
                if group not in selected:
                    selected.append(group)
            elif token:
                self._out(f"  Ignored invalid group number: {token}")
        return selected

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            self._out("Prize name must not be empty.")
            return
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            self._out("Quantity must be an integer.")
            return
        if quantity < 1:
            self._out("Quantity must be at least 1.")
            return
        avoid_groups = self._select_avoid_groups()
        drawer = self._ask("Associated lottery person (leave blank for none): ") or None
        try:
            self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
        except ValueError as exc:
            self._out(f"Cannot add prize: {exc}")
            return
        self._out(f"Prize '{name}' added.")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._out("No prizes configured.")
            return
        for idx, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "None"
            self._out(
                f"{idx}. {prize.name} | Quantity: {prize.quantity} | "
                f"Avoid groups: {groups} | Lottery person: {drawer}"
            )

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._out("No prizes configured.")
            return
        self._view_prizes()
        raw = self._ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        tokens = raw.replace(",", " ").split()
        try:
            order = [int(t) for t in tokens]
        except ValueError:
            self._out("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._out("Prize order updated.")
        else:
            self._out("Invalid order: each serial number must appear exactly once.")

    # --------------------------------------------------------- lottery process
    def _start_lottery(self) -> None:
        if not self.users:
            self._out("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._out("Please configure prizes first.")
            return

        self.lottery_manager = LotteryManager(self.users)
        self.result_manager = ResultManager()
        self.process_status = "RUNNING"
        self.start_time = datetime.now()
        self._out(f"\nLottery started at {self.start_time:%Y-%m-%d %H:%M:%S}")

        for idx, prize in enumerate(prizes, start=1):
            self.current_round_index = idx
            self._out(f"\n=== Round {idx}: {prize.name} ===")
            self._out(f"Quantity: {prize.quantity}")
            self._out(f"Rule: {self.lottery_manager.describe_rules(prize)}")
            self._run_round(prize)

        self.process_status = "COMPLETED"
        self._show_final_results(prizes)

    def _run_round(self, prize: Prize) -> None:
        round_winners: list[Winner] = []
        for order in range(1, prize.quantity + 1):
            action = self._await_command(order)
            if action == "terminate":
                self._out("Round terminated manually; skipping to the next round.")
                break

            self._out(f"Currently drawing the {ordinal(order)} winner...")
            if self._draw_delay > 0:
                time.sleep(self._draw_delay)

            user = self.lottery_manager.draw(prize)
            if user is None:
                self._out("No eligible candidates remain for this prize; skipping remaining draws.")
                break

            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            self._out(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        if round_winners:
            self._out(f"Round results for {prize.name}:")
            for w in round_winners:
                self._out(f"  #{w.winning_order} {w.user.name} ({w.user.department})")
        else:
            self._out(f"No winners were drawn for {prize.name}.")

    def _await_command(self, order: int) -> str:
        """Wait for the operator before a draw. Returns 'draw' or 'terminate'."""
        while True:
            cmd = normalize(
                self._ask(
                    f"Press Enter to draw the {ordinal(order)} winner, "
                    "or type 'pause' / 'terminate': "
                )
            )
            if cmd == "":
                return "draw"
            if cmd == "terminate":
                return "terminate"
            if cmd == "pause":
                self.process_status = "PAUSED"
                self._out("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = normalize(self._ask("(paused) > "))
                    if resume == "continue":
                        self.process_status = "RUNNING"
                        self._out("Lottery resumed.")
                        return "draw"
                    if resume == "terminate":
                        self.process_status = "RUNNING"
                        return "terminate"
                    self._out("Invalid command while paused. Use 'continue' or 'terminate'.")
            self._out("Invalid command. Press Enter, or type 'pause' / 'terminate'.")

    def _show_final_results(self, prizes: list[Prize]) -> None:
        grouped = self.result_manager.get_winners_by_prize(prizes)
        self._out("\n=== Final Winner List ===")
        total = 0
        for prize in prizes:
            winners = grouped.get(prize.name, [])
            for w in winners:
                total += 1
                self._out(f"{w.user.name} | {w.user.department} | {prize.name}")
        if total == 0:
            self._out("No winners were drawn.")
        else:
            self._out(f"Total winners: {total}")
        self._out("Use menu option 6 to export the results.")

    # ----------------------------------------------------------------- export
    def _export(self) -> None:
        prizes = self.prize_manager.get_prizes()
        _, message = (True, "")
        success, message = self.result_manager.export_to_csv(prizes)
        self._out(message)


def main() -> int:
    cli = LotteryCLI()
    try:
        cli.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the lottery system.")
    return 0
