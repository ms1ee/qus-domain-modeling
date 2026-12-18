"""Command-line interaction for the team building lottery system."""

from __future__ import annotations

import re

from lottery_system.models import Prize, User, normalize_text, sort_prizes_by_level
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import (
    CHEN_QIXIAN,
    CHENG_RU_GROUP,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    LotteryManager,
)
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

BANNER = """\
=====================================================
   Company Team Building Smart Lottery System
====================================================="""

MAIN_MENU = """\
---------------- Prize Configuration ----------------
  1. Load preset prize library
  2. Add custom prize
  3. View prizes
  4. Reorder prizes
  5. View department groups
  6. Start lottery
  0. Exit"""


def ordinal(number: int) -> str:
    """Return an English ordinal string such as 1st, 2nd, 11th."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemCLI:
    """Interactive controller for list setup, prize configuration and lottery rounds."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.group_info: dict[str, int] = {}
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ IO helpers
    def _prompt(self, text: str = "") -> str:
        try:
            return input(text).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            print("Input closed. Exiting.")
            raise SystemExit(0)

    def _ask_choice(self, text: str, options: set[str]) -> str:
        while True:
            choice = self._prompt(text).lower()
            if choice in options:
                return choice
            print(f"Invalid input. Please enter one of: {', '.join(sorted(options))}.")

    # ------------------------------------------------------------------ main flow
    def run(self) -> None:
        print(BANNER)
        self._setup_users()
        self._setup_prizes()
        self._run_lottery()
        self._show_summary()
        self._export_prompt()
        print("Thank you for using the lottery system.")

    # ------------------------------------------------------------------ list setup
    def _setup_users(self) -> None:
        while True:
            print()
            print("---------------- Participant List ----------------")
            print("  1. Load built-in default team building list")
            print("  2. Upload custom txt list")
            print("  0. Exit")
            choice = self._prompt("Select an option: ")

            if choice == "0":
                raise SystemExit(0)
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = self._prompt("Enter the txt file path (or 'cancel'): ")
                if path.lower() == "cancel":
                    continue
                users, errors = self.list_manager.load_custom_list(path)
                if errors:
                    print("The following lines have problems:")
                    for error in errors:
                        print(f"  {error}")
                    decision = self._ask_choice(
                        "Enter 'r' to remove invalid lines and continue, "
                        "'t' to terminate this upload: ",
                        {"r", "t"},
                    )
                    if decision == "t":
                        print("Upload terminated.")
                        continue
            else:
                print("Invalid option, please try again.")
                continue

            valid_users, duplicates = self.list_manager.validate_users(users)
            if duplicates:
                print("Duplicate names detected (later occurrences):")
                for user in duplicates:
                    print(f"  {user.name} ({user.department})")
                decision = self._ask_choice(
                    "Enter 'r' to remove duplicates and keep the first occurrence, "
                    "'t' to terminate this upload: ",
                    {"r", "t"},
                )
                if decision == "t":
                    print("Upload terminated.")
                    continue

            if not valid_users:
                print("No valid participants found. Please try again.")
                continue

            self.users = valid_users
            self.group_info = self.list_manager.get_group_info(self.users)
            print(f"Loaded {len(self.users)} participants.")
            self._print_groups()
            break

    def _print_groups(self) -> None:
        print("Current department groups:")
        for index, (department, count) in enumerate(sorted(self.group_info.items()), start=1):
            print(f"  {index}. {department}: {count} people")

    # ------------------------------------------------------------------ prize setup
    def _setup_prizes(self) -> None:
        while True:
            print()
            print(MAIN_MENU)
            choice = self._prompt("Select an option: ")
            if choice == "1":
                for error in self.prize_manager.load_default_prizes():
                    print(f"  {error}")
                print("Preset prize library loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._print_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                self._print_groups()
            elif choice == "6":
                if not self.prize_manager.get_prizes():
                    print("No prizes configured. Please load or add prizes first.")
                    continue
                self.lottery = LotteryManager(self.users)
                return
            elif choice == "0":
                raise SystemExit(0)
            else:
                print("Invalid option, please try again.")

    def _add_custom_prize(self) -> None:
        name = self._prompt("Prize name: ")
        if not name:
            print("Prize name must not be empty.")
            return

        quantity = 0
        while True:
            raw = self._prompt("Quantity: ")
            if raw.isdigit() and int(raw) > 0:
                quantity = int(raw)
                break
            print("Quantity must be a positive integer.")

        avoid_groups = self._select_avoid_groups()
        if avoid_groups is None:
            print("Prize was not added.")
            return

        drawer = self._prompt("Associated lottery person (empty for none): ")
        try:
            self.prize_manager.add_prize(
                name=name,
                quantity=quantity,
                avoid_groups=avoid_groups,
                associated_drawer=drawer or None,
            )
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Could not add prize: {exc}")

    def _select_avoid_groups(self) -> list[str] | None:
        """Ask the user to select avoidance groups. Returns None if the user cancels."""
        groups = sorted(self.group_info.keys())
        print("Available groups (enter numbers or names, comma separated):")
        for index, department in enumerate(groups, start=1):
            print(f"  {index}. {department}")
        while True:
            raw = self._prompt("Avoidance groups (empty for none, 'cancel' to abort): ")
            if raw.lower() == "cancel":
                return None
            if not raw:
                return []
            selected: list[str] = []
            valid = True
            for token in re.split(r"[,，]", raw):
                token = token.strip()
                if not token:
                    continue
                matched: str | None = None
                if token.isdigit() and 1 <= int(token) <= len(groups):
                    matched = groups[int(token) - 1]
                else:
                    for department in groups:
                        if normalize_text(department) == normalize_text(token):
                            matched = department
                            break
                if matched is None:
                    print(f"Unknown group: '{token}'. Please try again.")
                    valid = False
                    break
                if matched not in selected:
                    selected.append(matched)
            if valid:
                return selected

    def _print_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Current prize sequence:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"avoid groups: {avoid} | lottery person: {drawer}"
            )

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prizes()
        raw = self._prompt("Enter new order as serial numbers (e.g. 2 1 3), empty to cancel: ")
        if not raw:
            return
        tokens = [token for token in re.split(r"[\s,]+", raw) if token]
        try:
            order = [int(token) for token in tokens]
        except ValueError:
            print("Invalid input. Please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._print_prizes()
        else:
            print("Invalid order. It must contain every serial number exactly once.")

    # ------------------------------------------------------------------ lottery
    @staticmethod
    def _describe_rule(prize: Prize) -> str:
        rules: list[str] = []
        drawer = normalize_text(prize.associated_drawer)
        if drawer == normalize_text(LI_BIN):
            rules.append("relaxed rules (group avoidance not applied); previous winners excluded")
        else:
            rules.append("previous winners excluded")
            if prize.avoid_groups:
                rules.append("avoided groups: " + ", ".join(prize.avoid_groups))
        if drawer == normalize_text(MA_JIAQI):
            rules.append(
                f"{CHENG_RU_GROUP} protection: if the last two draws by {CHEN_QIXIAN} "
                f"and {JIN_DUO} had no {CHENG_RU_GROUP} winner, the pool is limited "
                f"to {CHENG_RU_GROUP} members"
            )
        return "; ".join(rules)

    def _run_lottery(self) -> None:
        if self.lottery is None:
            self.lottery = LotteryManager(self.users)
        prizes = self.prize_manager.get_prizes()
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            print()
            print(f"===== Round {index}/{total}: {prize.name} =====")
            print(f"Quantity: {prize.quantity}")
            drawer = prize.associated_drawer or "none"
            print(f"Lottery person: {drawer}")
            print(f"Rules: {self._describe_rule(prize)}")
            self._run_round(prize)

    def _run_round(self, prize: Prize) -> None:
        assert self.lottery is not None
        round_winners: list[User] = []
        terminated = False

        print("Commands: Enter = draw next winner | 'pause' = pause | 'terminate' = end this round")
        while len(round_winners) < prize.quantity:
            command = self._prompt("> ").lower()
            if command == "terminate":
                terminated = True
                break
            if command == "pause":
                if not self._wait_while_paused():
                    terminated = True
                    break
            elif command != "":
                print("Unknown command.")
                continue

            position = len(round_winners) + 1
            print(f"Currently drawing the {ordinal(position)} winner...")
            winner = self.lottery.draw(prize)
            if winner is None:
                print("No eligible candidates remain for this prize. Round ends early.")
                terminated = True
                break
            self.result_manager.add_winner(winner, prize)
            round_winners.append(winner)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}")

        print(f"--- Results of round: {prize.name} ---")
        if round_winners:
            for order, user in enumerate(round_winners, start=1):
                print(f"  {order}. {user.name} ({user.department})")
        else:
            print("  (no winners in this round)")
        if terminated:
            print("This round was terminated early.")

    def _wait_while_paused(self) -> bool:
        """Block until 'continue' (returns True) or 'terminate' (returns False)."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = self._prompt("paused> ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            print("Unknown command. Use 'continue' or 'terminate'.")

    # ------------------------------------------------------------------ results
    def _show_summary(self) -> None:
        prizes = sort_prizes_by_level(self.prize_manager.get_prizes())
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print()
        print("===================== Winner Summary =====================")
        for prize in prizes:
            print(f"[{prize.name}]")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
                continue
            for order, winner in enumerate(winners, start=1):
                print(f"  {order}. {winner.user.name} ({winner.user.department})")
        print("==========================================================")

    def _export_prompt(self) -> None:
        choice = self._ask_choice("Export the winner list to a file? (y/n): ", {"y", "n"})
        if choice == "n":
            return
        prizes = self.prize_manager.get_prizes()
        _, message = self.result_manager.export_to_csv(prizes)
        print(message)


def main() -> None:
    """Entry point for the command-line lottery program."""
    LotterySystemCLI().run()


if __name__ == "__main__":
    main()
