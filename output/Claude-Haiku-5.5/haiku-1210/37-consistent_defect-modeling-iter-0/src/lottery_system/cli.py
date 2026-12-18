"""Command-line interface for the team building lottery system."""
from __future__ import annotations

import time
from typing import Callable, Optional

from lottery_system.constants import LOTTERY_PERSONS
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import Winner, ResultManager, prize_level_key

MAIN_MENU = """
----- Main Menu -----
1. Load participant list
2. View department groups
3. Prize configuration
4. Start lottery
5. View winner summary
6. Export winner list (txt/CSV)
0. Exit"""

PRIZE_MENU = """
----- Prize Configuration -----
1. Load preset prize library
2. Add custom prize
3. Set avoidance groups for a prize
4. Set associated lottery person for a prize
5. Reorder lottery sequence
6. View prizes
0. Back"""

ROUND_STATUS_COMPLETED = "completed"
ROUND_STATUS_TERMINATED = "terminated"
ROUND_STATUS_EXHAUSTED = "exhausted"


def _ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemCLI:
    """Interactive command-line controller for the whole lottery workflow."""

    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[..., None] = print,
        draw_delay: float = 0.0,
    ) -> None:
        self._ask = input_func
        self._say = output_func
        self._delay = draw_delay
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery_manager: Optional[LotteryManager] = None
        self._drawn_prizes: set[str] = set()

    # ------------------------------------------------------------ helpers
    def _read(self, prompt: str) -> str:
        return self._ask(prompt).strip()

    def _reset_lottery_state(self) -> None:
        self.lottery_manager = None
        self.result_manager = ResultManager()
        self._drawn_prizes = set()

    def _format_prize(self, index: int, prize: Prize) -> str:
        groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "-"
        drawer = prize.associated_drawer or "-"
        return (f"{index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoidance groups: {groups}")

    def _pick_prize_index(self) -> Optional[int]:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes configured yet.")
            return None
        for position, prize in enumerate(prizes, start=1):
            self._say(self._format_prize(position, prize))
        raw = self._read("Enter prize serial number (0 to cancel): ")
        if not raw.isdigit() or not 1 <= int(raw) <= len(prizes):
            if raw != "0":
                self._say("Invalid prize serial number.")
            return None
        return int(raw) - 1

    # ------------------------------------------------------------ main loop
    def run(self) -> None:
        self._say("=== Company Team Building Smart Lottery System ===")
        while True:
            self._say(MAIN_MENU)
            choice = self._read("Select an option: ")
            if choice == "1":
                self._load_participants()
            elif choice == "2":
                self._show_groups()
            elif choice == "3":
                self._prize_menu()
            elif choice == "4":
                self._start_lottery()
            elif choice == "5":
                self._show_summary()
            elif choice == "6":
                self._export()
            elif choice == "0":
                self._say("Goodbye!")
                return
            else:
                self._say("Invalid option, please try again.")

    # ------------------------------------------------------------ list management
    def _load_participants(self) -> None:
        self._say("1. Built-in default team building list\n"
                  "2. Upload custom txt list (each line: Name,Department Group)\n"
                  "0. Cancel")
        choice = self._read("Select a list source: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._read("Enter txt file path: ").strip("'\"")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if errors or duplicates:
            self._say(f"Found {len(errors)} format error(s) and {len(duplicates)} duplicate name(s):")
            for error in errors:
                self._say(f"  {error}")
            for duplicate in duplicates:
                self._say(f"  Duplicate name ignored: {duplicate.name} ({duplicate.department})")
            while True:
                action = self._read(
                    "Enter 'R' to remove invalid data and continue, or 'T' to terminate upload: "
                ).lower()
                if action == "t":
                    self._say("Upload terminated. The previous list is kept.")
                    return
                if action == "r":
                    break
                self._say("Please enter 'R' or 'T'.")

        if not valid:
            self._say("No valid participants found. The list was not loaded.")
            return

        self.users = valid
        self._reset_lottery_state()
        self._say(f"Loaded {len(valid)} valid participant(s).")

    def _show_groups(self) -> None:
        if not self.users:
            self._say("Please load a participant list first.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._say("Department groups:")
        for group in sorted(info):
            self._say(f"  {group}: {info[group]} people")
        self._say(f"Total: {len(self.users)} people in {len(info)} groups")

    # ------------------------------------------------------------ prize management
    def _prize_menu(self) -> None:
        while True:
            self._say(PRIZE_MENU)
            choice = self._read("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        self._say(error)
                else:
                    self._say("Preset prize library loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._configure_avoid_groups()
            elif choice == "4":
                self._configure_drawer()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "6":
                prizes = self.prize_manager.get_prizes()
                if not prizes:
                    self._say("No prizes configured yet.")
                for position, prize in enumerate(prizes, start=1):
                    self._say(self._format_prize(position, prize))
            elif choice == "0":
                return
            else:
                self._say("Invalid option, please try again.")

    def _add_custom_prize(self) -> None:
        name = self._read("Prize name: ")
        raw_quantity = self._read("Prize quantity: ")
        if not raw_quantity.isdigit():
            self._say("Quantity must be a positive integer.")
            return
        groups_raw = self._read("Avoidance groups (comma-separated, blank for none): ")
        groups = [item for item in groups_raw.split(",") if item.strip()]
        self._say("Lottery persons: " + ", ".join(LOTTERY_PERSONS))
        drawer = self._read("Associated lottery person (blank for none): ")
        try:
            prize = self.prize_manager.add_prize(name, int(raw_quantity), groups, drawer or None)
        except ValueError as exc:
            self._say(f"Cannot add prize: {exc}")
            return
        self._say(f"Prize added: {prize.name}")
        self._reset_draw_progress_if_needed()

    def _reset_draw_progress_if_needed(self) -> None:
        """Newly added prizes are simply pending; nothing else needs resetting."""
        return None

    def _configure_avoid_groups(self) -> None:
        index = self._pick_prize_index()
        if index is None:
            return
        if self.users:
            info = self.list_manager.get_group_info(self.users)
            self._say("Available groups: " + ", ".join(sorted(info)))
        raw = self._read("Avoidance groups (comma-separated, blank to clear): ")
        groups = [item for item in raw.split(",") if item.strip()]
        self.prize_manager.set_avoid_groups(index, groups)
        self._say("Avoidance groups updated.")

    def _configure_drawer(self) -> None:
        index = self._pick_prize_index()
        if index is None:
            return
        self._say("Lottery persons: " + ", ".join(LOTTERY_PERSONS))
        drawer = self._read("Associated lottery person (blank to clear): ")
        self.prize_manager.set_associated_drawer(index, drawer or None)
        self._say("Associated lottery person updated.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes configured yet.")
            return
        for position, prize in enumerate(prizes, start=1):
            self._say(self._format_prize(position, prize))
        raw = self._read("Enter new order as serial numbers (e.g. '2 1 3'): ")
        tokens = raw.replace(",", " ").split()
        if not all(token.isdigit() for token in tokens):
            self._say("Invalid order: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes([int(token) for token in tokens]):
            self._say("Lottery sequence updated.")
        else:
            self._say("Invalid order: every serial number must appear exactly once.")

    # ------------------------------------------------------------ lottery process
    def _start_lottery(self) -> None:
        if not self.users:
            self._say("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("Please configure prizes first.")
            return

        pending = [prize for prize in prizes if prize.name not in self._drawn_prizes]
        if not pending:
            self._say("All prizes have already been drawn.")
            self._show_summary()
            return

        if self.lottery_manager is None:
            self.lottery_manager = LotteryManager(self.users)

        self._say(f"Starting lottery with {len(pending)} round(s).")
        for round_no, prize in enumerate(pending, start=1):
            self._say(f"\n=== Round {round_no}/{len(pending)}: {prize.name} ===")
            self._say(f"Quantity: {prize.quantity}")
            self._say(f"Lottery person: {prize.associated_drawer or '-'}")
            self._say(f"Rules: {self.lottery_manager.describe_rules(prize)}")

            status, round_winners = self._run_round(prize)
            self._drawn_prizes.add(prize.name)

            if round_winners:
                self._say(f"Round results for {prize.name}:")
                for winner in round_winners:
                    self._say(f"  #{winner.winning_order} {winner.name} ({winner.department})")
            if status == ROUND_STATUS_TERMINATED:
                self._say("Round terminated and skipped.")
            elif status == ROUND_STATUS_EXHAUSTED:
                self._say("Round ended early: no eligible participants left.")

        self._say("\n=== Lottery finished ===")
        self._show_summary()

    def _run_round(self, prize: Prize) -> tuple[str, list[Winner]]:
        round_winners: list[Winner] = []
        paused = False

        for draw_no in range(1, prize.quantity + 1):
            while True:
                if paused:
                    command = self._read(
                        "[PAUSED] Type 'continue' to resume or 'terminate' to end this round: "
                    ).lower()
                else:
                    command = self._read(
                        f"Currently drawing the {_ordinal(draw_no)} winner. "
                        "Press Enter to draw, or type 'pause' / 'terminate': "
                    ).lower()

                if command == "terminate":
                    return ROUND_STATUS_TERMINATED, round_winners

                if paused:
                    if command == "continue":
                        paused = False
                        self._say("Lottery resumed.")
                    elif command:
                        self._say("Lottery is paused. Type 'continue' or 'terminate'.")
                    continue

                if command == "pause":
                    paused = True
                    self._say("Lottery paused.")
                    continue
                if command == "continue":
                    self._say("Lottery is not paused.")
                    continue
                if command == "":
                    break
                self._say("Unknown command. Use Enter, 'pause', or 'terminate'.")

            if self._delay > 0:
                self._say("Drawing...")
                time.sleep(self._delay)

            user = self.lottery_manager.draw_winner(prize)
            if user is None:
                self._say("No eligible participants remain for this prize.")
                return ROUND_STATUS_EXHAUSTED, round_winners

            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            self._say(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        return ROUND_STATUS_COMPLETED, round_winners

    # ------------------------------------------------------------ results
    def _show_summary(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not self.result_manager.get_all_winners():
            self._say("No winners yet.")
            return
        ordered = sorted(prizes, key=prize_level_key)
        grouped = self.result_manager.get_winners_by_prize(ordered)
        self._say("\n===== Winner Summary =====")
        for prize in ordered:
            winners = grouped.get(prize.name, [])
            self._say(f"{prize.name}:")
            if not winners:
                self._say("  (no winners)")
            for winner in winners:
                self._say(f"  #{winner.winning_order} {winner.name} ({winner.department}) "
                          f"at {winner.winning_time:%H:%M:%S}")

    def _export(self) -> None:
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        self._say(message)


def main() -> int:
    cli = LotterySystemCLI()
    try:
        cli.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting the lottery system.")
    return 0


if __name__ == "__main__":
    main()
