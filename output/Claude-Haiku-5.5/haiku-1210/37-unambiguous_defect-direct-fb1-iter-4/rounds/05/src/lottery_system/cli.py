"""Command-line interaction for the team building lottery system."""
from __future__ import annotations

from lottery_system.models import (
    LI_BIN,
    MA_JIAQI,
    CHENG_RU_GROUP,
    Prize,
    User,
    normalize,
    sort_prizes_by_level,
)
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

MENU_TEXT = """
==================== Team Building Lottery System ====================
 1. Load default team building list
 2. Upload custom txt list
 3. View department groups and headcounts
 4. Load default prize library
 5. Add prize
 6. Set avoidance groups for a prize
 7. View prize list
 8. Reorder prizes (lottery sequence)
 9. Start lottery
10. Export results to file
 0. Exit
======================================================================"""


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def parse_group_selection(text: str, groups: list[str]) -> list[str]:
    """Parse comma-separated group names or 1-based numbers from the group list."""
    selected: list[str] = []
    seen: set[str] = set()
    for token in text.replace("\uFF0C", ",").split(","):
        token = token.strip()
        if not token:
            continue
        if token.isdigit():
            index = int(token)
            if not 1 <= index <= len(groups):
                raise ValueError(f"invalid group number: {token}")
            value = groups[index - 1]
        else:
            value = " ".join(token.split())
        key = normalize(value)
        if key not in seen:
            seen.add(key)
            selected.append(value)
    return selected


def parse_order(text: str) -> list[int]:
    tokens = text.replace(",", " ").split()
    try:
        return [int(token) for token in tokens]
    except ValueError as exc:
        raise ValueError("order must contain only integers") from exc


class LotterySystemCLI:
    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.results: ResultManager | None = None

    # ------------------------------------------------------------------ helpers
    def _group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    @staticmethod
    def _ask_int(prompt: str, minimum: int = 1) -> int:
        while True:
            raw = input(prompt).strip()
            try:
                value = int(raw)
            except ValueError:
                print("Please enter an integer.")
                continue
            if value < minimum:
                print(f"Value must be at least {minimum}.")
                continue
            return value

    def _ask_avoid_groups(self) -> list[str]:
        groups = self._group_names()
        if groups:
            print("Available groups:")
            for index, group in enumerate(groups, start=1):
                print(f"  {index}. {group}")
        else:
            print("No list loaded; enter group names directly.")
        while True:
            text = input("Avoidance groups (names or numbers, comma-separated; blank for none): ")
            try:
                return parse_group_selection(text, groups)
            except ValueError as exc:
                print(f"Invalid input: {exc}")

    def _print_groups(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        if not info:
            print("No valid users loaded.")
            return
        print("Department groups:")
        for group, count in info.items():
            print(f"  {group}: {count} people")

    # ----------------------------------------------------------- list handling
    def load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._review_import(users, errors)

    def load_custom_list(self) -> None:
        path = input("Path to custom txt list: ").strip().strip('"')
        users, errors = self.list_manager.load_custom_list(path)
        self._review_import(users, errors)

    def _review_import(self, users: list[User], errors: list[str]) -> None:
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self.users = valid
            print(f"Loaded {len(valid)} users successfully.")
            self._print_groups()
            return

        while True:
            print("\nImport issues detected:")
            for error in errors:
                print(f"  - {error}")
            for dup in duplicates:
                print(f"  - Duplicate Name: {dup.name} ({dup.department}) will be skipped")
            print(f"Currently valid users: {len(valid)}")
            command = input(
                "Commands: 'remove' = drop invalid/duplicate data and import valid users; "
                "'remove NAME' = drop one valid user; 'terminate' = cancel upload: "
            ).strip()
            lowered = command.lower()
            if lowered == "terminate":
                print("Upload terminated. The current list is unchanged.")
                return
            if lowered == "remove":
                self.users = valid
                print(f"Imported {len(valid)} valid users; invalid and duplicate data removed.")
                self._print_groups()
                return
            if lowered.startswith("remove "):
                target = normalize(command[7:])
                before = len(valid)
                valid = [user for user in valid if normalize(user.name) != target]
                if len(valid) < before:
                    print(f"Removed {command[7:].strip()}.")
                else:
                    print("No valid user matched that name.")
                continue
            print("Unknown command.")

    def view_groups(self) -> None:
        if not self.users:
            print("No list loaded.")
            return
        self._print_groups()

    # ----------------------------------------------------------- prize handling
    def load_default_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        print(f"Default prizes loaded: {len(self.prize_manager.get_prizes())} prizes in total.")
        for error in errors:
            print(f"  - {error}")

    def add_prize(self) -> None:
        name = input("Prize name: ").strip()
        if not name:
            print("Prize name must not be empty.")
            return
        quantity = self._ask_int("Quantity: ", 1)
        drawer = input("Associated lottery person (blank for none): ").strip() or None
        avoid_groups = self._ask_avoid_groups()
        try:
            self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print("Prize added.")

    def set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.view_prizes()
        index = self._ask_int("Prize number to configure: ", 1)
        if index > len(prizes):
            print("Invalid prize number.")
            return
        groups = self._ask_avoid_groups()
        if self.prize_manager.update_avoid_groups(index - 1, groups):
            print("Avoidance groups updated.")
        else:
            print("Update failed.")

    def view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Prize list (lottery sequence):")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {drawer} | avoid groups: {avoid}"
            )

    def reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.view_prizes()
        raw = input(
            "Enter the new order as serial numbers (e.g. '2 1 3'), blank to cancel: "
        ).strip()
        if not raw:
            return
        try:
            order = parse_order(raw)
        except ValueError as exc:
            print(f"Invalid input: {exc}")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
            self.view_prizes()
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # ---------------------------------------------------------- lottery control
    def describe_rules(self, prize: Prize, manager: LotteryManager) -> list[str]:
        lines = ["Previous winners are excluded."]
        drawer = prize.associated_drawer
        drawer_key = normalize(drawer or "")
        if drawer:
            lines.append(f"Lottery person: {drawer}")
        if drawer_key == normalize(LI_BIN):
            lines.append("Special rule (Li Bin): relaxed filtering, avoidance groups are ignored.")
        elif drawer_key == normalize(MA_JIAQI) and manager.is_fallback_active():
            lines.append(
                f"Fallback active: only {CHENG_RU_GROUP} members are eligible "
                f"(avoidance groups overridden)."
            )
        elif prize.avoid_groups:
            lines.append(f"Avoidance groups: {', '.join(prize.avoid_groups)}")
        return lines

    def _run_round(self, manager: LotteryManager, results: ResultManager, prize: Prize) -> None:
        drawn = 0
        while drawn < prize.quantity:
            if manager.eligible_count(prize) == 0:
                print("No eligible candidates remain; this round ends early.")
                break
            print(f"\nCurrently drawing the {ordinal(drawn + 1)} winner...")
            command = input(
                "Press Enter to reveal, or type 'pause' / 'terminate': "
            ).strip().lower()

            if command == "terminate":
                print("Round terminated by operator.")
                break
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                terminated = False
                while True:
                    control = input("(paused) > ").strip().lower()
                    if control == "continue":
                        print("Lottery resumed.")
                        break
                    if control == "terminate":
                        terminated = True
                        break
                    print("Only 'continue' or 'terminate' is accepted while paused.")
                if terminated:
                    print("Round terminated by operator.")
                    break
                continue
            if command == "continue":
                print("Lottery is already running.")
                continue
            if command:
                print("Unknown command; revealing the next winner.")

            user = manager.draw_one(prize)
            if user is None:
                print("No eligible candidates remain; this round ends early.")
                break
            drawn += 1
            results.add_winner(user, prize)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        manager.end_round(prize)

        winners = results.get_winners_by_prize([prize])[prize.name]
        print(f"\n--- Round results: {prize.name} ({len(winners)}/{prize.quantity}) ---")
        if not winners:
            print("  (no winners)")
        for position, winner in enumerate(winners, start=1):
            print(f"  {position}. {winner.user.name} ({winner.user.department})")

    def start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        manager = LotteryManager(self.users)
        results = ResultManager()
        self.results = results

        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            print(f"\n==================== Round {index}/{total} ====================")
            print(f"Prize: {prize.name} | Quantity: {prize.quantity}")
            for line in self.describe_rules(prize, manager):
                print(f"  * {line}")
            self._run_round(manager, results, prize)

        print("\n==================== Lottery Finished ====================")
        self._print_summary(results, prizes)

    def _print_summary(self, results: ResultManager, prizes: list[Prize]) -> None:
        ordered = sort_prizes_by_level(prizes)
        by_prize = results.get_winners_by_prize(ordered)
        for prize in ordered:
            print(f"\n{prize.name}")
            winners = by_prize.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for position, winner in enumerate(winners, start=1):
                print(f"  {position}. {winner.user.name} ({winner.user.department})")

    def export_results(self) -> None:
        if self.results is None:
            print("No lottery results yet. Run the lottery first.")
            return
        prizes = self.prize_manager.get_prizes()
        success, message = self.results.export_to_csv(prizes)
        print(message if success else f"Error: {message}")

    # --------------------------------------------------------------- main loop
    def run(self) -> None:
        handlers = {
            "1": self.load_default_list,
            "2": self.load_custom_list,
            "3": self.view_groups,
            "4": self.load_default_prizes,
            "5": self.add_prize,
            "6": self.set_avoid_groups,
            "7": self.view_prizes,
            "8": self.reorder_prizes,
            "9": self.start_lottery,
            "10": self.export_results,
        }
        try:
            while True:
                print(MENU_TEXT)
                choice = input("Select an option: ").strip()
                if choice == "0":
                    print("Goodbye!")
                    break
                handler = handlers.get(choice)
                if handler is None:
                    print("Invalid option, please try again.")
                    continue
                handler()
        except (KeyboardInterrupt, EOFError):
            print("\nExiting lottery system.")


def main() -> None:
    LotterySystemCLI().run()
