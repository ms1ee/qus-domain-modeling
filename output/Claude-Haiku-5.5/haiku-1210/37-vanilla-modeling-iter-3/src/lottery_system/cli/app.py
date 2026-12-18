"""Interactive command-line application for the lottery system."""

from __future__ import annotations

import re
import time

from lottery_system.cli.input_reader import CONTROL_COMMANDS, InputClosed, InputReader
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

DRAW_DELAY_SECONDS = 0.6
POLL_INTERVAL_SECONDS = 0.05


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryApp:
    """Menu-driven controller for the whole lottery workflow."""

    def __init__(self, reader: InputReader | None = None) -> None:
        self._reader = reader or InputReader()
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self._handlers = {
            "1": self._load_default_list,
            "2": self._upload_custom_list,
            "3": self._view_groups,
            "4": self._load_preset_prizes,
            "5": self._add_custom_prize,
            "6": self._set_avoid_groups,
            "7": self._view_and_reorder_prizes,
            "8": self._start_lottery,
            "9": self._export_results,
        }

    # ----- main loop -----------------------------------------------------
    def run(self) -> None:
        print("Welcome to the Company Team Building Smart Lottery System")
        try:
            while True:
                self._print_menu()
                choice = self._ask("Select an option: ").strip()
                if choice == "0":
                    print("Goodbye!")
                    return
                handler = self._handlers.get(choice)
                if handler is None:
                    print("Invalid option, please try again.")
                    continue
                handler()
        except InputClosed:
            print("\nInput closed. Exiting.")

    def _print_menu(self) -> None:
        print("\n========== Team Building Lottery ==========")
        print(f"Participants: {len(self.users)} | Prize rounds: {len(self.prize_manager.get_prizes())}")
        print("1. Load default team building list")
        print("2. Upload custom participant list (txt)")
        print("3. View department groups")
        print("4. Load preset prize library")
        print("5. Add custom prize")
        print("6. Set avoidance groups for a prize")
        print("7. View / reorder prize rounds")
        print("8. Start lottery")
        print("9. Export winner list (CSV in txt)")
        print("0. Exit")

    # ----- input helpers -------------------------------------------------
    def _ask(self, prompt: str) -> str:
        line = self._reader.get_line(prompt)
        if line is None:
            raise InputClosed()
        return line

    def _ask_int(self, prompt: str, minimum: int, maximum: int | None = None) -> int:
        while True:
            raw = self._ask(prompt).strip()
            if raw.isdigit():
                value = int(raw)
                if value >= minimum and (maximum is None or value <= maximum):
                    return value
            upper = "" if maximum is None else f" and {maximum}"
            print(f"Please enter an integer between {minimum}{upper}.")

    @staticmethod
    def _parse_numbers(raw: str, upper: int) -> list[int] | None:
        tokens = [t for t in re.split(r"[,\s]+", raw.strip()) if t]
        if not tokens:
            return None
        numbers: list[int] = []
        for token in tokens:
            if not token.isdigit():
                return None
            value = int(token)
            if not 1 <= value <= upper:
                return None
            if value not in numbers:
                numbers.append(value)
        return numbers

    # ----- participant list ----------------------------------------------
    def _set_users(self, users: list[User]) -> None:
        self.users = list(users)
        print(f"Participant list updated: {len(self.users)} valid participant(s).")
        self._print_groups()

    def _group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    def _print_groups(self) -> None:
        groups = self.list_manager.get_group_info(self.users)
        if not groups:
            print("No department groups available.")
            return
        print("Department groups:")
        for index, (group, count) in enumerate(groups.items(), start=1):
            print(f"  {index}. {group}: {count} member(s)")

    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        for error in errors:
            print(error)
        self._set_users(users)

    def _upload_custom_list(self) -> None:
        path = self._ask("Enter the path of the txt participant list: ").strip().strip('"')
        if not path:
            print("No path entered.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        if errors:
            print(f"Found {len(errors)} format error(s):")
            for error in errors:
                print(f"  {error}")
            if not self._confirm_remove_or_terminate():
                self.list_manager.upload_terminated = True
                print("Upload terminated. Current participant list is unchanged.")
                return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"Found {len(duplicates)} duplicate name(s):")
            for user in duplicates:
                print(f"  Duplicate: {user.name} ({user.department})")
            if not self._confirm_remove_or_terminate():
                self.list_manager.upload_terminated = True
                print("Upload terminated. Current participant list is unchanged.")
                return

        if not valid:
            print("No valid participants found in the file.")
            return
        self._set_users(valid)

    def _confirm_remove_or_terminate(self) -> bool:
        """Returns True to remove invalid data and continue, False to terminate."""
        while True:
            answer = self._ask(
                "Enter 'r' to remove the invalid data and continue, or 't' to terminate the upload: "
            ).strip().lower()
            if answer == "r":
                return True
            if answer == "t":
                return False
            print("Please enter 'r' or 't'.")

    def _view_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        self._print_groups()

    # ----- prizes --------------------------------------------------------
    def _print_prizes(self, prizes: list[Prize]) -> None:
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {avoid}"
            )

    def _select_groups(self) -> list[str]:
        names = self._group_names()
        if not names:
            print("No department groups available; no avoidance groups set.")
            return []
        print("Available department groups:")
        for index, name in enumerate(names, start=1):
            print(f"  {index}. {name}")
        while True:
            raw = self._ask("Select avoidance groups by number, separated by commas (blank for none): ").strip()
            if not raw:
                return []
            indexes = self._parse_numbers(raw, len(names))
            if indexes is None:
                print("Invalid selection, please try again.")
                continue
            return [names[i - 1] for i in indexes]

    def _load_preset_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        for error in errors:
            print(f"Warning: {error}")
        if not errors:
            print("Preset prize library loaded.")
        self._print_prizes(self.prize_manager.get_prizes())

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ").strip()
        if not name:
            print("Prize name must not be empty.")
            return
        quantity = self._ask_int("Quantity: ", 1)
        drawer = self._ask("Associated lottery person (blank for none): ").strip() or None
        groups = self._select_groups()
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            print(f"Could not add prize: {exc}")
            return
        print(f"Prize '{name}' added as round {len(self.prize_manager.get_prizes())}.")

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prizes(prizes)
        position = self._ask_int(f"Prize serial number (1-{len(prizes)}): ", 1, len(prizes))
        groups = self._select_groups()
        if self.prize_manager.set_avoid_groups(position, groups):
            print(f"Avoidance groups updated for prize {position}.")
        else:
            print("Could not update avoidance groups.")

    def _view_and_reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prizes(prizes)
        raw = self._ask(
            "Enter new round order as serial numbers (e.g. 2 1 3), or blank to keep current order: "
        ).strip()
        if not raw:
            return
        tokens = [t for t in re.split(r"[,\s]+", raw) if t]
        if not tokens or not all(t.isdigit() for t in tokens):
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes([int(t) for t in tokens]):
            print("Prize order updated:")
            self._print_prizes(self.prize_manager.get_prizes())
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # ----- lottery process -----------------------------------------------
    def _start_lottery(self) -> None:
        if not self.users:
            print("No participants loaded. Use option 1 or 2 first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Use option 4 or 5 first.")
            return
        self._ask("Press Enter to start the lottery...")
        self.lottery = LotteryManager(self.users)
        print("\n##### Lottery started #####")
        print("During a draw you may type: 'pause', 'continue' or 'terminate' (ends the current round).")

        for index, prize in enumerate(prizes, start=1):
            self._run_round(self.lottery, prize, index, len(prizes))

        print("\n##### Lottery finished #####")
        self._print_summary(prizes)
        answer = self._ask("Export the winner list now? (y/n): ").strip().lower()
        if answer in ("y", "yes"):
            self._export_for(prizes)

    def _run_round(self, lottery: LotteryManager, prize: Prize, index: int, total: int) -> list[User]:
        print(f"\n=== Round {index}/{total}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print(f"Lottery person: {prize.associated_drawer or 'none'}")
        print(f"Rule: {lottery.describe_rule(prize)}")

        winners: list[User] = []
        for position in range(1, prize.quantity + 1):
            if self._poll_controls():
                print("Round terminated early.")
                break
            print(f"Currently drawing the {ordinal(position)} winner...")
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize.")
                break
            winners.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")
            if position < prize.quantity and self._sleep_with_controls(DRAW_DELAY_SECONDS):
                print("Round terminated early.")
                break

        lottery.finish_round(prize, winners)
        if winners:
            print("Round results (winning order):")
            for order, user in enumerate(winners, start=1):
                print(f"  {order}. {user.name} | {user.department}")
        else:
            print("No winners in this round.")
        return winners

    def _poll_controls(self) -> bool:
        """Handle pending control commands. Returns True if the current round should end."""
        command = self._reader.take_control_command(CONTROL_COMMANDS)
        if command is None or command == "continue":
            return False
        if command == "terminate":
            return True
        # command == "pause"
        print("Lottery paused. Enter 'continue' to resume or 'terminate' to end this round.")
        resumed = self._reader.wait_for_command(("continue", "terminate"))
        if resumed == "continue":
            print("Lottery resumed.")
            return False
        return True

    def _sleep_with_controls(self, seconds: float) -> bool:
        """Wait while still responding to control commands. Returns True if round should end."""
        end = time.monotonic() + seconds
        while True:
            if self._poll_controls():
                return True
            remaining = end - time.monotonic()
            if remaining <= 0:
                return False
            time.sleep(min(POLL_INTERVAL_SECONDS, remaining))

    def _print_summary(self, prizes: list[Prize]) -> None:
        if self.lottery is None:
            print("No lottery results yet.")
            return
        by_prize = self.lottery.result_manager.get_winners_by_prize(prizes)
        print("\n===== Final Winner List =====")
        for prize_name, winners in by_prize.items():
            print(f"\n[{prize_name}]")
            if not winners:
                print("  (no winners)")
            for order, winner in enumerate(winners, start=1):
                print(f"  {order}. {winner.user.name} | {winner.user.department} | {winner.prize_name}")

    # ----- export --------------------------------------------------------
    def _export_results(self) -> None:
        if self.lottery is None:
            print("No lottery has been run yet.")
            return
        self._export_for(self.prize_manager.get_prizes())

    def _export_for(self, prizes: list[Prize]) -> None:
        manager: ResultManager = self.lottery.result_manager if self.lottery else ResultManager()
        _, message = manager.export_to_csv(prizes)
        print(message)


def main() -> None:
    LotteryApp().run()
