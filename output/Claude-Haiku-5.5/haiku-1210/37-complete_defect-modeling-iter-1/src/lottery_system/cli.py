"""Command-line interface for the team building lottery system."""

from __future__ import annotations

import re

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import (
    CHENG_RU_GROUP,
    LI_BIN,
    LOTTERY_PERSONS,
    MA_JIAQI,
    LotteryManager,
)
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner

MENU_ITEMS: list[tuple[str, str]] = [
    ("1", "Load built-in default participant list"),
    ("2", "Upload custom participant list (txt)"),
    ("3", "View department groups"),
    ("4", "Load default prize library"),
    ("5", "Add custom prize"),
    ("6", "View prize sequence"),
    ("7", "Reorder prizes"),
    ("8", "Start lottery"),
    ("9", "Export winner list"),
    ("0", "Exit"),
]


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotterySystemCLI:
    """Interactive console application."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self._actions = {
            "1": self._load_default_list,
            "2": self._load_custom_list,
            "3": self._show_groups,
            "4": self._load_default_prizes,
            "5": self._add_custom_prize,
            "6": self._view_prizes,
            "7": self._reorder_prizes,
            "8": self._start_lottery,
            "9": self._export_results,
        }

    # ----- basic I/O -----------------------------------------------------
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    def _ask_int(self, prompt: str, minimum: int = 1) -> int:
        while True:
            raw = self._ask(prompt)
            try:
                value = int(raw)
            except ValueError:
                print("Please enter a valid integer.")
                continue
            if value < minimum:
                print(f"Value must be at least {minimum}.")
                continue
            return value

    # ----- main loop -----------------------------------------------------
    def run(self) -> None:
        print("=== Company Team Building Smart Lottery System ===")
        while True:
            print("\n--- Main Menu ---")
            for key, label in MENU_ITEMS:
                print(f"  {key}. {label}")
            try:
                choice = self._ask("Select an option: ")
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                return
            if choice == "0":
                print("Goodbye.")
                return
            action = self._actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            try:
                action()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                return

    # ----- list management ----------------------------------------------
    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._finalize_users(users, errors, "built-in default list")

    def _load_custom_list(self) -> None:
        path = self._ask("Enter the path of the txt participant list: ")
        users, errors = self.list_manager.load_custom_list(path)
        self._finalize_users(users, errors, path)

    def _finalize_users(self, users: list[User], errors: list[str], source: str) -> None:
        for error in errors:
            print(error)
        valid, duplicates = self.list_manager.validate_users(users)
        for dup in duplicates:
            print(f"Duplicate Name: '{dup.name}' ({dup.department}) is repeated and will be ignored.")

        if errors or duplicates:
            print("Invalid or duplicate data detected.")
            print("  [r] remove invalid/duplicate data and keep valid participants")
            print("  [t] terminate upload")
            choice = self._ask("Your choice: ").lower()
            if choice == "t":
                print("Upload terminated. Current list is unchanged.")
                return
            if choice != "r":
                print("Invalid choice. Upload terminated. Current list is unchanged.")
                return

        if not valid:
            print("No valid participants found. Current list is unchanged.")
            return

        self.users = valid
        print(f"Loaded {len(valid)} participants from {source}.")
        self._show_groups()

    def _show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for index, (group, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {group}: {count} people")
        print(f"Total: {len(self.users)} people")

    def _group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    # ----- prize management ---------------------------------------------
    def _load_default_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        for error in errors:
            print(error)
        print("Default prize library loaded.")

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity = self._ask_int("Prize quantity: ")

        avoid_groups: list[str] = []
        groups = self._group_names()
        if groups:
            print("Department groups:")
            for index, group in enumerate(groups, start=1):
                print(f"  {index}. {group}")
            raw = self._ask("Avoidance group numbers (comma-separated, blank for none): ")
            for token in re.split(r"[\s,]+", raw):
                if not token:
                    continue
                if token.isdigit() and 1 <= int(token) <= len(groups):
                    avoid_groups.append(groups[int(token) - 1])
                else:
                    print(f"Ignored invalid group number: {token}")
        else:
            print("No participant list loaded; avoidance groups cannot be set.")

        print("Associated lottery person:")
        print("  0. None")
        for index, person in enumerate(LOTTERY_PERSONS, start=1):
            print(f"  {index}. {person}")
        drawer: str | None = None
        while True:
            raw = self._ask("Select lottery person number: ")
            if raw.isdigit() and 0 <= int(raw) <= len(LOTTERY_PERSONS):
                number = int(raw)
                drawer = None if number == 0 else LOTTERY_PERSONS[number - 1]
                break
            print("Invalid selection.")

        try:
            self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize '{name.strip()}' added.")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Prize sequence:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"avoid groups: {avoid} | lottery person: {drawer}"
            )

    def _reorder_prizes(self) -> None:
        self._view_prizes()
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            return
        raw = self._ask("Enter new order as serial numbers (e.g. '2 1 3'): ")
        tokens = [token for token in re.split(r"[\s,]+", raw) if token]
        try:
            order = [int(token) for token in tokens]
        except ValueError:
            print("Invalid input: serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
            self._view_prizes()
        else:
            print(f"Invalid order: please provide each number from 1 to {len(prizes)} exactly once.")

    # ----- lottery -------------------------------------------------------
    def _describe_rules(self, prize: Prize, lottery: LotteryManager) -> list[str]:
        rules = ["Previous winners are excluded."]
        drawer = (prize.associated_drawer or "").casefold()
        if drawer == LI_BIN.casefold():
            rules.append("Lottery person Li Bin: only previous winners are filtered; avoidance groups are not applied.")
        elif drawer == MA_JIAQI.casefold() and lottery.is_fallback_active():
            rules.append(
                f"Fallback protection active: only {CHENG_RU_GROUP} members are eligible for this round."
            )
        else:
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            rules.append(f"Avoidance groups: {avoid}.")
        rules.append(f"Lottery person: {prize.associated_drawer or 'none'}.")
        return rules

    def _handle_pause(self) -> bool:
        """Block until 'continue' (returns True) or 'terminate' (returns False)."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = self._ask("(paused) > ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            print("Unknown command. Use 'continue' or 'terminate'.")

    def _run_round(self, lottery: LotteryManager, prize: Prize, index: int, total: int) -> list[Winner]:
        print(f"\n=== Round {index}/{total}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        for rule in self._describe_rules(prize, lottery):
            print(f"Rule: {rule}")

        lottery.start_round(prize)
        round_winners: list[Winner] = []
        while len(round_winners) < prize.quantity:
            position = len(round_winners) + 1
            command = self._ask(
                f"[Enter] draw the {ordinal(position)} winner | 'pause' | 'terminate': "
            ).lower()
            if command == "pause":
                if not self._handle_pause():
                    print("Round terminated by operator.")
                    break
            elif command == "terminate":
                print("Round terminated by operator.")
                break
            elif command != "":
                print("Unknown command.")
                continue

            print(f"Currently drawing the {ordinal(position)} winner...")
            user = lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        lottery.end_round(prize)
        print(f"Round finished. {len(round_winners)} winner(s) in this round:")
        for winner in round_winners:
            print(
                f"  #{winner.winning_order} {winner.user.name} ({winner.user.department}) - {prize.name}"
            )
        return round_winners

    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        self.result_manager = ResultManager()
        lottery = LotteryManager(self.users)
        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            self._run_round(lottery, prize, index, total)

        print("\n=== Final Winner List ===")
        grouped = self.result_manager.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            print("No winners were drawn.")
            return
        for prize in prizes:
            for winner in grouped.get(prize.name, []):
                print(
                    f"  {winner.winning_order}. {winner.user.name} | "
                    f"{winner.user.department} | {prize.name}"
                )

        answer = self._ask("Export the winner list to a txt file now? (y/n): ").lower()
        if answer == "y":
            self._export_results()

    def _export_results(self) -> None:
        if not self.result_manager.get_winners():
            print("No results to export. Run the lottery first.")
            return
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message if success else message)


def main() -> None:
    LotterySystemCLI().run()


if __name__ == "__main__":
    main()
