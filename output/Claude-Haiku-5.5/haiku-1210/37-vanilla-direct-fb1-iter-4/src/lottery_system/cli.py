"""Command-line interaction for the lottery system."""

from __future__ import annotations

from lottery_system.constants import (
    LI_BIN,
    LOTTERY_PERSONS,
    MA_JIAQI,
    normalize,
    same_person,
)
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager

MAIN_MENU = """
==== Team Building Smart Lottery System ====
1. Load participant list
2. View department groups
3. Prize configuration
4. Start lottery
5. View / export results
0. Exit
"""

PRIZE_MENU = """
---- Prize Configuration ----
1. Load preset prize library
2. Add custom prize
3. View prizes
4. Set avoidance groups for a prize
5. Reorder prizes (lottery sequence)
0. Back
"""

RESULT_MENU = """
---- Results ----
1. View winner list
2. Export winner list (txt / CSV format)
0. Back
"""


def ordinal(n: int) -> str:
    """Return the English ordinal form of a positive integer."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive command-line controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ main loop
    def run(self) -> int:
        print("Welcome to the Team Building Smart Lottery System")
        while True:
            print(MAIN_MENU)
            choice = input("Select an option: ").strip()
            if choice == "1":
                self.menu_load_list()
            elif choice == "2":
                self.show_groups()
            elif choice == "3":
                self.menu_prizes()
            elif choice == "4":
                self.run_lottery()
            elif choice == "5":
                self.menu_results()
            elif choice == "0":
                print("Goodbye!")
                return 0
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------ list management
    def menu_load_list(self) -> None:
        print("1. Load built-in default list\n2. Upload custom txt list\n0. Back")
        choice = input("Select an option: ").strip()
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
            self._verify_and_store(users, errors)
        elif choice == "2":
            path = input(
                "Enter txt file path (each line: Name,Department Group): "
            ).strip().strip('"').strip("'")
            if not path:
                print("No path provided.")
                return
            users, errors = self.list_manager.load_custom_list(path)
            self._verify_and_store(users, errors)

    def _verify_and_store(self, users: list[User], errors: list[str]) -> None:
        if not users and not errors:
            print("The list is empty. Nothing was loaded.")
            return

        if errors:
            print(f"Found {len(errors)} invalid line(s):")
            for message in errors:
                print(f"  - {message}")

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"Found {len(duplicates)} duplicate name(s) (first occurrence kept):")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")

        if errors or duplicates:
            print("Options: [r] remove invalid/duplicate data and continue, "
                  "[q] terminate upload")
            choice = input("Your choice: ").strip().lower()
            if choice != "r":
                print("Upload terminated. The previous list is kept.")
                return

        if not valid:
            print("No valid participants found. The list was not loaded.")
            return

        self.users = valid
        self.lottery = None
        print(f"Loaded {len(valid)} participant(s) successfully.")

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Current department groups:")
        for department, count in info.items():
            print(f"  {department}: {count} people")
        print(f"Total: {len(self.users)} people in {len(info)} group(s)")

    def _available_groups(self) -> list[str]:
        if not self.users:
            return []
        return list(self.list_manager.get_group_info(self.users).keys())

    def _print_available_groups(self) -> None:
        groups = self._available_groups()
        if not groups:
            print("(No participant list loaded; type group names directly.)")
            return
        print("Available groups:")
        for i, group in enumerate(groups, 1):
            print(f"  {i}. {group}")

    def _parse_groups(self, text: str) -> list[str]:
        """Parse comma-separated group names or group numbers."""
        groups = self._available_groups()
        result: list[str] = []
        seen: set[str] = set()
        for token in text.split(","):
            item = token.strip()
            if not item:
                continue
            if item.isdigit() and groups and 1 <= int(item) <= len(groups):
                item = groups[int(item) - 1]
            key = normalize(item)
            if key not in seen:
                seen.add(key)
                result.append(item)
        return result

    # ------------------------------------------------------------ prize config
    def menu_prizes(self) -> None:
        while True:
            print(PRIZE_MENU)
            choice = input("Select an option: ").strip()
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for message in errors:
                        print(message)
                else:
                    print("Preset prize library loaded.")
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.show_prizes()
            elif choice == "4":
                self.set_avoid_groups()
            elif choice == "5":
                self.reorder_prizes_cli()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def add_custom_prize(self) -> None:
        name = input("Prize name: ").strip()
        if not name:
            print("Prize name cannot be empty.")
            return
        quantity_text = input("Quantity: ").strip()
        if not quantity_text.isdigit() or int(quantity_text) <= 0:
            print("Quantity must be a positive integer.")
            return
        self._print_available_groups()
        groups_text = input(
            "Avoidance groups (comma-separated names or numbers, Enter for none): "
        )
        avoid = self._parse_groups(groups_text)
        drawer = self._choose_drawer()
        try:
            self.prize_manager.add_prize(name, int(quantity_text), avoid, drawer)
            print("Prize added successfully.")
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")

    def _choose_drawer(self) -> str | None:
        print("Associated lottery person (optional):")
        for i, person in enumerate(LOTTERY_PERSONS, 1):
            print(f"  {i}. {person}")
        text = input("Choose a number, type a name, or press Enter for none: ").strip()
        if not text:
            return None
        if text.isdigit():
            index = int(text)
            if 1 <= index <= len(LOTTERY_PERSONS):
                return LOTTERY_PERSONS[index - 1]
            print("Invalid number; no lottery person assigned.")
            return None
        return text

    def show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Current prize sequence:")
        for i, prize in enumerate(prizes, 1):
            avoid = ", ".join(prize.avoid_groups) or "None"
            drawer = prize.associated_drawer or "None"
            print(f"  {i}. {prize.name} | Quantity: {prize.quantity} | "
                  f"Avoid groups: {avoid} | Lottery person: {drawer}")

    def set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.show_prizes()
        text = input("Select prize number: ").strip()
        if not text.isdigit() or not 1 <= int(text) <= len(prizes):
            print("Invalid prize number.")
            return
        prize = prizes[int(text) - 1]
        self._print_available_groups()
        groups_text = input(
            "Avoidance groups (comma-separated, 'none' to clear): "
        ).strip()
        if groups_text.lower() == "none":
            prize.avoid_groups = []
        else:
            prize.avoid_groups = self._parse_groups(groups_text)
        avoid = ", ".join(prize.avoid_groups) or "None"
        print(f"Avoidance groups for '{prize.name}' updated: {avoid}")

    def reorder_prizes_cli(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are required to reorder.")
            return
        self.show_prizes()
        text = input(
            "Enter new order as serial numbers separated by spaces (e.g. 2 1 3): "
        )
        try:
            order = [int(item) for item in text.split()]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self.show_prizes()
        else:
            print("Invalid order: every current serial number must appear exactly once.")

    # ------------------------------------------------------------ lottery
    def run_lottery(self) -> None:
        if not self.users:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.lottery is None:
            self.lottery = LotteryManager(self.users)

        print("\nThe lottery starts now!")
        total = len(prizes)
        for round_no, prize in enumerate(prizes, 1):
            self._run_round(prize, round_no, total)
        print("\nAll lottery rounds have been processed.")

    def _describe_rule(self, prize: Prize) -> str:
        parts = ["previous winners excluded"]
        drawer = prize.associated_drawer
        if same_person(drawer, LI_BIN):
            parts.append("avoidance groups NOT applied (Li Bin)")
        else:
            if prize.avoid_groups:
                parts.append("avoid groups: " + ", ".join(prize.avoid_groups))
            if same_person(drawer, MA_JIAQI):
                if self.lottery is not None and self.lottery.fallback_active():
                    parts.append("Cheng Ru Group protection ACTIVE (pool limited to Cheng Ru Group)")
                else:
                    parts.append("Cheng Ru Group protection applies if triggered")
        if drawer:
            parts.append(f"lottery person: {drawer}")
        return "; ".join(parts)

    def _run_round(self, prize: Prize, round_no: int, total: int) -> None:
        print()
        print(f"=== Round {round_no}/{total}: {prize.name} ===")
        print(f"Quantity: {prize.quantity} | Rule: {self._describe_rule(prize)}")

        round_winners: list[User] = []
        for position in range(1, prize.quantity + 1):
            print(f"Currently drawing the {ordinal(position)} winner...")
            winner = self.lottery.draw_winner(prize)
            if winner is None:
                print("No eligible candidates remain for this prize. Round ends early.")
                break
            round_winners.append(winner)
            print(f"Congratulations {winner.name} ({winner.department}) "
                  f"for winning {prize.name}")
            if position < prize.quantity and not self._wait_for_next():
                print("Round terminated; skipping to the next round.")
                break

        self.lottery.complete_round(prize)
        print(f"Round results ({len(round_winners)}/{prize.quantity} winner(s)):")
        for index, user in enumerate(round_winners, 1):
            print(f"  {index}. {user.name} ({user.department})")

    def _wait_for_next(self) -> bool:
        """Handle operator commands between draws. Returns False if the round is terminated."""
        paused = False
        while True:
            if paused:
                command = input(
                    "[PAUSED] Type 'continue' to resume or 'terminate' to end this round: "
                )
            else:
                command = input(
                    "Press Enter for next draw, 'pause' to interrupt, "
                    "'terminate' to end this round: "
                )
            command = command.strip().lower()

            if command == "terminate":
                return False
            if paused:
                if command == "continue":
                    print("Lottery resumed.")
                    return True
                print("Invalid command while paused.")
            else:
                if command == "pause":
                    paused = True
                    print("Lottery paused.")
                elif command in ("", "continue"):
                    return True
                else:
                    print("Unknown command.")

    # ------------------------------------------------------------ results
    def menu_results(self) -> None:
        while True:
            print(RESULT_MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                return
            if choice not in ("1", "2"):
                print("Invalid option.")
                continue
            if self.lottery is None:
                print("No lottery has been run yet.")
                continue
            prizes = self.prize_manager.get_prizes()
            if choice == "1":
                self.show_results(prizes)
            else:
                ok, message = self.lottery.result_manager.export_to_csv(prizes)
                print(message)

    def show_results(self, prizes) -> None:
        grouped = self.lottery.result_manager.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            print("No winners yet.")
            return
        print("\n=== Winner List (by prize level, then winning order) ===")
        for prize_name, winners in grouped.items():
            for winner in winners:
                print(f"  {winner.order:>3}. {winner.user.name} "
                      f"({winner.user.department}) - {prize_name}")


def main() -> int:
    """Entry point for the interactive program."""
    try:
        return LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the program.")
        return 0
