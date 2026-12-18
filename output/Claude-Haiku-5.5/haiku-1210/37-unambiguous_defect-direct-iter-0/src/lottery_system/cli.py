"""Command-line interaction for the lottery system."""

from __future__ import annotations

from collections.abc import Callable

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, ordered_prizes

MAIN_MENU = """
========== Team Building Smart Lottery ==========
1. Load default team building list
2. Upload custom txt list (format: Name,Department)
3. View department groups
4. Manage prizes
5. Start lottery
6. View winner results
7. Export results to txt
0. Exit
"""

PRIZE_MENU = """
---------- Prize Management ----------
1. View prizes (lottery order)
2. Load preset prize library
3. Add custom prize
4. Set group avoidance for a prize
5. Reorder prizes
6. Remove a prize
0. Back to main menu
"""


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryCLI:
    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[..., None] = print,
    ) -> None:
        self._input = input_func
        self._output = output_func
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []

    # ------------------------------------------------------------------ helpers
    def _say(self, text: str = "") -> None:
        self._output(text)

    def _ask(self, prompt: str) -> str:
        return self._input(prompt)

    def _group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    # --------------------------------------------------------------- main loop
    def run(self) -> None:
        self._say("Welcome to the Team Building Smart Lottery System.")
        actions: dict[str, Callable[[], None]] = {
            "1": self._load_default_list,
            "2": self._load_custom_list,
            "3": self._show_groups,
            "4": self._manage_prizes,
            "5": self._start_lottery,
            "6": self._show_results,
            "7": self._export_results,
        }
        while True:
            self._say(MAIN_MENU)
            choice = self._ask("Select an option: ").strip()
            if choice == "0":
                self._say("Goodbye!")
                return
            action = actions.get(choice)
            if action is None:
                self._say("Invalid option, please try again.")
                continue
            action()

    # ------------------------------------------------------------ list module
    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        for error in errors:
            self._say(error)
        valid, _ = self.list_manager.validate_users(users)
        self.users = valid
        self._say(f"Loaded {len(valid)} default participants.")

    def _load_custom_list(self) -> None:
        path = self._ask("Enter the path of the txt file: ").strip().strip('"')
        if not path:
            self._say("No path entered.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        if any(error.startswith("File Error") for error in errors):
            for error in errors:
                self._say(error)
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self.users = valid
            self._say(f"Uploaded {len(valid)} participants successfully.")
            return

        self._say("Issues found in the uploaded list:")
        for error in errors:
            self._say(f"  - {error}")
        for dup in duplicates:
            self._say(
                f"  - Duplicate Name: '{dup.name}' ({dup.department}) "
                "appears again and will be ignored."
            )
        self._say(
            "Options: [r] remove invalid/duplicate data and continue, "
            "[m] manually remove participants, [t] terminate upload"
        )
        choice = self._ask("Your choice: ").strip().lower()
        if choice == "r":
            self.users = valid
            self._say(f"Continuing with {len(valid)} valid participants.")
        elif choice == "m":
            self.users = self._manual_remove(valid)
            self._say(f"Current participant count: {len(self.users)}.")
        else:
            self._say("Upload terminated. The previous participant list is kept.")

    def _manual_remove(self, users: list[User]) -> list[User]:
        current = list(users)
        while True:
            if not current:
                self._say("No participants left.")
                return current
            for index, user in enumerate(current, start=1):
                self._say(f"{index:>4}. {user.name} ({user.department})")
            raw = self._ask(
                "Enter serial numbers to remove (comma separated), or press Enter to finish: "
            ).strip()
            if not raw:
                return current
            parts = [part for part in raw.replace(" ", ",").split(",") if part]
            if not all(part.isdigit() for part in parts):
                self._say("Invalid input, please enter serial numbers.")
                continue
            indexes = {int(part) for part in parts}
            if any(i < 1 or i > len(current) for i in indexes):
                self._say("Serial number out of range.")
                continue
            current = [user for index, user in enumerate(current, start=1) if index not in indexes]

    def _show_groups(self) -> None:
        if not self.users:
            self._say("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._say("Department groups:")
        for department, count in info.items():
            self._say(f"  {department}: {count}")
        self._say(f"Total groups: {len(info)}, total participants: {len(self.users)}")

    # ----------------------------------------------------------- prize module
    def _manage_prizes(self) -> None:
        actions: dict[str, Callable[[], None]] = {
            "1": self._view_prizes,
            "2": self._load_preset_prizes,
            "3": self._add_prize,
            "4": self._set_avoid_groups,
            "5": self._reorder_prizes,
            "6": self._remove_prize,
        }
        while True:
            self._say(PRIZE_MENU)
            choice = self._ask("Select an option: ").strip()
            if choice == "0":
                return
            action = actions.get(choice)
            if action is None:
                self._say("Invalid option, please try again.")
                continue
            action()

    def _print_prizes(self) -> list[Prize]:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes configured.")
            return prizes
        for index, prize in enumerate(prizes, start=1):
            self._say(
                f"{index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {prize.associated_drawer or '-'} | "
                f"avoid groups: {', '.join(prize.avoid_groups) or '-'}"
            )
        return prizes

    def _view_prizes(self) -> None:
        prizes = self._print_prizes()
        if not prizes:
            return
        describer = LotteryManager([])
        self._say("Rules:")
        for index, prize in enumerate(prizes, start=1):
            self._say(f"  {index}. {describer.describe_rule(prize)}")

    def _load_preset_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        for error in errors:
            self._say(f"Skipped: {error}")
        self._say("Preset prize library loaded.")

    def _ask_position(self, count: int, prompt: str) -> int | None:
        raw = self._ask(prompt).strip()
        if not raw.isdigit() or not 1 <= int(raw) <= count:
            self._say("Invalid prize number.")
            return None
        return int(raw)

    def _choose_groups(self, label: str) -> list[str] | None:
        """Returns the chosen group names, [] for none, or None when the input is invalid."""
        groups = self._group_names()
        if not groups:
            self._say("(No participant groups loaded; no avoidance groups available.)")
            return []
        for index, group in enumerate(groups, start=1):
            self._say(f"  {index}. {group}")
        raw = self._ask(f"{label}: enter group numbers separated by commas (Enter for none): ")
        raw = raw.strip()
        if not raw:
            return []
        parts = [part for part in raw.replace(" ", ",").split(",") if part]
        if not all(part.isdigit() and 1 <= int(part) <= len(groups) for part in parts):
            return None
        selected: list[str] = []
        for part in parts:
            group = groups[int(part) - 1]
            if group not in selected:
                selected.append(group)
        return selected

    def _add_prize(self) -> None:
        name = self._ask("Prize name: ").strip()
        raw_quantity = self._ask("Quantity: ").strip()
        try:
            quantity = int(raw_quantity)
        except ValueError:
            self._say("Quantity must be a positive integer.")
            return
        groups = self._choose_groups("Avoidance groups")
        if groups is None:
            self._say("Invalid group selection. Prize not added.")
            return
        drawer = self._ask("Associated lottery person (Enter for none): ").strip() or None
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            self._say(f"Failed to add prize: {exc}")
            return
        self._say("Prize added.")

    def _set_avoid_groups(self) -> None:
        prizes = self._print_prizes()
        if not prizes:
            return
        position = self._ask_position(len(prizes), "Select prize number: ")
        if position is None:
            return
        groups = self._choose_groups("Avoidance groups")
        if groups is None:
            self._say("Invalid group selection. Nothing changed.")
            return
        self.prize_manager.set_avoid_groups(position, groups)
        self._say("Avoidance groups updated.")

    def _reorder_prizes(self) -> None:
        prizes = self._print_prizes()
        if not prizes:
            return
        raw = self._ask("Enter new order as serial numbers, e.g. '2 1 3': ")
        try:
            order = [int(item) for item in raw.replace(",", " ").split()]
        except ValueError:
            self._say("Invalid input, please enter serial numbers.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._say("Prize order updated.")
        else:
            self._say("Invalid order: each serial number must appear exactly once.")

    def _remove_prize(self) -> None:
        prizes = self._print_prizes()
        if not prizes:
            return
        position = self._ask_position(len(prizes), "Select prize number to remove: ")
        if position is None:
            return
        self.prize_manager.remove_prize(position)
        self._say("Prize removed.")

    # ------------------------------------------------------- lottery control
    def _start_lottery(self) -> None:
        if not self.users:
            self._say("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("Please configure prizes first.")
            return
        if self.result_manager.get_all_winners():
            confirm = self._ask("Previous results will be cleared. Continue? (y/n): ")
            if confirm.strip().lower() not in ("y", "yes"):
                return

        self.result_manager = ResultManager()
        lottery = LotteryManager(self.users)
        self._say(
            "Lottery started. Commands: Enter = draw next winner, "
            "'pause', 'continue', 'terminate' (ends current round)."
        )
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(lottery, prize, round_no, len(prizes))
        self._say("\n===== All rounds completed =====")
        self._show_results()

    def _run_round(
        self, lottery: LotteryManager, prize: Prize, round_no: int, total_rounds: int
    ) -> None:
        self._say(f"\n=== Round {round_no}/{total_rounds}: {prize.name} ===")
        self._say(f"Quantity: {prize.quantity}")
        self._say(f"Lottery person: {prize.associated_drawer or 'None'}")
        self._say(f"Rules: {lottery.describe_rule(prize)}")

        round_winners: list[User] = []
        paused = False
        while len(round_winners) < prize.quantity:
            position = len(round_winners) + 1
            if paused:
                prompt = "[PAUSED] Type 'continue' to resume or 'terminate' to end this round: "
            else:
                prompt = (
                    f"Currently drawing the {ordinal(position)} winner. "
                    "Press Enter to draw, or type 'pause' / 'terminate': "
                )
            command = self._ask(prompt).strip().lower()

            if command == "terminate":
                self._say("Round terminated by operator.")
                break
            if command == "pause":
                if paused:
                    self._say("Lottery is already paused.")
                else:
                    paused = True
                    self._say("Lottery paused.")
                continue
            if command == "continue":
                if paused:
                    paused = False
                    self._say("Lottery resumed.")
                else:
                    self._say("Lottery is not paused.")
                continue
            if paused:
                self._say("Lottery is paused. Type 'continue' or 'terminate'.")
                continue
            if command:
                self._say("Unknown command. Press Enter to draw, or use pause / terminate.")
                continue

            winner = lottery.draw_one(prize)
            if winner is None:
                self._say("No eligible candidates remain for this prize. Round ends early.")
                break
            round_winners.append(winner)
            self.result_manager.add_winner(winner, prize)
            self._say(
                f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!"
            )
            self._say(f"Progress: {len(round_winners)}/{prize.quantity}")

        lottery.complete_round(prize, round_winners)
        self._say(f"Round results for {prize.name}:")
        if not round_winners:
            self._say("  (no winners)")
        for order, winner in enumerate(round_winners, start=1):
            self._say(f"  {order}. {winner.name} ({winner.department})")

    # ------------------------------------------------------------- results
    def _show_results(self) -> None:
        prizes = ordered_prizes(self.prize_manager.get_prizes())
        winners = self.result_manager.get_winners_by_prize(prizes)
        if not any(winners.values()):
            self._say("No winners yet.")
            return
        self._say("\n===== Winner List (by prize level, high to low) =====")
        for prize in prizes:
            entries = winners.get(prize.name, [])
            if not entries:
                continue
            self._say(f"\n[{prize.name}]")
            for order, winner in enumerate(entries, start=1):
                self._say(f"  {order}. {winner.user.name} ({winner.user.department})")

    def _export_results(self) -> None:
        if not self.result_manager.get_all_winners():
            self._say("No winners to export yet.")
            return
        _, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        self._say(message)


def main() -> None:
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the lottery system.")
