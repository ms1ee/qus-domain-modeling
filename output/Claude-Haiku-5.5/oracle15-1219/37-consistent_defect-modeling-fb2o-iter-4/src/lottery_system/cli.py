"""Command-line interface for the team building lottery system."""

from __future__ import annotations

from typing import Callable, Optional

from lottery_system.models import DRAWER_LI_BIN, Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotterySystemCLI:
    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[..., None] = print,
    ) -> None:
        self._input = input_func
        self._print = output_func
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.list_source: Optional[str] = None
        self.result_manager: Optional[ResultManager] = None
        self.lottery_manager: Optional[LotteryManager] = None

    # ----- helpers -------------------------------------------------------

    def _ask(self, prompt: str) -> str:
        return self._input(prompt)

    def _parse_int(self, prompt: str) -> int:
        while True:
            raw = self._ask(prompt).strip()
            try:
                return int(raw)
            except ValueError:
                self._print("Please enter a valid integer.")

    # ----- main loop -----------------------------------------------------

    def run(self) -> None:
        self._print("=== Company Team Building Smart Lottery System ===")
        while True:
            self._print_main_menu()
            choice = self._ask("Select an option: ").strip()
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
                self._export_results()
            elif choice == "0":
                self._print("Goodbye!")
                return
            else:
                self._print("Invalid option, please try again.")

    def _print_main_menu(self) -> None:
        self._print("\n----- Main Menu -----")
        self._print("1. Load built-in default team building list")
        self._print("2. Upload custom txt list (format: Name,Department)")
        self._print("3. View department groups and member counts")
        self._print("4. Prize configuration")
        self._print("5. Start lottery")
        self._print("6. Export winner list")
        self._print("0. Exit")

    # ----- list management ----------------------------------------------

    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._apply_users(users, errors, "built-in default list")

    def _upload_custom_list(self) -> None:
        path = self._ask("Enter the path of the txt participant list: ").strip().strip('"')
        if not path:
            self._print("No path entered, upload cancelled.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        self._apply_users(users, errors, path)

    def _apply_users(self, users: list[User], errors: list[str], source: str) -> None:
        for error in errors:
            self._print(error)
        valid, duplicates = self.list_manager.validate_users(users)
        for dup in duplicates:
            self._print(f"Duplicate Name: '{dup.name}' ({dup.department}) appears more than once.")

        if not errors and not duplicates:
            self.users = valid
            self.list_source = source
            self._print(f"Loaded {len(valid)} participant(s) from {source}.")
            return

        if not valid:
            self._print("No valid data found. Upload terminated.")
            return

        self._print(
            f"Found {len(errors)} format error(s) and {len(duplicates)} duplicate(s)."
        )
        while True:
            choice = self._ask(
                "[r] remove invalid/duplicate data and keep valid entries, [t] terminate upload: "
            ).strip().lower()
            if choice == "r":
                self.users = valid
                self.list_source = source
                self._print(f"Loaded {len(valid)} valid participant(s) from {source}.")
                return
            if choice == "t":
                self._print("Upload terminated. Previous list (if any) is kept.")
                return
            self._print("Invalid choice, please enter 'r' or 't'.")

    def _show_groups(self) -> None:
        if not self.users:
            self._print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._print("Current valid department groups:")
        for department, count in info.items():
            self._print(f"  {department}: {count} person(s)")
        self._print(f"Total: {len(self.users)} participant(s)")

    # ----- prize configuration ------------------------------------------

    def _prize_menu(self) -> None:
        while True:
            self._print("\n----- Prize Configuration -----")
            self._print("1. Load preset prizes")
            self._print("2. Add custom prize")
            self._print("3. Configure avoidance groups for a prize")
            self._print("4. Reorder prizes")
            self._print("5. View prizes")
            self._print("0. Back")
            choice = self._ask("Select an option: ").strip()
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    self._print(error)
                if not errors:
                    self._print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._configure_avoid_groups()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                self._show_prizes()
            elif choice == "0":
                return
            else:
                self._print("Invalid option, please try again.")

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity = self._parse_int("Prize quantity: ")
        drawer = self._ask("Associated lottery person (leave blank for none): ")
        groups_raw = self._ask("Avoidance groups, comma separated (leave blank for none): ")
        groups = [g for g in groups_raw.split(",") if g.strip()]
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer or None)
        except ValueError as exc:
            self._print(f"Cannot add prize: {exc}")
            return
        self._print(f"Prize added: {prize.name} (quantity {prize.quantity}).")

    def _configure_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured yet.")
            return
        self._show_prizes()
        index = self._parse_int("Enter the serial number of the prize: ")
        if not 1 <= index <= len(prizes):
            self._print("Invalid serial number.")
            return
        groups_raw = self._ask("Avoidance groups, comma separated (blank for none): ")
        groups = [g for g in groups_raw.split(",") if g.strip()]
        if self.prize_manager.set_avoid_groups(prizes[index - 1].name, groups):
            self._print("Avoidance groups updated.")
        else:
            self._print("Prize not found.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured yet.")
            return
        self._show_prizes()
        raw = self._ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            self._print("Invalid input: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._print("Prize order updated.")
        else:
            self._print("Invalid order: every serial number must appear exactly once.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured yet.")
            return
        self._print("Current prize order:")
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "None"
            groups = ", ".join(prize.avoid_groups) or "None"
            self._print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {drawer} | avoidance groups: {groups}"
            )

    # ----- lottery process ----------------------------------------------

    def _start_lottery(self) -> None:
        if not self.users:
            self._print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("Please configure prizes first.")
            return

        self.lottery_manager = LotteryManager(self.users)
        self.result_manager = ResultManager()
        self._print("\n===== Lottery started =====")
        self._print(
            "During a round: press Enter to draw the next winner, "
            "or type 'pause' / 'terminate'."
        )
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, total, prize)
        self._print("\n===== All rounds completed =====")
        self._show_final_results(prizes)

    def _describe_rule(self, prize: Prize) -> str:
        if prize.associated_drawer == DRAWER_LI_BIN:
            return "Only previous winners are excluded; avoidance groups do not apply."
        parts = ["Previous winners are excluded."]
        if prize.avoid_groups:
            parts.append(
                f"Members of avoidance group(s) {', '.join(prize.avoid_groups)} "
                "are drawn only after other members."
            )
        if self.lottery_manager is not None and self.lottery_manager.is_cheng_ru_protection_active(prize):
            parts.append("Cheng Ru group protection is active: only Cheng Ru group members are eligible.")
        return " ".join(parts)

    def _wait_until_resumed(self) -> str:
        while True:
            cmd = self._ask("Type 'continue' to resume or 'terminate' to end this round: ").strip().lower()
            if cmd in ("continue", "terminate"):
                return cmd
            self._print("Invalid command. Please type 'continue' or 'terminate'.")

    def _run_round(self, index: int, total: int, prize: Prize) -> None:
        lm = self.lottery_manager
        rm = self.result_manager
        self._print(f"\n--- Round {index}/{total}: {prize.name} ---")
        self._print(f"Quantity: {prize.quantity}")
        self._print(f"Rule: {self._describe_rule(prize)}")

        lm.start_round(prize)
        round_winners = []
        while len(round_winners) < prize.quantity:
            cmd = self._ask("[Enter]=draw next / pause / terminate: ").strip().lower()
            if cmd == "pause":
                self._print("Lottery paused.")
                if self._wait_until_resumed() == "terminate":
                    self._print("Current round terminated, remaining winners skipped.")
                    break
                self._print("Lottery resumed.")
                continue
            if cmd == "terminate":
                self._print("Current round terminated, remaining winners skipped.")
                break
            if cmd == "continue":
                self._print("Lottery is not paused.")
                continue
            if cmd not in ("", "draw"):
                self._print(f"Unknown command '{cmd}'.")
                continue

            winner = lm.draw_next(prize)
            if winner is None:
                self._print("No eligible participants remain for this prize.")
                break
            position = len(round_winners) + 1
            self._print(f"Currently drawing the {ordinal(position)} winner...")
            winning = rm.add_winner(winner, prize)
            round_winners.append(winning)
            self._print(
                f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!"
            )

        lm.end_round(prize)
        self._print(f"Round finished: {len(round_winners)}/{prize.quantity} winner(s) drawn.")

    def _show_final_results(self, prizes: list[Prize]) -> None:
        if self.result_manager is None:
            return
        ordered = sorted(prizes, key=lambda p: -p.level)
        grouped = self.result_manager.get_winners_by_prize(ordered)
        self._print("\n===== Final Winner List =====")
        for prize in ordered:
            self._print(f"[{prize.name}]")
            winners = grouped.get(prize.name, [])
            if not winners:
                self._print("  (no winners)")
            for winner in winners:
                self._print(
                    f"  {winner.order}. {winner.user.name} ({winner.user.department}) "
                    f"- {prize.name}"
                )

    def _export_results(self) -> None:
        if self.result_manager is None:
            self._print("No lottery results yet. Please run the lottery first.")
            return
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        self._print(message if success else f"Error: {message}")


def main() -> None:
    try:
        LotterySystemCLI().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting the lottery system.")
